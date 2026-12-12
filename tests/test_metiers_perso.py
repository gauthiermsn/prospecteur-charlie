"""Métiers ajoutés par le CGP (12/12/2026). Sans réseau : registre fictif (SIREN 9000009xx)."""

import json

import httpx
import pytest

from app import metiers_perso as MP
from app.base import ouvrir_base
from app.cgp import cibles_proposees
from app.main import app
from app.prospects import metier_affiche
from app.registre import metiers as M
from tests.test_ecrans import FauxAPI, attendre_fin, client  # noqa: F401  (fixture)
from tests.test_registre import charger


@pytest.fixture
def connexion(tmp_path):
    c = ouvrir_base(tmp_path / "b.sqlite")
    yield c
    c.close()


# ---------- Liste officielle et recherche d'activités ----------

def test_liste_officielle_sans_particuliers():
    toutes = json.loads(MP.FICHIER_NAF.read_text(encoding="utf-8"))["activites"]
    assert len(toutes) == 732 and toutes["75.00Z"] == "Activités vétérinaires"
    assert not any(code.startswith(("97", "98", "99")) for code in MP.activites())
    assert "97.00Z" in toutes and "97.00Z" not in MP.activites()      # ménages employeurs
    for codes in MP.MOTS_COURANTS.values():                          # mots courants : codes réels
        assert all(c in MP.activites() for c in codes), codes


@pytest.mark.parametrize("mot, code", [
    ("vétérinaires", "75.00Z"), ("Kinés", "86.90E"), ("architectes", "71.11Z"), ("ostéo", "86.90F"),
    ("géomètre", "71.12A"), ("infirmières", "86.90D"), ("agences de voyage", "79.11Z"),
])
def test_mot_tape_donne_l_activite_officielle(connexion, mot, code):
    trouves = MP.chercher_activites(connexion, mot)
    assert code in [a["code"] for a in trouves][:3], trouves
    assert all(a["libelle"] for a in trouves)


def test_activite_deja_couverte_et_mots_trop_courts(connexion):
    avocats = {a["code"]: a for a in MP.chercher_activites(connexion, "juridiques")}
    assert avocats["69.10Z"]["deja"] == "Notaires, Avocats"
    assert MP.chercher_activites(connexion, "ki") == []
    assert not any(a["code"].startswith("97") for a in MP.chercher_activites(connexion, "personnel domestique"))


# ---------- Ajouter, supprimer ----------

def test_ajouter_puis_supprimer_un_metier(connexion):
    m = MP.ajouter(connexion, "Vétérinaires", ["75.00Z"], M.CLIENT_DIRECT)
    assert m.cle == "perso-veterinaires" and m.categorie == "vétérinaires"
    assert M.METIERS[m.cle] == (m.cle, "vétérinaires") and M.FAMILLES[m.cle].codes == ("75.00Z",)
    assert M.type_cible("vétérinaires") == M.CLIENT_DIRECT
    assert M.LIBELLES_NAF["75.00Z"] == "activités vétérinaires"
    cible = {c.metier: c for c in cibles_proposees([])}[m.cle]
    assert cible.perso and not cible.proposee and cible.groupe == "Clients à démarcher"
    # Gardé dans la base : un nouveau démarrage le retrouve
    M.oublier_perso()
    assert m.cle not in M.METIERS
    assert [x.cle for x in MP.charger(connexion)] == [m.cle]
    # Supprimé : plus proposé, mais les cabinets déjà trouvés gardent métier et groupe
    assert MP.supprimer(connexion, m.cle)
    assert m.cle not in {c.metier for c in cibles_proposees([])}
    assert metier_affiche("vétérinaires") == "Vétérinaires" and M.type_cible("vétérinaires") == M.CLIENT_DIRECT
    assert not MP.supprimer(connexion, m.cle)
    veto = {a["code"]: a for a in MP.chercher_activites(connexion, "vétérinaire")}["75.00Z"]
    assert veto["deja"] is None and veto["ancien"] == "Vétérinaires"      # cochable : on peut le rajouter
    # Ajouté à nouveau sous le même nom : même catégorie, actif
    m2 = MP.ajouter(connexion, "vétérinaires", ["75.00Z"], M.PRESCRIPTEUR)
    assert m2.categorie == "vétérinaires" and m2.actif and M.type_cible("vétérinaires") == M.PRESCRIPTEUR


@pytest.mark.parametrize("nom, codes, groupe, message", [
    ("Particuliers", ["97.00Z"], M.CLIENT_DIRECT, "particuliers"),
    ("Juristes", ["69.10Z"], M.PRESCRIPTEUR, "déjà cherchée avec « Notaires, Avocats »"),
    ("Notaires", ["75.00Z"], M.PRESCRIPTEUR, "existe déjà"),
    ("Vétos", ["75.00Z"], "", "vous envoie des clients"),
    ("Vétos", [], M.CLIENT_DIRECT, "au moins une activité"),
    ("V", ["75.00Z"], M.CLIENT_DIRECT, "nom"),
    ("Vétos", ["12.34Q"], M.CLIENT_DIRECT, "inconnue"),
])
def test_ajouts_refuses(connexion, nom, codes, groupe, message):
    with pytest.raises(MP.ErreurMetier, match=message):
        MP.ajouter(connexion, nom, codes, groupe)


