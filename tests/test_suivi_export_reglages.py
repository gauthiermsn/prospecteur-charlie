"""Étape 8 : suivi, notes, export Excel, réglages (clés, dossier, sauvegarde, sans suite). Sans réseau."""

import io
import json
import sqlite3
from datetime import date
from pathlib import Path

import pytest
from openpyxl import load_workbook

from tests.test_ecrans import client, client_banc  # noqa: F401  (fixtures)

from app import prospects
from app.base import ouvrir_base
from app.export import _texte
from app.main import app


# ---------- Export Excel ----------

def test_export_excel_avec_sources_et_dates(client_banc):
    client_banc.put("/api/cabinets/900000601/suivi", json={"statut": "RDV pris", "date_rdv": "2026-12-15T09:30"})
    client_banc.post("/api/cabinets/900000601/notes", json={"texte": "=SOMME(A1:A9) piège"})
    reponse = client_banc.get("/export.xlsx")
    assert reponse.status_code == 200
    assert "spreadsheetml" in reponse.headers["content-type"]
    assert "attachment" in reponse.headers["content-disposition"]
    classeur = load_workbook(io.BytesIO(reponse.content))
    assert classeur.sheetnames == ["Prospects", "Contacts", "Lisez-moi"]
    feuille = classeur["Prospects"]
    titres = [c.value for c in feuille[1]]
    lignes = [dict(zip(titres, [c.value for c in l])) for l in feuille.iter_rows(min_row=2)]
    assert len(lignes) == 8
    alpha = next(l for l in lignes if l["SIREN"] == "900000601")
    assert alpha["Suivi"] == "RDV pris" and alpha["Date du RDV"] == "2026-12-15T09:30"
    assert alpha["Notes"].endswith("'=SOMME(A1:A9) piège") is False and "=SOMME" in alpha["Notes"]
    assert not str(alpha["Notes"]).startswith("=")                  # jamais exécuté comme une formule
    assert alpha["Source du registre"] == "banc" and alpha["Lu le"]
    assert alpha["Contexte en phrases"].startswith("Office notarial créé en")          # lot B
    assert feuille.cell(row=2, column=titres.index("Contexte en phrases") + 1).alignment.wrap_text
    contacts = classeur["Contacts"]
    entete = [c.value for c in contacts[1]]
    assert entete[-3:] == ["Source", "Page", "Lu le"]
    sortes = {l[2].value for l in contacts.iter_rows(min_row=2)}
    assert {"Décideur", "Téléphone", "E-mail", "Signal", "Site"} <= sortes
    assert all(l[7].value for l in contacts.iter_rows(min_row=2))      # chaque info a sa date
    assert "Rien n'est inventé" in " ".join(str(l[0].value) for l in classeur["Lisez-moi"].iter_rows())


def test_formules_neutralisees():
    assert _texte("=1+1") == "'=1+1" and _texte("+33 3 20") == "'+33 3 20" and _texte("@x") == "'@x"
    assert _texte("Notaire") == "Notaire" and _texte(12) == 12


# ---------- Clés : coffre Windows, jamais réaffichées ----------

def test_cles_dans_le_coffre_jamais_affichees(client, _isoler):
    coffre = _isoler
    r = client.post("/api/reglages/cle/reoon", json={"cle": "cle-reoon-secrete-9876"})
    assert r.status_code == 200 and r.json()["etat"] == "enregistrée (…9876)"
    assert coffre[("prospecteur-charlie", "reoon")] == "cle-reoon-secrete-9876"
    page = client.get("/reglages").text
    etat = json.loads(page.split("window.REGLAGES = ")[1].split(";</script>")[0])
    assert "cle-reoon-secrete" not in page and etat["cles"]["reoon"] == "enregistrée (…9876)"
    connexion = ouvrir_base(app.state.chemin_base)
    for (table,) in connexion.execute("SELECT name FROM sqlite_master WHERE type = 'table'"):
        for ligne in connexion.execute(f"SELECT * FROM {table}"):
            assert "cle-reoon-secrete" not in " ".join(map(str, ligne))
    connexion.close()
    assert client.post("/api/reglages/cle/reoon", json={"cle": "avec espace"}).status_code == 400
    assert client.post("/api/reglages/cle/inconnue", json={"cle": "abc"}).status_code == 400
    assert client.request("DELETE", "/api/reglages/cle/reoon", json={}).json()["etat"] == "aucune"
    assert ("prospecteur-charlie", "reoon") not in coffre


def test_ville_et_site_du_cabinet(client):
    assert client.post("/api/reglages/cabinet", json={"ville": "Exempleville", "site": "mon-cabinet.test"}).status_code == 200
    assert "mon-cabinet.test" in client.get("/reglages").text
    assert "mon-cabinet.test" in client.get("/").text                     # repris sur l'écran 1


# ---------- Dossier de données et sauvegarde ----------

def test_sauvegarde(client_banc):
    r = client_banc.post("/api/reglages/sauvegarde", json={})
    fichier = Path(r.json()["fichier"])
    assert fichier.exists() and fichier.parent.name == "sauvegardes"
    copie = sqlite3.connect(fichier)
    assert copie.execute("SELECT COUNT(*) FROM cabinets").fetchone()[0] == 8
    copie.close()


