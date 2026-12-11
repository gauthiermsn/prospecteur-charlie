"""Lot A : OpenStreetMap pour tous les métiers, domaine deviné, lien LinkedIn. Sans réseau."""

import asyncio
import json
import sqlite3

import httpx
import pytest

from tests.test_sites import FauxTemps, _transport_public, ajouter, charger, creer_recherche

from app.base import ouvrir_base
from app.registre.client import Rythme
from app.selection import selectionner
from app.sites import domaines, linkedin, osm
from app.sites.recherche_sites import SOURCE_DEVINE, SOURCE_OSM, chercher_sites
from app.sites.verification import Politesse


@pytest.fixture
def base(tmp_path):
    connexion = ouvrir_base(tmp_path / "test.sqlite")
    yield connexion
    connexion.close()


def html(texte):
    return httpx.Response(200, headers={"content-type": "text/html; charset=utf-8"},
                          text=f"<html><body>{texte}</body></html>")


# ---------- OpenStreetMap ----------

def test_requete_tous_les_metiers():
    texte = osm.requete_overpass(50.0, 3.0, 11.5)
    for filtre in ('["amenity"="pharmacy"]', '["amenity"="doctors"]', '["amenity"="dentist"]',
                   '["healthcare"]', '["office"]', '["shop"="estate_agent"]'):
        assert filtre in texte
    assert '["phone"]' in texte and '["contact:phone"]' in texte


def test_lieux_sans_site_gardes_pour_leur_telephone():
    lieux = {l.nom: l for l in osm.lire_elements(charger("overpass_sante.json"))}
    assert set(lieux) == {"Pharmacie Exemple Omega", "Cabinet dentaire Exemple Sigma",
                          "Centre Exemple Kappa", "Bureau Exemple Lambda"}
    omega = lieux["Pharmacie Exemple Omega"]
    assert omega.url is None and omega.telephone == "03 20 00 11 22"
    assert omega.lien == "https://www.openstreetmap.org/node/11"
    kappa = lieux["Centre Exemple Kappa"]          # lien Facebook refusé, téléphone gardé (le premier)
    assert kappa.url is None and kappa.telephone == "03 20 00 33 44"
    assert lieux["Bureau Exemple Lambda"].url == "https://lambda-ingenierie.test/"


# ---------- Domaine deviné ----------

def test_candidats_de_domaine():
    assert domaines.candidats("SCP DURANDAL", "notaire")[:4] == [
        "https://durandal.fr/", "https://etude-durandal.fr/", "https://durandal-notaires.fr/", "https://office-durandal.fr/"]
    # élargi le 11/12/2026 : .com et sous-domaine de l'ordre ensuite
    assert domaines.candidats("SCP DURANDAL", "notaire")[4:] == [
        "https://durandal.com/", "https://etude-durandal.com/", "https://durandal-notaires.com/",
        "https://office-durandal.com/", "https://durandal.notaires.fr/"]
    assert domaines.candidats("PHARMACIE EPSILON", "pharmacie")[:2] == [
        "https://epsilon.fr/", "https://pharmacie-epsilon.fr/"]
    assert domaines.candidats("MONSIEUR PAUL ZORVANE", "médecin")[0] == "https://paul-zorvane.fr/"
    # Test de Toulouse : pas de devinette sans mot fort (lieu, mot courant, nom ou prénom répandus)
    assert domaines.candidats("SCP DUPONT", "notaire") == []
    assert domaines.candidats("TOULOUSE IMMOBILIER", "agent immobilier") == []
    assert domaines.candidats("CABINET L IMMEUBLE", "agent immobilier") == []
    assert domaines.candidats("BA NGUYEN", "avocat") == []
    assert domaines.candidats("OCCITANIE FINANCES", "courtier") == []
    assert domaines.candidats("AT GESTION PRIVEE", "courtier") == []
    assert domaines.candidats("INDEX (INDEX)", "expert-comptable") == []
    assert domaines.candidats("GM FINANCE (HORIZON INVEST)", "courtier") == []
    assert domaines.candidats("EXEMPLEVILLE CONSEIL", "avocat", ["EXEMPLEVILLE"]) == []  # commune du cabinet
    assert domaines.candidats("CABINET", "avocat") == []                 # rien de distinctif
    assert domaines.candidats("ETA", "notaire") == []                    # trop court
    assert domaines.candidats("SCP ALPHA BETA GAMMA DELTA", "notaire") == []  # trop long
    assert all(len(domaines.candidats(n, c)) <= 4 for n, c in [("SCP DUPONT MARTIN", "avocat"), ("X ZETA", "ingénierie")])


