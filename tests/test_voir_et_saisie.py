"""Lot B, partie 4 : boutons « Voir sur… » et téléphone, e-mail, site saisis à la main. Sans réseau."""

from urllib.parse import parse_qs, urlsplit

from tests.test_ecrans import client, client_banc  # noqa: F401  (fixtures)

from app.base import ouvrir_base
from app.liens import liens_voir
from app.main import app


def test_liens_de_recherche():
    liens = {l["court"]: l["url"] for l in liens_voir("SCP ALPHA", "notaire", "EXEMPLEVILLE")}
    assert set(liens) == {"Google", "LinkedIn"}                         # pas de Doctolib hors santé
    assert parse_qs(urlsplit(liens["Google"]).query)["q"] == ["SCP ALPHA notaire EXEMPLEVILLE"]
    assert urlsplit(liens["LinkedIn"]).hostname == "www.linkedin.com"
    sante = {l["court"]: l["url"] for l in liens_voir("MONSIEUR PAUL HENRY", "médecin", "Exempleville",
                                                       personne="Paul HENRY")}
    assert parse_qs(urlsplit(sante["Doctolib"]).query)["q"] == ["site:doctolib.fr Paul HENRY Exempleville"]
    assert "Paul+HENRY" in sante["LinkedIn"]
    assert liens_voir("PHARMACIE EPSILON", "pharmacie", "X")[-1]["court"] == "LinkedIn"   # pas de Doctolib


def test_boutons_sur_la_fiche_et_le_tableau(client_banc):
    page = client_banc.get("/cabinet/900000608").text                   # médecin du banc
    assert "Voir sur Google" in page and "Voir sur LinkedIn" in page and "Voir sur Doctolib" in page
    assert 'target="_blank" rel="noopener noreferrer"' in page
    assert "Voir sur Doctolib" not in client_banc.get("/cabinet/900000601").text
    assert "c.liens" in client_banc.get("/prospects").text


def test_saisie_a_la_main_jamais_ecrasee(client_banc):
    r = client_banc.put("/api/cabinets/900000601/saisie", json={"champ": "telephone", "valeur": "0320998877"})
    assert r.status_code == 200 and r.json()["telephone"]["valeur"] == "03 20 99 88 77"
    client_banc.put("/api/cabinets/900000601/saisie", json={"champ": "email", "valeur": "Direction@Etude-Alpha.test"})
    client_banc.put("/api/cabinets/900000601/saisie", json={"champ": "site", "valeur": "nouveau-site.test"})
    assert client_banc.put("/api/cabinets/900000601/saisie", json={"champ": "telephone", "valeur": "abc"}).status_code == 400
    assert client_banc.put("/api/cabinets/900000601/saisie", json={"champ": "email", "valeur": "pas-un-mail"}).status_code == 400
    assert client_banc.put("/api/cabinets/900000601/saisie", json={"champ": "nom", "valeur": "x"}).status_code == 400
    assert client_banc.put("/api/cabinets/999999999/saisie", json={"champ": "site", "valeur": "a.test"}).status_code == 404
    page = client_banc.get("/cabinet/900000601").text
    assert "03 20 99 88 77" in page and "saisi par vous" in page and "https://nouveau-site.test" in page
    from app.prospects import liste
    connexion = ouvrir_base(app.state.chemin_base)
    alpha = next(p for p in liste(connexion) if p["siren"] == "900000601")
    assert (alpha["telephone"], alpha["email"], alpha["site"]) == (
        "03 20 99 88 77", "direction@etude-alpha.test", "https://nouveau-site.test")
    assert alpha["email_fiabilite"] == "saisi par vous"
    # Une relance qui réécrit téléphones, e-mails et site ne touche pas aux saisies
    connexion.execute("DELETE FROM telephones WHERE siren = '900000601'")
    connexion.execute("UPDATE sites SET url = 'https://autre.test/' WHERE siren = '900000601'")
    connexion.commit()
    alpha = next(p for p in liste(connexion) if p["siren"] == "900000601")
    assert alpha["telephone"] == "03 20 99 88 77" and alpha["site"] == "https://nouveau-site.test"
    connexion.close()
    # Vide = effacer
    r = client_banc.put("/api/cabinets/900000601/saisie", json={"champ": "telephone", "valeur": ""})
    assert "telephone" not in r.json()
