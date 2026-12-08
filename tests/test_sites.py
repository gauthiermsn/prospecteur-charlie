"""Étape 3 : sélection, sites web (OpenStreetMap, Serper), vérification, sécurité.

Aucun appel réseau : Overpass, Serper, le DNS et les sites (.test) sont simulés.
"""

import asyncio
import json
from datetime import datetime
from pathlib import Path

import httpx
import pytest

from app.base import ouvrir_base
from app.registre.client import Rythme
from app.selection import candidats, noter, selectionner
from app.sites import osm, serper
from app.sites.filtres import (mots_distinctifs, nom_correspond_domaine, raison_refus,
                               similarite_noms)
from app.sites.recherche_sites import SOURCE_OSM, SOURCE_SERPER, chercher_sites
from app.sites.reseau import AdresseInterdite, TransportPublic, client_sites
from app.sites.verification import Politesse

ICI = Path(__file__).parent
API = ICI / "donnees_api"
PAGES = ICI / "sites_fictifs"
IP_PUBLIQUE = "93.184.215.14"


def charger(nom):
    return json.loads((API / nom).read_text(encoding="utf-8"))


class FauxTemps:
    def __init__(self):
        self.maintenant, self.sommeils = 0.0, []

    def horloge(self):
        return self.maintenant

    async def sommeil(self, s):
        self.sommeils.append(s)
        self.maintenant += s


# ---------- Base de test : une recherche et des cabinets fictifs ----------

def creer_recherche(connexion, rayon=10):
    return connexion.execute(
        """INSERT INTO recherches (ville, code_insee, latitude, longitude, rayon_km, metiers,
           lancee_le, source) VALUES ('Exempleville', '99001', 50.0, 3.0, ?, '[]', ?, 'test')""",
        (rayon, datetime.now().isoformat())).lastrowid


def ajouter(connexion, recherche_id, siren, nom, categorie, lat, *, tranche="11", nature="5485",
            opposition=0, dirigeant=True, distance=None):
    maintenant = datetime.now().isoformat()
    connexion.execute(
        """INSERT INTO cabinets (siren, nom, categorie, raison_categorie, nature_juridique,
           tranche_effectif, opposition_prospection, source, source_url, lu_le)
           VALUES (?, ?, ?, 'test', ?, ?, ?, 'test', 'https://exemple.test', ?)""",
        (siren, nom, categorie, nature, tranche, opposition, maintenant))
    distance = distance if distance is not None else round((lat - 50.0) * 111.19, 2)
    connexion.execute("INSERT INTO etablissements VALUES (?, ?, 'adresse', '99000', 'EXEMPLEVILLE', ?, 3.0, ?, 1, 'test', ?)",
                      (siren + "00011", siren, lat, distance, maintenant))
    if dirigeant:
        connexion.execute("INSERT INTO dirigeants (siren, type, nom, prenoms, qualite, source, lu_le) "
                          "VALUES (?, 'personne', 'EXEMPLE', 'Claire', 'Gérant', 'test', ?)", (siren, maintenant))
    connexion.execute("INSERT INTO recherche_cabinets VALUES (?, ?, ?, ?)",
                      (recherche_id, siren, siren + "00011", distance))


@pytest.fixture
def base(tmp_path):
    connexion = ouvrir_base(tmp_path / "test.sqlite")
    yield connexion
    connexion.close()


# ---------- A. Sélection ----------

def test_selection_regles(base):
    r = creer_recherche(base)
    ajouter(base, r, "900000201", "NOTAIRE PROCHE", "notaire", 50.01)
    ajouter(base, r, "900000202", "AVOCAT LOIN", "avocat", 50.08, tranche="01", dirigeant=False)
    ajouter(base, r, "900000203", "EI SANS SALARIE", "avocat", 50.01, nature="1000", tranche="NN")
    ajouter(base, r, "900000204", "EI SANS TRANCHE", "avocat", 50.01, nature="1000", tranche=None)
    ajouter(base, r, "900000205", "EI AVEC SALARIES", "avocat", 50.02, nature="1000", tranche="02")
    ajouter(base, r, "900000206", "REFUSE LA PROSPECTION", "notaire", 50.01, opposition=1)
    ajouter(base, r, "900000207", "JURIDIQUE INCONNU", "inconnu", 50.01)
    ajouter(base, r, "900000208", "COMPTABLE NON COCHE", "expert-comptable", 50.01)

    choisis = candidats(base, r, ["notaires", "avocats"])
    assert [c.siren for c in choisis] == ["900000201", "900000205", "900000202"]
    assert choisis[0].explication == "10 à 49 salariés (+28) · 1,1 km (+36) · dirigeant nommé (+20)"
    assert choisis[0].score == 84

    # Refus de prospection : caché par défaut, visible avec l'option
    avec_refus = candidats(base, r, ["notaires", "avocats"], afficher_refus=True)
    assert "900000206" in [c.siren for c in avec_refus]


