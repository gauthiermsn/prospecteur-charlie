"""Chaque écran répond et affiche son titre."""

import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


@pytest.mark.parametrize(
    "adresse, titre",
    [
        ("/", "Vos prescripteurs,"),
        ("/recherche-en-cours", "On cherche,"),
        ("/prescripteurs", "5 cabinets,"),
        ("/cabinet/1", "Étude notariale Exemple"),
        ("/reglages", "Réglages,"),
    ],
)
def test_ecran_repond_avec_son_titre(adresse, titre):
    reponse = client.get(adresse)
    assert reponse.status_code == 200
    assert titre in reponse.text


@pytest.mark.parametrize("cabinet_id", [2, 3, 4, 5])
def test_toutes_les_fiches_s_affichent(cabinet_id):
    assert client.get(f"/cabinet/{cabinet_id}").status_code == 200


def test_cabinet_inconnu_donne_404():
    assert client.get("/cabinet/999").status_code == 404


def test_feuille_de_style_servie():
    assert client.get("/static/style.css").status_code == 200
