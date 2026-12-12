"""Étapes 7 et 8 : les écrans branchés sur la base, la recherche en arrière-plan, le suivi.

Aucun appel réseau : registre, OpenStreetMap, sites et Reoon sont simulés.
"""

import asyncio
import io
import json
import time

import httpx
import pytest
from fastapi.testclient import TestClient

from tests.banc_lecture import AUJOURDHUI, _TempsFactice, preparer_base, transport_banc
from tests.test_registre import FauxRegistre, charger
from tests.test_sites import PAGES_WEB, _transport_public

from app.base import ouvrir_base
from app.lecture.lecture_sites import lire_sites
from app.main import app
from app.moteur import Dependances, Moteur
from app.registre.client import Rythme
from app.sites.verification import Politesse


class Rapide:
    """Horloge et sommeil factices : aucune vraie attente dans les tests."""

    def __init__(self):
        self.t = 0.0

    def horloge(self):
        return self.t

    async def sommeil(self, s):
        self.t += s
        await asyncio.sleep(0)


class FauxAPI(FauxRegistre):
    """Registre (géocodage, near_point) + OpenStreetMap + Reoon, simulés."""

    def __call__(self, requete):
        if "overpass" in requete.url.host:
            return httpx.Response(200, json=charger("overpass_zone.json"))
        if requete.url.path == "/search":                 # recherche par dirigeant
            return httpx.Response(200, json=charger("dirigeant_autres_societes.json"))
        if requete.url.host == "emailverifier.reoon.com":
            return httpx.Response(200, json={"status": "safe"})
        if requete.url.path == "/near_point" and requete.url.params.get("per_page") == "1":
            if requete.url.params["activite_principale"].endswith(("Y", "H")):   # NAF 2025 : refusés
                return httpx.Response(400, json=charger("code_refuse.json"))
            return httpx.Response(200, json={"results": [], "total_results": 42})
        return super().__call__(requete)


def dependances(cle_reoon=None):
    rapide = Rapide()
    return Dependances(
        transport_api=httpx.MockTransport(FauxAPI()),
        transport_sites=_transport_public(PAGES_WEB, {"intranet.test": "10.0.0.5"}),
        politesse=Politesse(horloge=rapide.horloge, sommeil=rapide.sommeil),
        rythme_api=Rythme(1000, horloge=rapide.horloge, sommeil=rapide.sommeil),
        sommeil=rapide.sommeil, cle_serper=None, cle_reoon=cle_reoon, officiel_auto=False)


@pytest.fixture
def client(tmp_path):
    """L'application sur une base vide, sans réseau."""
    app.state.chemin_base = tmp_path / "donnees" / "prospecteur.sqlite"
    app.state.dependances = dependances()
    app.state.moteur = Moteur()
    with TestClient(app) as c:
        yield c
    for travail in app.state.moteur.travaux.values():
        travail.arreter()
        travail.attendre(10)
    app.state.chemin_base = app.state.dependances = None


@pytest.fixture
def client_banc(client):
    """L'application avec les 8 cabinets du banc de l'étape 4, lus."""
    connexion = ouvrir_base(app.state.chemin_base)
    r = preparer_base(connexion)
    temps = _TempsFactice()
    asyncio.run(lire_sites(connexion, r, transport_sites=transport_banc(), aujourdhui=AUJOURDHUI,
                           politesse=Politesse(horloge=temps.horloge, sommeil=temps.sommeil)))
    connexion.execute("UPDATE recherches SET metiers = ? WHERE id = ?", (json.dumps(["notaires", "avocats"]), r))
    connexion.commit()
    connexion.close()
    return client


def attendre_fin(client, numero, delai=30):
    fin = time.monotonic() + delai
    while time.monotonic() < fin:
        etat = client.get(f"/api/recherches/{numero}").json()
        if etat["etat"] != "en marche":
            return etat
        time.sleep(0.05)
    raise AssertionError("la recherche ne se termine pas")


# ---------- Les écrans répondent ----------

@pytest.mark.parametrize("adresse, titre", [
    ("/", "Vos prospects,"),
    ("/prospects", "Aucun prospect"),
    ("/reglages", "Réglages,"),
])
def test_ecrans_sur_base_vide(client, adresse, titre):
    reponse = client.get(adresse)
    assert reponse.status_code == 200 and titre in reponse.text
    assert "Mes prospects" in reponse.text and "Priorité" not in reponse.text and "/ 100" not in reponse.text


