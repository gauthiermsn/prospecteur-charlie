"""« Voir sur Google » comme outil principal pour compléter (11/12/2026). Sans réseau.

Boutons Google et Google Maps, saisie rapide dans le tableau (on colle, on devine le champ),
lecture du site indiqué par le CGP (avertissement si le SIREN d'une autre société y est), filtre
« Sans téléphone ». Pages fictives sur des domaines .test.
"""

from urllib.parse import parse_qs, urlsplit

import httpx
import pytest

from tests.banc_lecture import _TempsFactice
from tests.test_ecrans import client, client_banc  # noqa: F401  (fixtures)

from app.base import ouvrir_base
from app.liens import liens_voir
from app.main import app
from app.prospects import deviner_champ, liste
from app.sites.reseau import TransportPublic
from app.sites.verification import Politesse

ALPHA = "900000601"   # SCP ALPHA, notaire du banc


def html(texte):
    return httpx.Response(200, headers={"content-type": "text/html; charset=utf-8"},
                          text=f"<html><body>{texte}</body></html>")


def brancher_site(pages):
    """Le faux web : {(hôte, chemin): réponse}. Aucune vraie attente entre deux pages."""
    async def resoudre(hote, port, delai):
        return ["93.184.216.34"]

    def repondre(requete):
        return pages.get((requete.headers["Host"], requete.url.path), httpx.Response(404, text="introuvable"))

    temps = _TempsFactice()
    app.state.dependances.transport_sites = TransportPublic(resoudre=resoudre, interne=httpx.MockTransport(repondre))
    app.state.dependances.politesse = Politesse(horloge=temps.horloge, sommeil=temps.sommeil)


# ---------- Boutons Google et Google Maps ----------

def test_google_et_google_maps_en_premier():
    liens = liens_voir("SCP ALPHA", "notaire", "EXEMPLEVILLE", adresse="1 RUE EXEMPLE 99000 EXEMPLEVILLE")
    assert [l["court"] for l in liens] == ["Google", "Google Maps", "LinkedIn"]
    assert [l["principal"] for l in liens] == [True, True, False]
    maps = urlsplit(liens[1]["url"])
    assert maps.hostname == "www.google.com" and maps.path == "/maps/search/"
    assert parse_qs(maps.query)["query"] == ["SCP ALPHA 1 RUE EXEMPLE 99000 EXEMPLEVILLE"]
    # sans adresse : la ville ; pour une personne : pas de Maps
    assert parse_qs(urlsplit(liens_voir("SCP ALPHA", "notaire", "EXEMPLEVILLE")[1]["url"]).query)["query"] == [
        "SCP ALPHA EXEMPLEVILLE"]
    assert "Google Maps" not in [l["court"] for l in liens_voir("SCP ALPHA", "notaire", "X", personne="Jean ALPHA")]


def test_boutons_sur_le_tableau_et_la_fiche(client_banc):
    ligne = next(p for p in liste(ouvrir_base(app.state.chemin_base)) if p["siren"] == ALPHA)
    assert [l["court"] for l in ligne["liens"] if l["principal"]] == ["Google", "Google Maps"]
    page = client_banc.get("/prospects").text
    assert "lien-principal" in page and "saisie-rapide" in page and "Sans téléphone" in page
    fiche = client_banc.get(f"/cabinet/{ALPHA}").text
    assert "Voir sur Google Maps" in fiche and 'class="bouton bouton-plein" href="https://www.google.com/maps' in fiche


# ---------- Saisie rapide : on colle, on devine le champ ----------

@pytest.mark.parametrize("colle, champ", [
    ("+33 (0)3 20 11 22 33", "telephone"), ("03.20.11.22.33", "telephone"), ("0320112233", "telephone"),
    ("03-20-11-22-33", "telephone"), ("Contact@Etude-Alpha.test", "email"),
    ("www.etude-alpha.test", "site"), ("https://etude-alpha.test/contact", "site"), ("bonjour", "site"),
])
def test_deviner_le_champ(colle, champ):
    assert deviner_champ(colle) == champ


def test_saisie_rapide_nettoie_et_met_la_ligne_a_jour(client_banc):
    r = client_banc.post(f"/api/cabinets/{ALPHA}/saisie-rapide", json={"valeur": "+33 (0)3 20 99 88 77"})
    assert r.status_code == 200 and r.json()["champ"] == "telephone"
    assert r.json()["ligne"]["telephone"] == "03 20 99 88 77"
    r = client_banc.post(f"/api/cabinets/{ALPHA}/saisie-rapide", json={"valeur": " Direction@Etude-Alpha.test "})
    assert r.json()["champ"] == "email" and r.json()["ligne"]["email"] == "direction@etude-alpha.test"
    # source « saisi par vous » + date, comme la saisie de la fiche
    connexion = ouvrir_base(app.state.chemin_base)
    saisie = connexion.execute("SELECT valeur, saisi_le FROM saisies WHERE siren = ? AND champ = 'telephone'",
                               (ALPHA,)).fetchone()
    assert saisie["valeur"] == "03 20 99 88 77" and saisie["saisi_le"]
    connexion.close()
    # refusés avec un message clair
    assert client_banc.post(f"/api/cabinets/{ALPHA}/saisie-rapide", json={"valeur": "06 12"}).status_code == 400
    assert client_banc.post(f"/api/cabinets/{ALPHA}/saisie-rapide", json={"valeur": "+44 20 7946 0958"}).status_code == 400
    assert client_banc.post(f"/api/cabinets/{ALPHA}/saisie-rapide", json={"valeur": ""}).status_code == 400
    assert client_banc.post("/api/cabinets/999999999/saisie-rapide", json={"valeur": "a.test"}).status_code == 404


