"""Groupes renommés (12/12/2026) et options payantes rangées dans Réglages. Sans réseau."""

import io
import json

from openpyxl import load_workbook

from tests.test_ecrans import client, client_banc  # noqa: F401  (fixtures)


ANCIENS = ("Prescripteur", "Client direct", "Clients directs")


def present(texte, page):
    """Dans le HTML, ou dans les données JSON de la page (accents échappés : \\u00e0)."""
    return texte in page or json.dumps(texte)[1:-1] in page


def test_groupes_renommes_partout(client_banc):
    ecran1 = client_banc.get("/").text
    assert "Partenaires qui vous envoient des clients" in ecran1 and "Clients à démarcher" in ecran1
    assert "Ils conseillent vos futurs clients" in ecran1 and "pour leur propre patrimoine" in ecran1
    tableau = client_banc.get("/prospects").text
    assert present("Partenaires qui vous envoient des clients", tableau) and present("Client à démarcher", tableau)
    fiche = client_banc.get("/cabinet/900000601").text
    assert "Partenaire · " in fiche
    for page in (ecran1, tableau, fiche):
        assert not any(a in page for a in ANCIENS)
    classeur = load_workbook(io.BytesIO(client_banc.get("/export.xlsx").content))
    feuille = classeur["Prospects"]
    entetes = [c.value for c in feuille[1]]
    assert "Groupe" in entetes and "Type" not in entetes
    valeurs = {feuille.cell(row=r, column=entetes.index("Groupe") + 1).value for r in range(2, feuille.max_row + 1)}
    assert valeurs <= {"Partenaire", "Client à démarcher"} and "Partenaire" in valeurs


def test_cles_payantes_rangees_et_fermees(client):
    page = client.get("/reglages").text
    debut = page.index('<details class="panneau options-avancees">')
    bloc = page[debut:page.index("</details>", debut)]
    assert "Options avancées (payantes)" in bloc
    assert 'cle-reoon' in bloc and 'cle-serper' in bloc                    # les deux clés sont dans le bloc
    assert "cle-reoon" not in page[:debut] and "cle-serper" not in page[:debut]
    assert "Vérifie qu'une adresse e-mail existe vraiment" in bloc.replace("&#39;", "'")
    assert "Cherche le site de chaque cabinet sur Google" in bloc
    assert "<details class=\"panneau options-avancees\" open" not in page   # fermé par défaut