def test_recherche_en_cours_sans_recherche_renvoie_a_l_accueil(client):
    reponse = client.get("/recherche-en-cours", follow_redirects=False)
    assert reponse.status_code == 303 and reponse.headers["location"] == "/"


def test_feuille_de_style_servie(client):
    assert client.get("/static/style.css").status_code == 200


def test_prospects_et_fiche_sur_le_banc(client_banc):
    texte = client_banc.get("/prospects").text
    assert "8 prospects" in texte and "Exempleville" in texte
    donnees = json.loads(texte.split("window.CABINETS = ")[1].split(";\n")[0])
    alpha = next(c for c in donnees if c["siren"] == "900000601")
    assert alpha["decideur"] == "Claire DUPONT" and alpha["telephone"] == "03 20 11 22 33"
    assert alpha["email"] == "c.dupont@etude-alpha.test" and alpha["email_fiabilite"] == "publiée"
    assert alpha["type"] == "Partenaire" and {c["type"] for c in donnees} == {"Partenaire", "Client à démarcher"}
    assert "aucun conseiller en patrimoine cité" not in alpha["signaux"] and "succession" in alpha["signaux"]
    fiche = client_banc.get("/cabinet/900000601").text
    assert "SCP ALPHA" in fiche and "Contexte" in fiche and "non publiée" in fiche
    assert "L&#39;office notarial Alpha" in fiche and "https://etude-alpha.test/l-etude" in fiche
    assert "Avant le premier contact" in fiche                     # rappel RGPD
    assert client_banc.get("/cabinet/999999999").status_code == 404


def test_suivi_notes_et_relance(client_banc):
    r = client_banc.put("/api/cabinets/900000601/suivi", json={"statut": "RDV pris", "date_rdv": "2026-12-15T09:30"})
    assert r.status_code == 200 and r.json()["date_rdv"] == "2026-12-15T09:30"
    assert client_banc.put("/api/cabinets/900000601/suivi", json={"statut": "Inventé"}).status_code == 400
    note = client_banc.post("/api/cabinets/900000601/notes", json={"texte": "Rappeler en janvier."}).json()
    assert note["texte"] == "Rappeler en janvier."
    assert client_banc.post("/api/cabinets/900000601/notes", json={"texte": "  "}).status_code == 400
    # Une relance de la lecture ne touche ni le suivi ni les notes
    connexion = ouvrir_base(app.state.chemin_base)
    asyncio.run(lire_sites(connexion, 1, transport_sites=transport_banc()))
    connexion.close()
    fiche = client_banc.get("/cabinet/900000601").text
    assert "Rappeler en janvier." in fiche and '"suivi": "RDV pris"' in fiche
    donnees = client_banc.get("/prospects").text
    assert '"suivi": "RDV pris"' in donnees
    client_banc.delete(f"/api/cabinets/900000601/notes/{note['id']}", headers={"content-type": "application/json"})
    assert "Rappeler en janvier." not in client_banc.get("/cabinet/900000601").text


def test_suppression_d_un_cabinet(client_banc):
    assert client_banc.request("DELETE", "/api/cabinets/900000601", json={}).status_code == 400   # sans confirmation
    assert client_banc.request("DELETE", "/api/cabinets/900000601", json={"confirmation": True}).status_code == 200
    assert client_banc.get("/cabinet/900000601").status_code == 404
    connexion = ouvrir_base(app.state.chemin_base)
    for table in ("cabinets", "personnes", "emails", "telephones", "signaux", "selections", "lectures"):
        assert connexion.execute(f"SELECT COUNT(*) FROM {table} WHERE siren = '900000601'").fetchone()[0] == 0
    assert connexion.execute("SELECT raison FROM exclusions WHERE siren = '900000601'").fetchone()[0]
    connexion.close()
    assert "7 prospects" in client_banc.get("/prospects").text


# ---------- Sécurité de l'application locale ----------

def test_demandes_d_un_autre_site_refusees(client_banc):
    assert client_banc.put("/api/cabinets/900000601/suivi", json={"statut": "Contacté"},
                           headers={"Origin": "https://site-malveillant.example"}).status_code == 403
    assert client_banc.post("/api/cabinets/900000601/notes", content="texte=x",
                            headers={"content-type": "application/x-www-form-urlencoded"}).status_code == 415
    assert client_banc.get("/prospects", headers={"host": "piege.example"}).status_code == 403