def test_une_activite_dans_un_seul_metier(connexion):
    MP.ajouter(connexion, "Kinés", ["86.90E"], M.CLIENT_DIRECT)
    with pytest.raises(MP.ErreurMetier, match="déjà dans votre métier « Kinés »"):
        MP.ajouter(connexion, "Orthophonistes", ["86.90E"], M.CLIENT_DIRECT)
    with pytest.raises(MP.ErreurMetier, match="Vous avez déjà"):
        MP.ajouter(connexion, "kinés", ["86.90F"], M.CLIENT_DIRECT)
    assert {a["code"]: a["deja"] for a in MP.chercher_activites(connexion, "kiné")}["86.90E"] == "Kinés"


# ---------- Écran 1 et adresses /api ----------

def test_ajout_par_l_ecran(client):
    r = client.get("/api/activites", params={"q": "vétérinaires"})
    assert r.status_code == 200 and r.json()["activites"][0]["code"] == "75.00Z"
    assert "+ Ajouter un métier" in client.get("/").text
    r = client.post("/api/metiers", json={"nom": "Vétérinaires", "codes": ["75.00Z"], "groupe": "client direct"})
    assert r.status_code == 200, r.text
    assert r.json()["cible"] == {"metier": "perso-veterinaires", "nom": "Vétérinaires", "groupe": "Clients à démarcher",
                                 "cochee": True, "raison": "ajouté par vous", "perso": True}
    page = client.get("/").text
    assert '"perso-veterinaires"' in page and "V\\u00e9t\\u00e9rinaires" in page
    refus = client.post("/api/metiers", json={"nom": "Ménages", "codes": ["97.00Z"], "groupe": "client direct"})
    assert refus.status_code == 400 and "particuliers" in refus.json()["erreur"]
    assert client.request("DELETE", "/api/metiers/perso-veterinaires", json={}).status_code == 200
    assert '"perso-veterinaires"' not in client.get("/").text
    assert client.request("DELETE", "/api/metiers/perso-veterinaires", json={}).status_code == 404


def _veterinaires():
    """Deux cabinets vétérinaires fictifs, construits sur la réponse santé fictive."""
    texte = json.dumps(charger("sante_86.21Z.json"), ensure_ascii=False)
    texte = (texte.replace("86.21Z", "75.00Z").replace("9000005", "9000009")
             .replace("DOCTEUR JEANNE EXEMPLE", "CLINIQUE VETERINAIRE ZORVALE")
             .replace("SELARL MEDICALE EXEMPLE", "SELARL VETO QUINTAVO"))
    return json.loads(texte)


def test_recherche_complete_avec_un_metier_ajoute(client):
    class AvecVeterinaires(FauxAPI):
        def __call__(self, requete):
            if requete.url.params.get("activite_principale") == "75.00Z" and requete.url.path == "/near_point" \
                    and requete.url.params.get("per_page") == "25":
                return httpx.Response(200, json=_veterinaires())
            return super().__call__(requete)

    app.state.dependances.transport_api = httpx.MockTransport(AvecVeterinaires())
    client.post("/api/metiers", json={"nom": "Vétérinaires", "codes": ["75.00Z"], "groupe": "client direct"})
    assert client.get("/api/estimation", params={"ville": "Exempleville", "rayon": 10,
                                                "metiers": "perso-veterinaires"}).status_code == 200
    numero = client.post("/api/recherches", json={"ville": "Exempleville", "rayon": 10,
                                                  "metiers": ["perso-veterinaires", "notaires"]}).json()["numero"]
    etat = attendre_fin(client, numero)
    assert etat["etat"] == "terminée", etat
    connexion = ouvrir_base(app.state.chemin_base)
    cats = dict(connexion.execute("SELECT siren, categorie FROM cabinets WHERE siren LIKE '9000009%'").fetchall())
    choisis = {r[0] for r in connexion.execute("SELECT siren FROM selections")}
    connexion.close()
    assert cats == {"900000901": "vétérinaires", "900000902": "vétérinaires"}
    assert {"900000901", "900000902"} <= choisis            # client à démarcher : l'EI sans salarié est gardé
    page = client.get("/prospects").text
    assert "CLINIQUE VETERINAIRE ZORVALE" in page and "V\\u00e9t\\u00e9rinaires" in page
    fiche = client.get("/cabinet/900000901").text
    assert "Vétérinaires" in fiche and "Client à démarcher" in fiche and "activités vétérinaires" in fiche
