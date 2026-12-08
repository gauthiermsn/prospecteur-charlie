"""Chaque écran répond et affiche son titre."""

import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


@pytest.mark.parametrize(
    "adresse, titre",
    [
        ("/", "Vos prospects,"),
        ("/recherche-en-cours", "On cherche,"),
        ("/prospects", "6 prospects,"),
        ("/cabinet/1", "Étude notariale Exemple"),
        ("/reglages", "Réglages,"),
    ],
)
def test_ecran_repond_avec_son_titre(adresse, titre):
    reponse = client.get(adresse)
    assert reponse.status_code == 200
    assert titre in reponse.text


@pytest.mark.parametrize("cabinet_id", [2, 3, 4, 5, 6])
def test_toutes_les_fiches_s_affichent(cabinet_id):
    assert client.get(f"/cabinet/{cabinet_id}").status_code == 200


def test_cabinet_inconnu_donne_404():
    assert client.get("/cabinet/999").status_code == 404


def test_feuille_de_style_servie():
    assert client.get("/static/style.css").status_code == 200


def test_menu_mes_prospects_et_plus_de_priorite():
    for adresse in ("/", "/prospects", "/cabinet/1", "/reglages"):
        texte = client.get(adresse).text
        assert "Mes prospects" in texte
        assert "Mes prescripteurs" not in texte and "Priorité" not in texte and "/ 100" not in texte


def test_fiche_de_contexte_et_non_publiee():
    texte = client.get("/cabinet/6").text
    assert "Contexte" in texte and "Client direct" in texte
    assert texte.count("non publiée") >= 3
    prospects = client.get("/prospects").text
    assert '"type": "Client direct"' in prospects and '"type": "Prescripteur"' in prospects
    assert "Contexte</span>" in prospects