# ---------- Recherche complète en arrière-plan ----------

def test_estimation(client):
    r = client.get("/api/estimation", params={"ville": "Exempleville", "rayon": 10, "metiers": "notaires,courtiers"})
    assert r.status_code == 200 and r.json()["nombre"] == 84      # 42 par code accepté (NAF 2025 refusés)
    assert client.get("/api/estimation", params={"ville": "Nullepart", "rayon": 10, "metiers": "notaires"}).status_code == 400
    assert client.get("/api/estimation", params={"ville": "Exempleville", "rayon": 10, "metiers": "pirates"}).status_code == 400


def test_recherche_complete_en_arriere_plan(client):
    r = client.post("/api/recherches", json={"ville": "Exempleville", "rayon": 10, "metiers": ["notaires", "avocats", "courtiers"]})
    assert r.status_code == 200
    numero = r.json()["numero"]
    assert client.get(f"/recherche-en-cours?n={numero}").status_code == 200
    etat = attendre_fin(client, numero)
    assert etat["etat"] == "terminée" and etat["pourcentage"] == 100, etat
    etapes = {e["cle"]: e for e in etat["etapes"]}
    assert etapes["lister"]["etat"] == "faite" and "retenus" in etapes["lister"]["compte"]
    assert etapes["sites"]["etat"] == etapes["lire"]["etat"] == etapes["fiches"]["etat"] == "faite"
    assert etapes["verifier"]["etat"] == "sautée" and "pas de clé" in etapes["verifier"]["compte"]
    assert etat["comptes"]["selectionnes"] > 0 and etat["comptes"]["sites_trouves"] >= 1
    page = client.get("/prospects").text
    assert f'{etat["comptes"]["selectionnes"]} prospects' in page
    # Deux recherches à la fois : refusé
    assert client.post("/api/recherches", json={"ville": "", "rayon": 10, "metiers": ["notaires"]}).status_code == 400


def test_arreter_une_recherche(client):
    class Lente(FauxAPI):
        def __call__(self, requete):
            time.sleep(0.05)
            return super().__call__(requete)

    app.state.dependances.transport_api = httpx.MockTransport(Lente())
    numero = client.post("/api/recherches", json={"ville": "Exempleville", "rayon": 10,
                                                  "metiers": ["notaires", "avocats"]}).json()["numero"]
    assert client.post("/api/recherches", json={"ville": "Exempleville", "rayon": 10,
                                                "metiers": ["notaires"]}).status_code == 409
    assert client.post(f"/api/recherches/{numero}/arreter", json={}).status_code == 200
    etat = attendre_fin(client, numero)
    assert etat["etat"] in ("arrêtée", "terminée")
    if etat["etat"] == "arrêtée":
        assert any(e["etat"] == "sautée" for e in etat["etapes"])


def test_cent_cinquante_de_plus(client):
    numero = client.post("/api/recherches", json={"ville": "Exempleville", "rayon": 10,
                                                  "metiers": ["notaires", "avocats", "courtiers"]}).json()["numero"]
    rid = attendre_fin(client, numero)["recherche_id"]
    connexion = ouvrir_base(app.state.chemin_base)
    avant = connexion.execute("SELECT COUNT(*) FROM selections").fetchone()[0]
    connexion.execute("DELETE FROM selections WHERE rang > 1")       # on fait comme s'il restait des cabinets
    connexion.commit()
    connexion.close()
    assert "150 de plus" in client.get("/prospects").text
    numero2 = client.post(f"/api/recherches/{rid}/plus", json={}).json()["numero"]
    attendre_fin(client, numero2)
    connexion = ouvrir_base(app.state.chemin_base)
    assert connexion.execute("SELECT COUNT(*) FROM selections").fetchone()[0] == avant
    assert connexion.execute("SELECT COUNT(*) FROM recherches").fetchone()[0] == 1   # pas de nouvelle recherche
    connexion.close()


def test_lecture_du_site_du_cgp(client):
    from tests.test_cgp_et_fiche import transport_cgp
    app.state.dependances.transport_sites = transport_cgp()
    r = client.post("/api/cgp/lire", json={"url": "exemple-patrimoine.test"})
    assert r.status_code == 200
    assert [s["nom"] for s in r.json()["specialites"]][0] == "Transmission"
    page = client.get("/").text                                       # spécialités et site retenus
    assert "exemple-patrimoine.test" in page and '"cochee": true' in page
