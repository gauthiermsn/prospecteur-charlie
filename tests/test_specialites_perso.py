"""Spécialités ajoutées par le CGP (12/12/2026). Sans réseau."""

import json
import re

import pytest

from app import metiers_perso as MP
from app import specialites_perso as SP
from app.base import ouvrir_base
from app.cgp import cibles_proposees
from app.registre import metiers as M
from tests.test_ecrans import client  # noqa: F401  (fixture)


def depart(page: str) -> dict:
    """Les données de départ de l'écran 1 (window.DEPART)."""
    return json.loads(re.search(r"window\.DEPART = (.*?);\s*</script>", page, re.S).group(1))


@pytest.fixture
def connexion(tmp_path):
    c = ouvrir_base(tmp_path / "b.sqlite")
    yield c
    c.close()


def test_specialite_ajoutee_propose_ses_cibles(connexion):
    s = SP.ajouter(connexion, "Viticulteurs", ["notaires", "experts-comptables"])
    corr = SP.correspondance(connexion)
    assert corr["Viticulteurs"] == ("notaires", "experts-comptables") and corr["Transmission"]
    cibles = {c.metier: c for c in cibles_proposees(["Viticulteurs"], corr)}
    assert cibles["notaires"].proposee and cibles["notaires"].raisons == ["viticulteurs"]
    assert not cibles["avocats"].proposee
    assert SP.supprimer(connexion, s["id"]) == "Viticulteurs"
    assert "Viticulteurs" not in SP.correspondance(connexion) and SP.supprimer(connexion, s["id"]) is None


def test_specialite_avec_un_metier_ajoute(connexion):
    veto = MP.ajouter(connexion, "Vétérinaires", ["75.00Z"], M.CLIENT_DIRECT)
    SP.ajouter(connexion, "Professions animales", [veto.cle, "experts-comptables"])
    cibles = {c.metier: c for c in cibles_proposees(["Professions animales"], SP.correspondance(connexion))}
    assert cibles[veto.cle].proposee
    MP.supprimer(connexion, veto.cle)               # métier supprimé : retiré de la spécialité
    assert SP.lister(connexion)[0]["cibles"] == ["experts-comptables"]


@pytest.mark.parametrize("nom, cibles, message", [
    ("Transmission", ["notaires"], "existe déjà"),
    ("transmission", ["notaires"], "existe déjà"),
    ("X", ["notaires"], "nom"),
    ("Sportifs", [], "au moins une cible"),
    ("Sportifs", ["plombiers"], "inconnue"),
])
def test_specialites_refusees(connexion, nom, cibles, message):
    with pytest.raises(SP.ErreurSpecialite, match=message):
        SP.ajouter(connexion, nom, cibles)


def test_par_l_ecran(client):
    assert "+ Ajouter une spécialité" in client.get("/").text
    r = client.post("/api/mes-specialites", json={"nom": "Sportifs", "cibles": ["avocats"]})
    assert r.status_code == 200, r.text
    ident = r.json()["specialite"]["id"]
    assert client.post("/api/mes-specialites", json={"nom": "Sportifs", "cibles": ["avocats"]}).status_code == 400
    # Cochée et mémorisée : au prochain affichage, elle est cochée et propose sa cible
    assert client.post("/api/specialites", json={"specialites": ["Sportifs"]}).json() == {"specialites": ["Sportifs"]}
    d = depart(client.get("/").text)
    assert {"nom": "Sportifs", "cochee": True, "perso": True, "id": ident} in d["specialites"]
    avocats = next(c for c in d["cibles"] if c["metier"] == "avocats")
    assert avocats["cochee"] and avocats["raison"] == "sportifs"
    assert d["correspondance"]["Sportifs"] == ["avocats"]
    assert client.request("DELETE", f"/api/mes-specialites/{ident}", json={}).status_code == 200
    d = depart(client.get("/").text)
    assert "Sportifs" not in d["correspondance"] and all(x["nom"] != "Sportifs" for x in d["specialites"])
    assert client.request("DELETE", f"/api/mes-specialites/{ident}", json={}).status_code == 404