class APIVide:
    """Overpass simulé (zone santé) ; Serper jamais appelé (pas de clé)."""

    def __call__(self, requete):
        assert "overpass" in requete.url.host, requete.url
        return httpx.Response(200, json=charger("overpass_sante.json"))


def lancer(base, r, pages, deviner=True):
    temps, temps_pages = FauxTemps(), FauxTemps()
    return asyncio.run(chercher_sites(
        base, r, cle_serper=None, deviner=deviner,
        transport_api=httpx.MockTransport(APIVide()),
        transport_sites=_transport_public(pages, {}),
        politesse=Politesse(horloge=temps_pages.horloge, sommeil=temps_pages.sommeil),
        rythme=Rythme(5, horloge=temps.horloge, sommeil=temps.sommeil), sommeil=temps.sommeil))


def preparer(base):
    r = creer_recherche(base)
    ajouter(base, r, "900000701", "PHARMACIE EXEMPLE OMEGA", "pharmacie", 50.0)
    ajouter(base, r, "900000702", "SELARL EXEMPLE SIGMA", "dentiste", 50.01)
    ajouter(base, r, "900000703", "SCP DURANDAL", "notaire", 50.05)
    ajouter(base, r, "900000704", "SCP DURANDO", "notaire", 50.06)
    selectionner(base, r, ["notaires", "pharmacies", "dentistes"])
    return r


PAGES_DEVINEES = {
    ("durandal.fr", "/"): html("<h1>Plomberie Martin</h1><p>Exempleville</p>"),   # la ville seule : non
    # nom + métier ne suffit pas pour un domaine deviné…
    ("etude-durandal.fr", "/"): html("<h1>Étude Durandal, notaires</h1><a href='/mentions-legales'>Mentions légales</a>"),
    # … mais le SIREN du cabinet sur ses mentions légales, oui (le code postal seul ne suffit plus
    # pour un domaine deviné depuis le 11/12/2026 : il faut le SIREN ou la rue)
    ("etude-durandal.fr", "/mentions-legales"): html("<p>Étude Durandal, 99000 Exempleville, RCS 900 000 703</p>"),
    ("durando.fr", "/"): html("<h1>Bienvenue</h1><p>Exempleville</p>"),
}


def test_osm_telephone_et_domaine_devine(base):
    r = preparer(base)
    bilan = lancer(base, r, PAGES_DEVINEES)
    tels = {t["siren"]: dict(t) for t in base.execute("SELECT * FROM telephones")}
    omega = tels["900000701"]
    assert omega["numero"] == "03 20 00 11 22" and omega["source"] == SOURCE_OSM
    assert omega["source_url"] == "https://www.openstreetmap.org/node/11" and omega["lu_le"]
    assert "900000702" not in tels                         # portable d'OSM : pas gardé
    assert bilan.telephones_osm == 1

    sites = {s["siren"]: dict(s) for s in base.execute("SELECT * FROM sites")}
    assert sites["900000703"]["statut"] == "trouvé" and sites["900000703"]["source"] == SOURCE_DEVINE
    assert sites["900000703"]["url"] == "https://etude-durandal.fr/"
    assert "SIREN" in sites["900000703"]["raison"] and "mentions-legales" in sites["900000703"]["raison"]
    assert sites["900000704"]["statut"] == "non trouvé"    # la ville seule ne suffit pas
    assert "nom de domaine deviné" in sites["900000704"]["raison"]
    assert bilan.categories["notaire"].devines == 1


def test_sans_devinette(base):
    r = preparer(base)
    lancer(base, r, PAGES_DEVINEES, deviner=False)
    assert base.execute("SELECT statut FROM sites WHERE siren = '900000703'").fetchone()[0] == "non trouvé"


def test_le_site_remplace_la_source_osm_du_meme_numero(base):
    from app.lecture.lecture_sites import _enregistrer  # noqa: F401  (même requête que la lecture)
    base.execute("INSERT INTO cabinets (siren, nom, categorie, raison_categorie, source, source_url, lu_le) "
                 "VALUES ('900000799', 'X', 'notaire', 't', 't', 't', 't')")
    base.execute("INSERT INTO telephones (siren, numero, type, source_url, lu_le, source) "
                 "VALUES ('900000799', '03 20 00 00 01', 'fixe', 'https://www.openstreetmap.org/node/1', 't', 'OpenStreetMap')")
    base.execute("""INSERT INTO telephones (siren, numero, type, source_url, lu_le, source)
               VALUES ('900000799', '03 20 00 00 01', 'fixe', 'https://x.test/contact', 'u', 'site')
               ON CONFLICT(siren, numero) DO UPDATE SET source_url = excluded.source_url, source = 'site'""")
    assert base.execute("SELECT source, source_url FROM telephones").fetchone()[:] == ("site", "https://x.test/contact")