# ---------- Site collé : lu avec les règles habituelles ----------

SITE_DU_CGP = {
    ("nouveau-alpha.test", "/robots.txt"): httpx.Response(404),
    ("nouveau-alpha.test", "/"): html(
        "<nav><a href='/contact'>Contact</a> <a href='/mentions-legales'>Mentions légales</a></nav>"
        "<h1>Office notarial</h1><p>Accueil : 03 20 44 55 66 — accueil@nouveau-alpha.test</p>"),
    ("nouveau-alpha.test", "/contact"): html("<p>Écrivez-nous : accueil@nouveau-alpha.test</p>"),
    ("nouveau-alpha.test", "/mentions-legales"): html("<p>Éditeur : SCP Alpha, RCS 900 000 601.</p>"),
}


def test_site_colle_lu_avec_la_source_site_indique(client_banc):
    brancher_site(SITE_DU_CGP)
    connexion = ouvrir_base(app.state.chemin_base)
    ancien = connexion.execute("SELECT COUNT(*) FROM emails WHERE siren = ?", (ALPHA,)).fetchone()[0]
    assert ancien  # le banc a lu un autre site avant
    connexion.close()

    r = client_banc.post(f"/api/cabinets/{ALPHA}/saisie-rapide", json={"valeur": "nouveau-alpha.test"})
    assert r.json()["champ"] == "site"
    r = client_banc.post(f"/api/cabinets/{ALPHA}/lire-site", json={})
    assert r.status_code == 200 and r.json()["statut"] == "lu" and r.json()["avertissement"] is None
    assert "1 téléphone" in r.json()["message"]
    assert r.json()["ligne"]["telephone"] == "03 20 44 55 66"

    connexion = ouvrir_base(app.state.chemin_base)
    tel = connexion.execute("SELECT source, source_url FROM telephones WHERE siren = ? AND numero = '03 20 44 55 66'",
                            (ALPHA,)).fetchone()
    assert tel["source"] == "site indiqué par vous" and tel["source_url"].startswith("https://nouveau-alpha.test")
    site = connexion.execute("SELECT statut, url, source FROM sites WHERE siren = ?", (ALPHA,)).fetchone()
    assert tuple(site) == ("trouvé", "https://nouveau-alpha.test", "site indiqué par vous")
    # ce que disait l'ancien site est remplacé
    emails = [e[0] for e in connexion.execute("SELECT adresse FROM emails WHERE siren = ?", (ALPHA,))]
    assert emails == ["accueil@nouveau-alpha.test"]
    connexion.close()
    assert "site indiqué par vous" in client_banc.get(f"/cabinet/{ALPHA}").text


def test_site_colle_d_une_autre_societe_avertissement(client_banc):
    pages = dict(SITE_DU_CGP)
    pages[("nouveau-alpha.test", "/mentions-legales")] = html("<p>Éditeur : Société Exemple Autre, RCS 900 000 699.</p>")
    brancher_site(pages)
    client_banc.post(f"/api/cabinets/{ALPHA}/saisie-rapide", json={"valeur": "nouveau-alpha.test"})
    r = client_banc.post(f"/api/cabinets/{ALPHA}/lire-site", json={}).json()
    assert r["statut"] == "lu" and "900000699" in r["avertissement"]       # lu quand même (choix du CGP)
    assert r["ligne"]["telephone"] == "03 20 44 55 66" and "900000699" in r["ligne"]["avertissement_site"]
    fiche = client_banc.get(f"/cabinet/{ALPHA}").text
    assert "Attention : ce site affiche le SIREN" in fiche and "900000699" in fiche


def test_site_colle_qui_interdit_les_robots(client_banc):
    pages = dict(SITE_DU_CGP)
    pages[("nouveau-alpha.test", "/robots.txt")] = httpx.Response(200, text="User-agent: *\nDisallow: /")
    brancher_site(pages)
    client_banc.post(f"/api/cabinets/{ALPHA}/saisie-rapide", json={"valeur": "nouveau-alpha.test"})
    r = client_banc.post(f"/api/cabinets/{ALPHA}/lire-site", json={}).json()
    assert r["statut"] == "robots.txt interdit" and r["message"].startswith("Site non lu")


def test_lire_site_sans_site_saisi(client_banc):
    assert client_banc.post(f"/api/cabinets/{ALPHA}/lire-site", json={}).status_code == 400


def test_mention_openstreetmap_sur_la_fiche(client_banc):
    assert "contributeurs d'OpenStreetMap" not in client_banc.get(f"/cabinet/{ALPHA}").text.replace("&#39;", "'")
    connexion = ouvrir_base(app.state.chemin_base)
    connexion.execute("INSERT INTO telephones (siren, numero, type, source_url, lu_le, source) VALUES "
                      "(?, '03 20 00 00 09', 'fixe', 'https://www.openstreetmap.org/node/1', '2026-12-11', 'OpenStreetMap')",
                      (ALPHA,))
    connexion.commit()
    connexion.close()
    assert "contributeurs d'OpenStreetMap" in client_banc.get(f"/cabinet/{ALPHA}").text.replace("&#39;", "'")