def test_selection_par_lots_de_150(base):
    r = creer_recherche(base)
    for i in range(320):
        ajouter(base, r, f"9100{i:05d}", f"CABINET {i}", "notaire", 50.0 + i / 10000)
    premier = selectionner(base, r, ["notaires"])
    deuxieme = selectionner(base, r, ["notaires"])  # « 150 de plus »
    troisieme = selectionner(base, r, ["notaires"])
    assert (len(premier), len(deuxieme), len(troisieme)) == (150, 150, 20)
    assert not {c.siren for c in premier} & {c.siren for c in deuxieme}
    assert base.execute("SELECT MAX(rang) FROM selections").fetchone()[0] == 320


def test_note_bornee():
    assert noter("53", 0.0, 10, True)[0] == 100
    assert noter(None, 10.0, 10, False)[0] == 0


# ---------- B. Filtres ----------

@pytest.mark.parametrize("url, refuse", [
    ("https://www.pagesjaunes.fr/pros/1", True),
    ("https://fr.linkedin.com/company/x", True),
    ("https://www.societe.com/societe/x.html", True),
    ("https://annuaire-entreprises.data.gouv.fr/entreprise/900000001", True),
    ("https://www.doctrine.fr/p/avocat/x", True),
    ("https://annuaire-avocats-exemple.test/", True),
    ("https://www.notaires.fr/fr/notaire/x", True),            # annuaire des notaires
    ("https://notaires.fr", True),
    ("https://etude-alpha-beta.notaires.fr/", False),           # vrai site d'une étude
    ("https://cnb.avocat.fr/annuaire", True),
    ("https://dupont.avocat.fr/", False),                       # vrai site d'un avocat
    ("https://cabinet-exemple.test/", False),
    ("http://192.0.2.1/", True),
])
def test_raison_refus(url, refuse):
    assert (raison_refus(url) is not None) is refuse


def test_noms():
    assert mots_distinctifs("SCP Dupont-Martin & Associés, notaires") == {"dupont", "martin"}
    assert mots_distinctifs("SELARL EXEMPLE AVOCATS") == {"exemple"}
    assert similarite_noms("SCP ALPHA ET BETA", "Office notarial Alpha et Beta") == 1.0
    assert similarite_noms("CABINET GAMMA", "Cabinet Delta") == 0.0
    assert similarite_noms("OFFICE NOTARIAL ETA", "Eta") == 1.0          # même nom court
    assert similarite_noms("ETA CONSEIL ZETA", "Eta Immobilier") == 0.0   # un mot court seul
    assert nom_correspond_domaine("Cabinet Gamma", "https://www.gamma-avocats.test/")
    assert nom_correspond_domaine("SCP Alpha et Beta", "etude-alpha.notaires.fr")
    assert nom_correspond_domaine("Alpha Beta Gamma", "abg-conseil.test")  # initiales
    assert not nom_correspond_domaine("Cabinet Gamma", "delta.test")


def test_serper_choisit_le_premier_site_valable():
    resultats = [(r["link"], r["title"]) for r in charger("serper_gamma.json")["organic"]]
    assert serper.choisir("CABINET GAMMA", resultats) == "https://www.gamma-avocats.test/"
    resultats = [(r["link"], r["title"]) for r in charger("serper_eta.json")["organic"]]
    assert serper.choisir("OFFICE NOTARIAL ETA", resultats) is None


def test_cle_serper_jamais_obligatoire(monkeypatch):
    import keyring
    monkeypatch.setattr(keyring, "get_password", lambda *a: None)
    monkeypatch.delenv("SERPER_API_KEY", raising=False)
    assert serper.lire_cle() is None
    monkeypatch.setenv("SERPER_API_KEY", " cle-de-test ")
    assert serper.lire_cle() == "cle-de-test"