def test_mise_a_niveau_d_une_ancienne_base(tmp_path):
    chemin = tmp_path / "ancienne.sqlite"
    ancienne = sqlite3.connect(chemin)
    ancienne.execute("CREATE TABLE telephones (siren TEXT, numero TEXT, type TEXT, source_url TEXT, lu_le TEXT, "
                     "PRIMARY KEY (siren, numero))")
    ancienne.execute("INSERT INTO telephones VALUES ('1', '03', 'fixe', 'u', 't')")
    ancienne.commit()
    ancienne.close()
    connexion = ouvrir_base(chemin)
    assert connexion.execute("SELECT source FROM telephones").fetchone()[0] == "site"
    connexion.close()


# ---------- LinkedIn ----------

def test_choisir_un_profil():
    resultats = [(r["link"], r["title"]) for r in charger("serper_linkedin.json")["organic"]]
    assert linkedin.choisir("Claire", "Exemple", resultats) == "https://fr.linkedin.com/in/claire-exemple-456"
    assert linkedin.choisir("Hugo", "Exemple", resultats) is None
    assert not linkedin.est_un_profil("https://fr.linkedin.com/company/x")
    assert not linkedin.est_un_profil("https://linkedin.com.piege.test/in/x")
    assert linkedin.requete("Claire", "Exemple", "notaire", "Exempleville") == \
        '"Claire Exemple" notaire Exempleville site:linkedin.com/in'


class FauxSerper:
    def __init__(self):
        self.requetes = []

    def __call__(self, requete):
        assert requete.url.host == "google.serper.dev"     # jamais linkedin.com
        q = json.loads(requete.content)["q"]
        self.requetes.append(q)
        if "Claire Exemple" in q:
            return httpx.Response(200, json=charger("serper_linkedin.json"))
        return httpx.Response(200, json={"organic": []})


def preparer_linkedin(base):
    r = creer_recherche(base)
    ajouter(base, r, "900000801", "SCP EXEMPLE", "notaire", 50.01)          # dirigeant registre : Claire Exemple
    ajouter(base, r, "900000802", "SCP PROTEGEE", "notaire", 50.02, dirigeant=False)
    base.execute("INSERT INTO dirigeants (siren, type, nom, prenoms, qualite, protege, source, lu_le) "
                 "VALUES ('900000802', 'personne', 'CACHE', 'Paul', 'Gérant', 1, 't', 't')")
    ajouter(base, r, "900000803", "SCP SITE", "avocat", 50.03, dirigeant=False)
    base.execute("INSERT INTO personnes (siren, prenom, nom, titre, decideur, rang, source_url, lu_le) "
                 "VALUES ('900000803', 'Hugo', 'Lu', 'Avocat associé', 1, 95, 'https://site.test/', 't')")
    selectionner(base, r, ["notaires", "avocats"])
    return r


def lancer_linkedin(base, r, api, cle="cle-de-test"):
    temps = FauxTemps()
    return asyncio.run(linkedin.chercher_linkedin(
        base, r, cle, transport_api=httpx.MockTransport(api),
        rythme=Rythme(5, horloge=temps.horloge, sommeil=temps.sommeil)))


def test_lien_linkedin_par_serper(base):
    r = preparer_linkedin(base)
    api = FauxSerper()
    bilan = lancer_linkedin(base, r, api)
    assert bilan.recherches == 2 and bilan.trouves == 1
    assert not any("Cache" in q for q in api.requetes)      # dirigeant protégé : jamais cherché
    liens = {(l["prenom"], l["nom"]): dict(l) for l in base.execute("SELECT * FROM liens_linkedin")}
    assert liens[("Claire", "Exemple")]["url"] == "https://fr.linkedin.com/in/claire-exemple-456"
    assert liens[("Claire", "Exemple")]["source"] == linkedin.SOURCE and liens[("Claire", "Exemple")]["lu_le"]
    assert liens[("Hugo", "Lu")]["url"] is None
    assert base.execute("SELECT SUM(recherches) FROM utilisation_serper").fetchone()[0] == 2
    # Relance : personne n'est recherché deux fois
    api2 = FauxSerper()
    bilan2 = lancer_linkedin(base, r, api2)
    assert api2.requetes == [] and bilan2.deja_cherches == 2


def test_linkedin_sans_cle(base):
    r = preparer_linkedin(base)
    api = FauxSerper()
    bilan = lancer_linkedin(base, r, api, cle=None)
    assert api.requetes == [] and bilan.recherches == 0
    assert base.execute("SELECT COUNT(*) FROM liens_linkedin").fetchone()[0] == 0