def test_changer_de_dossier_copie_sans_effacer(client_banc, tmp_path):
    ancien = Path(app.state.chemin_base)
    nouveau = tmp_path / "ailleurs"
    assert client_banc.post("/api/reglages/dossier", json={"dossier": "relatif/pas/bon"}).status_code == 400
    r = client_banc.post("/api/reglages/dossier", json={"dossier": str(nouveau)})
    assert r.status_code == 200 and (nouveau / "prospecteur.sqlite").exists()
    assert ancien.exists()                                                # l'ancien fichier est gardé
    from app import reglages
    assert reglages.dossier_donnees() == nouveau                          # retenu pour le prochain lancement


def test_ouvrir_le_dossier_sans_explorateur_dans_les_tests(client):
    assert client.post("/api/reglages/ouvrir-dossier", json={}).json()["ouvert"] is False


# ---------- Contacts sans suite depuis 6 mois ----------

def test_sans_suite_depuis_6_mois(client_banc):
    connexion = ouvrir_base(app.state.chemin_base)
    # Banc lu le 2026-12-08 ; six mois plus tard :
    plus_tard = date(2027, 7, 1)
    prospects.changer_suivi(connexion, "900000602", "RDV pris", "2027-01-10")
    connexion.execute("UPDATE suivi SET modifie_le = '2026-12-08' WHERE siren = '900000602'")
    prospects.ajouter_note(connexion, "900000603", "Note récente")
    connexion.execute("UPDATE notes SET cree_le = '2027-06-20' WHERE siren = '900000603'")
    connexion.commit()
    a_effacer = prospects.sans_suite(connexion, plus_tard)
    assert "900000602" not in a_effacer                              # RDV pris : gardé
    assert "900000603" not in a_effacer                              # note récente : gardé
    assert len(a_effacer) == 6
    assert prospects.sans_suite(connexion, date(2027, 1, 1)) == []  # moins de 6 mois : rien
    assert prospects.supprimer_sans_suite(connexion, plus_tard) == 6
    assert connexion.execute("SELECT COUNT(*) FROM exclusions").fetchone()[0] == 6
    connexion.close()


def test_sans_suite_demande_une_confirmation(client_banc):
    assert client_banc.post("/api/reglages/sans-suite", json={}).status_code == 400
    assert client_banc.post("/api/reglages/sans-suite", json={"confirmation": True}).status_code == 400  # liste obligatoire
    assert client_banc.post("/api/reglages/sans-suite", json={"confirmation": True, "sirens": []}).json() == {"supprimes": 0}


def test_sans_suite_liste_affichee_et_seulement_elle(client_banc):
    connexion = ouvrir_base(app.state.chemin_base)
    plus_tard = date(2027, 7, 1)
    detail = prospects.detail_sans_suite(connexion, plus_tard)
    assert len(detail) == 8 and {"siren", "nom", "metier", "suivi", "depuis"} <= set(detail[0])
    montres = [d["siren"] for d in detail[:3]] + ["999999999"]       # un SIREN étranger est ignoré
    assert prospects.supprimer_sans_suite(connexion, plus_tard, seulement=montres) == 3
    assert len(prospects.sans_suite(connexion, plus_tard)) == 5
    connexion.close()
    page = client_banc.get("/reglages").text
    assert "Contacts sans suite depuis 6 mois" in page and "Supprimer ces" in page


def test_plafond_reoon_reglable(client):
    page = client.get("/reglages").text
    etat = json.loads(page.split("window.REGLAGES = ")[1].split(";</script>")[0])
    assert etat["plafond_reoon"] == 100
    assert client.post("/api/reglages/plafond-reoon", json={"plafond": 25}).json() == {"plafond_reoon": 25}
    assert client.post("/api/reglages/plafond-reoon", json={"plafond": "abc"}).status_code == 400
    assert client.post("/api/reglages/plafond-reoon", json={"plafond": -1}).status_code == 400


# ---------- Plus aucun chargement depuis internet ----------

def test_aucune_ressource_externe(client):
    for adresse in ("/", "/prospects", "/reglages"):
        texte = client.get(adresse).text
        assert "cdn.jsdelivr" not in texte and "fonts.googleapis" not in texte
        assert "/static/js/alpine.min.js" in texte
    assert client.get("/static/js/alpine.min.js").status_code == 200
    assert client.get("/static/fonts/inter.woff2").status_code == 200
    assert client.get("/static/fonts/instrument-serif-italic.woff2").status_code == 200


@pytest.mark.parametrize("statut", prospects.STATUTS)
def test_tous_les_statuts(client_banc, statut):
    r = client_banc.put("/api/cabinets/900000604/suivi", json={"statut": statut, "date_rdv": "2026-12-20"})
    assert r.json()["statut"] == statut
    assert bool(r.json()["date_rdv"]) == (statut == "RDV pris")          # date gardée seulement pour un RDV