@pytest.mark.parametrize("reponse", [
    httpx.Response(200, headers={"content-type": "text/html"}, text="<html><p>Error: runtime error</p></html>"),
    httpx.Response(200, json={"elements": [], "remark": "runtime error: Query timed out"}),
])
def test_overpass_page_d_erreur_passe_au_miroir_suivant(reponse):
    appels = []

    def repondre(requete):
        appels.append(requete.url.host)
        return reponse if len(appels) == 1 else httpx.Response(200, json=charger("overpass_zone.json"))

    temps = FauxTemps()

    async def lire():
        async with httpx.AsyncClient(transport=httpx.MockTransport(repondre)) as client:
            return await osm.lieux_de_la_zone(client, 50.0, 3.0, 11.5, temps.sommeil)

    lieux = asyncio.run(lire())
    assert len(appels) == 2 and appels[0] != appels[1] and lieux
    assert temps.sommeils == [5.0]


def test_requete_overpass_une_seule_pour_la_zone():
    texte = osm.requete_overpass(50.0, 3.0, 11.5)
    assert "around:11500,50.000000,3.000000" in texte
    assert '"contact:website"' in texte and '["shop"="estate_agent"]' in texte


# ---------- Sécurité réseau ----------

def _transport_public(pages, adresses):
    async def resoudre(hote, port, delai):
        return [adresses.get(hote, IP_PUBLIQUE)]

    def repondre(requete):
        hote = requete.headers["Host"]
        chemin = requete.url.path
        return pages.get((hote, chemin), httpx.Response(404, text="introuvable"))

    return TransportPublic(resoudre=resoudre, interne=httpx.MockTransport(repondre))


@pytest.mark.parametrize("url", ["http://127.0.0.1/", "http://localhost/", "http://10.0.0.5/",
                                 "http://intranet.test/", "http://[::1]/"])
def test_adresses_non_publiques_refusees(url):
    transport = _transport_public({}, {"intranet.test": "192.168.1.10"})

    async def lire():
        async with client_sites("test", transport) as client:
            await client.get(url)

    with pytest.raises(AdresseInterdite):
        asyncio.run(lire())


def test_redirection_vers_adresse_privee_refusee():
    pages = {("piege.test", "/"): httpx.Response(302, headers={"Location": "http://intranet.test/admin"})}
    transport = _transport_public(pages, {"intranet.test": "10.0.0.5"})

    async def lire():
        async with client_sites("test", transport) as client:
            return await client.get("http://piege.test/")

    with pytest.raises(AdresseInterdite):
        asyncio.run(lire())


# ---------- B. Recherche des sites, de bout en bout ----------

def page(nom_fichier):
    return httpx.Response(200, headers={"content-type": "text/html; charset=utf-8"},
                          content=(PAGES / nom_fichier).read_bytes())


PAGES_WEB = {
    ("alpha-beta.notaires.fr", "/"): page("alpha-beta.html"),
    ("www.gamma-avocats.test", "/"): page("gamma-avocats.html"),
    ("delta-courtage.test", "/"): httpx.Response(302, headers={"Location": "http://intranet.test/"}),
    ("cabinet-zz.test", "/"): page("sans-rapport.html"),
    ("zeta-audit.test", "/robots.txt"): httpx.Response(
        200, headers={"content-type": "text/plain"}, text="User-agent: *\nDisallow: /\n"),
    ("zeta-audit.test", "/"): page("sans-rapport.html"),
}


class FausseAPI:
    """Overpass et Serper simulés."""

    def __init__(self, overpass_statut=200):
        self.overpass_statut = overpass_statut
        self.appels_overpass = 0
        self.requetes_serper = []

    def __call__(self, requete):
        if "overpass" in requete.url.host:
            self.appels_overpass += 1
            assert "ProspecteurCharlie" in requete.headers["User-Agent"]
            if self.overpass_statut != 200:
                return httpx.Response(self.overpass_statut)
            return httpx.Response(200, json=charger("overpass_zone.json"))
        assert requete.url.host == "google.serper.dev"
        assert requete.headers["X-API-KEY"] == "cle-de-test"
        q = json.loads(requete.content)["q"]
        self.requetes_serper.append(q)
        if q.startswith("CABINET GAMMA"):
            return httpx.Response(200, json=charger("serper_gamma.json"))
        if q.startswith("OFFICE NOTARIAL ETA"):
            return httpx.Response(200, json=charger("serper_eta.json"))
        return httpx.Response(200, json=charger("serper_vide.json"))


def preparer_zone(base):
    r = creer_recherche(base)
    ajouter(base, r, "900000101", "SCP ALPHA ET BETA", "notaire", 50.018)
    ajouter(base, r, "900000102", "CABINET GAMMA", "avocat", 50.027)
    ajouter(base, r, "900000103", "OFFICE NOTARIAL ETA", "notaire", 50.045)
    ajouter(base, r, "900000104", "EXEMPLE COURTAGE DELTA", "courtier", 50.01)
    ajouter(base, r, "900000105", "EXEMPLE EPSILON CONSEIL", "expert-comptable", 50.03)
    ajouter(base, r, "900000106", "ZETA AUDIT", "expert-comptable", 50.04)
    selectionner(base, r, ["notaires", "avocats", "courtiers", "experts-comptables"])
    return r


def lancer(base, r, api, cle="cle-de-test"):
    temps, temps_pages = FauxTemps(), FauxTemps()
    bilan = asyncio.run(chercher_sites(
        base, r, cle_serper=cle,
        transport_api=httpx.MockTransport(api),
        transport_sites=_transport_public(PAGES_WEB, {"intranet.test": "10.0.0.5"}),
        politesse=Politesse(horloge=temps_pages.horloge, sommeil=temps_pages.sommeil),
        rythme=Rythme(5, horloge=temps.horloge, sommeil=temps.sommeil),
        sommeil=temps.sommeil,
    ))
    return bilan, temps_pages


def test_recherche_des_sites(base):
    r = preparer_zone(base)
    api = FausseAPI()
    bilan, temps = lancer(base, r, api)

    sites = {s["siren"]: dict(s) for s in base.execute("SELECT * FROM sites")}
    # *.notaires.fr accepté, trouvé par OpenStreetMap
    assert sites["900000101"]["statut"] == "trouvé"
    assert sites["900000101"]["source"] == SOURCE_OSM
    assert sites["900000101"]["url"] == "https://alpha-beta.notaires.fr/"
    # Homonyme à 6 km écarté, puis trouvé par le moteur (annuaire PagesJaunes sauté)
    assert sites["900000102"]["source"] == SOURCE_SERPER
    assert sites["900000102"]["url"] == "https://www.gamma-avocats.test/"
    # Lien Facebook dans OSM et annuaires dans le moteur : rien de valable
    assert sites["900000103"]["statut"] == "non trouvé" and sites["900000103"]["url"] is None
    # Redirection vers une adresse privée : refusée
    assert sites["900000104"]["statut"] == "non trouvé"
    # Page sans le nom ni la ville : douteux
    assert sites["900000105"]["statut"] == "douteux"
    assert "ni le nom ni la ville" in sites["900000105"]["raison"]
    # robots.txt interdit : douteux, et la page d'accueil n'est pas lue
    assert sites["900000106"]["statut"] == "douteux" and "robots.txt" in sites["900000106"]["raison"]
    assert all(s["lu_le"] for s in sites.values())

    assert api.appels_overpass == 1                 # une seule requête pour la zone
    assert len(api.requetes_serper) == 5            # tous sauf celui trouvé par OSM
    assert bilan.recherches_serper == 5
    assert base.execute("SELECT SUM(recherches) FROM utilisation_serper").fetchone()[0] == 5
    assert bilan.categories["notaire"].osm == 1 and bilan.categories["avocat"].serper == 1
    assert bilan.categories["expert-comptable"].douteux == 2
    assert bilan.categories["notaire"].taux == 0.5
    assert temps.sommeils and all(1.0 <= s <= 2.0 for s in temps.sommeils)  # 1 à 2 s entre pages d'un site


def test_relance_ne_refait_pas_les_cabinets_traites(base):
    r = preparer_zone(base)
    lancer(base, r, FausseAPI())
    api = FausseAPI()
    bilan, _ = lancer(base, r, api)
    assert bilan.deja_traites == 6
    assert api.appels_overpass == 0 and api.requetes_serper == []


def test_sans_cle_serper(base):
    r = preparer_zone(base)
    api = FausseAPI()
    lancer(base, r, api, cle=None)
    assert api.requetes_serper == []
    statut, raison = base.execute("SELECT statut, raison FROM sites WHERE siren = '900000102'").fetchone()
    assert statut == "non trouvé" and "pas de clé Serper" in raison


def test_overpass_indisponible_ne_bloque_pas(base):
    r = preparer_zone(base)
    api = FausseAPI(overpass_statut=504)
    bilan, temps = lancer(base, r, api)
    assert api.appels_overpass == 6  # 2 miroirs × 3 tours
    assert any("OpenStreetMap" in a for a in bilan.avertissements)
    assert base.execute("SELECT url FROM sites WHERE siren = '900000102'").fetchone()[0] == \
        "https://www.gamma-avocats.test/"  # le moteur prend le relais
