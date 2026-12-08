"""Registre : géocodage, recherche, classement et stockage, sans appel réseau.

Les réponses des API sont fictives (tests/donnees_api/, SIREN 9000000xx).
"""

import asyncio
import copy
import json
import math
from pathlib import Path

import httpx
import pytest

from app.base import ouvrir_base
from app.registre import metiers as M
from app.registre.client import ErreurRegistre, Rythme, nouveau_client, obtenir
from app.registre.entreprises import distance_km, lister_zone, sous_cercles
from app.registre.geocodage import VilleIntrouvable, geocoder
from app.registre.recherche import lancer_recherche

DOSSIER = Path(__file__).parent / "donnees_api"


def charger(nom):
    return json.loads((DOSSIER / nom).read_text(encoding="utf-8"))


class FauxTemps:
    """Horloge et sommeil factices : aucune vraie attente pendant les tests."""

    def __init__(self):
        self.maintenant = 0.0
        self.sommeils = []

    def horloge(self):
        return self.maintenant

    async def sommeil(self, secondes):
        self.sommeils.append(secondes)
        self.maintenant += secondes


def rythme_factice(temps=None):
    temps = temps or FauxTemps()
    return Rythme(6, horloge=temps.horloge, sommeil=temps.sommeil)


class FauxRegistre:
    """Répond comme les deux API, à partir des fichiers JSON fictifs."""

    def __init__(self):
        self.appels = []

    def __call__(self, requete: httpx.Request) -> httpx.Response:
        params = dict(requete.url.params)
        self.appels.append((requete.url.path, params))
        assert "ProspecteurCharlie" in requete.headers["User-Agent"]
        if requete.url.host == "data.geopf.fr":
            assert params["type"] == "municipality"
            if "exempleville" in params["q"].lower():
                return httpx.Response(200, json=charger("geocodage_exempleville.json"))
            return httpx.Response(200, json=charger("geocodage_vide.json"))
        code, page = params["activite_principale"], params["page"]
        assert params["per_page"] == "25" and "," not in code  # un code par requête
        if code.endswith(("Y", "H")):  # codes NAF 2025 : encore refusés par l'API
            return httpx.Response(400, json=charger("code_refuse.json"))
        if code == "86.21Z":
            return httpx.Response(200, json=charger("sante_86.21Z.json"))
        if code == "69.10Z":
            return httpx.Response(200, json=charger(f"juridique_69.10Z_page{page}.json"))
        if code == "66.19B":
            return httpx.Response(200, json=charger("credit_66.19B.json"))
        return httpx.Response(200, json=charger("vide.json"))


@pytest.fixture
def base(tmp_path):
    connexion = ouvrir_base(tmp_path / "test.sqlite")
    yield connexion
    connexion.close()


def rechercher(base, faux=None, metiers=("notaires", "avocats", "courtiers"), rayon=10):
    faux = faux or FauxRegistre()
    bilan = asyncio.run(lancer_recherche(
        base, "Exempleville", rayon, list(metiers),
        transport=httpx.MockTransport(faux), rythme=rythme_factice(),
    ))
    return bilan, faux


# ---------- Géocodage ----------

def test_geocodage_longitude_latitude_et_memoire(base):
    faux = FauxRegistre()

    async def deux_fois():
        async with nouveau_client(httpx.MockTransport(faux)) as client:
            rythme = rythme_factice()
            premier = await geocoder(base, client, rythme, "Exempleville")
            second = await geocoder(base, client, rythme, "  EXEMPLEVILLE ")
            return premier, second

    premier, second = asyncio.run(deux_fois())
    assert (premier.latitude, premier.longitude) == (50.0, 3.0)  # GeoJSON : [longitude, latitude]
    assert premier.code_insee == "99001" and second == premier
    assert len(faux.appels) == 1  # la 2e fois vient de la base


def test_geocodage_avec_code_postal(base):
    faux = FauxRegistre()

    async def chercher():
        async with nouveau_client(httpx.MockTransport(faux)) as client:
            return await geocoder(base, client, rythme_factice(), "Exempleville (99000)")

    asyncio.run(chercher())
    assert faux.appels[0][1]["q"] == "Exempleville"
    assert faux.appels[0][1]["postcode"] == "99000"


def test_ville_introuvable(base):
    with pytest.raises(VilleIntrouvable, match="introuvable"):
        asyncio.run(lancer_recherche(base, "Nullepart", 10, ["notaires"],
                                     transport=httpx.MockTransport(FauxRegistre()),
                                     rythme=rythme_factice()))


# ---------- Recherche complète ----------

def test_recherche_complete(base):
    bilan, faux = rechercher(base)
    c = bilan.categories

    assert c["notaire"].nombre == 2      # nature juridique 6565 + nom « office notarial »
    assert c["avocat"].nombre == 1       # annuaire des avocats
    assert c["autre juridique"].nombre == 1  # IDCC 3250 (commissaires de justice)
    assert c["inconnu"].nombre == 1
    assert c["courtier"].nombre == 2 and c["courtier"].courtiers_probables == 1
    assert (bilan.cesses, bilan.hors_rayon, bilan.sans_etablissement_actif) == (1, 1, 0)
    assert bilan.nb_trouves == 7 and bilan.nb_nouveaux == 7

    # Codes NAF 2025 refusés par l'API : ignorés, avec un avertissement
    assert any("69.10Y" in a for a in bilan.avertissements)
    assert any("66.19H" in a for a in bilan.avertissements)

    # Pagination : les 2 pages du 69.10Z ont été lues
    pages = [p["page"] for chemin, p in faux.appels if p.get("activite_principale") == "69.10Z"]
    assert pages == ["1", "2"]

    raisons = dict(base.execute("SELECT siren, raison_categorie FROM cabinets").fetchall())
    assert "6565" in raisons["900000001"]
    assert "Conseil national des barreaux" in raisons["900000002"]
    assert "IDCC 3250" in raisons["900000003"]
    assert raisons["900000007"] == "nom du cabinet"


def test_etablissement_actif_le_plus_proche(base):
    rechercher(base)
    siret, distance = base.execute(
        "SELECT siret, distance_km FROM etablissements WHERE siren = '900000002'").fetchone()
    assert siret == "90000000200037"  # le fermé (0,5 km) est écarté, le plus proche des actifs gardé
    assert distance == pytest.approx(3.0, abs=0.1)


def test_refus_de_prospection_compte_sans_filtrer(base):
    bilan, _ = rechercher(base)
    assert bilan.categories["avocat"].refus == 1
    assert bilan.categories["autre juridique"].refus_inconnu == 1
    valeurs = dict(base.execute("SELECT siren, opposition_prospection FROM cabinets").fetchall())
    assert valeurs["900000002"] == 1 and valeurs["900000001"] == 0 and valeurs["900000003"] is None


def test_dirigeants_sans_donnees_personnelles_inutiles(base):
    rechercher(base)
    colonnes = {r[1] for r in base.execute("PRAGMA table_info(dirigeants)")}
    assert not colonnes & {"date_de_naissance", "annee_de_naissance", "nationalite"}
    lignes = base.execute(
        "SELECT type, nom, prenoms, qualite, denomination, protege FROM dirigeants "
        "WHERE siren = '900000001' ORDER BY id").fetchall()
    assert tuple(lignes[0]) == ("personne", "EXEMPLE", "Claire", "Notaire associé", None, 0)
    assert tuple(lignes[1]) == ("personne", None, None, "Notaire associé", None, 1)  # [PROTÉGÉ]
    assert lignes[2]["type"] == "société" and lignes[2]["denomination"] == "HOLDING EXEMPLE"


def test_source_et_date_sur_chaque_ligne(base):
    rechercher(base)
    for table in ("villes", "recherches", "cabinets", "etablissements", "dirigeants"):
        vides = base.execute(
            f"SELECT COUNT(*) FROM {table} WHERE source IS NULL OR source = ''").fetchone()[0]
        assert vides == 0, table
    for table in ("villes", "cabinets", "etablissements", "dirigeants"):
        assert base.execute(f"SELECT COUNT(*) FROM {table} WHERE lu_le IS NULL").fetchone()[0] == 0
    url = base.execute("SELECT source_url FROM cabinets WHERE siren = '900000001'").fetchone()[0]
    assert url.endswith("/entreprise/900000001")


def test_relance_n_ajoute_que_les_nouveaux(base):
    premier, _ = rechercher(base)
    base.execute("UPDATE cabinets SET nom = 'NOM MODIFIÉ PAR LE CGP' WHERE siren = '900000001'")
    base.commit()

    second, _ = rechercher(base)
    assert second.nb_trouves == premier.nb_trouves and second.nb_nouveaux == 0
    assert base.execute("SELECT nom FROM cabinets WHERE siren = '900000001'").fetchone()[0] == \
        "NOM MODIFIÉ PAR LE CGP"  # rien n'est écrasé
    assert base.execute("SELECT COUNT(*) FROM dirigeants WHERE siren = '900000001'").fetchone()[0] == 3
    assert base.execute("SELECT COUNT(*) FROM recherche_cabinets").fetchone()[0] == 14  # vus 2 fois

    # Un nouveau cabinet apparaît dans le registre : seul lui est ajouté
    class AvecUnDePlus(FauxRegistre):
        def __call__(self, requete):
            reponse = super().__call__(requete)
            if requete.url.params.get("activite_principale") == "66.19B":
                donnees = charger("credit_66.19B.json")
                nouveau = copy.deepcopy(donnees["results"][1])
                nouveau["siren"], nouveau["nom_complet"] = "900000013", "EXEMPLE CREDIT NOUVEAU"
                nouveau["matching_etablissements"][0]["siret"] = "90000001300011"
                donnees["results"].append(nouveau)
                return httpx.Response(200, json=donnees)
            return reponse

    troisieme, _ = rechercher(base, faux=AvecUnDePlus())
    assert troisieme.nb_nouveaux == 1


def test_parametres_refuses():
    connexion = ouvrir_base(":memory:")
    with pytest.raises(ValueError):
        asyncio.run(lancer_recherche(connexion, "Exempleville", 80, ["notaires"]))
    with pytest.raises(ValueError):
        asyncio.run(lancer_recherche(connexion, "Exempleville", 10, ["boulangers"]))


# ---------- Débit et reprise après 429 ----------

def test_debit_six_requetes_par_seconde():
    temps = FauxTemps()
    rythme = rythme_factice(temps)

    async def sept():
        for _ in range(7):
            await rythme.attendre()

    asyncio.run(sept())
    assert temps.maintenant == pytest.approx(1.0)  # 7 requêtes = 6 intervalles de 1/6 s
    assert rythme.requetes == 7


def _client_429(nombre_429, retry_after="120"):
    compteur = {"appels": 0}

    def repondre(requete):
        compteur["appels"] += 1
        if compteur["appels"] <= nombre_429:
            return httpx.Response(429, headers={"Retry-After": retry_after})
        return httpx.Response(200, json=charger("vide.json"))

    return httpx.MockTransport(repondre), compteur


def test_reprise_apres_429():
    transport, compteur = _client_429(2)
    temps = FauxTemps()

    async def appeler():
        async with nouveau_client(transport) as client:
            return await obtenir(client, rythme_factice(temps), "https://exemple.test/", {}, "Le registre")

    assert asyncio.run(appeler()).status_code == 200
    assert compteur["appels"] == 3
    assert [s for s in temps.sommeils if s >= 1] == [60.0, 60.0]  # Retry-After 120 → 60 s maximum


def test_abandon_apres_3_reprises():
    transport, compteur = _client_429(99, retry_after="2")

    async def appeler():
        async with nouveau_client(transport) as client:
            return await obtenir(client, rythme_factice(), "https://exemple.test/", {}, "Le registre")

    with pytest.raises(ErreurRegistre, match="trop de demandes"):
        asyncio.run(appeler())
    assert compteur["appels"] == 4  # 1 essai + 3 reprises


# ---------- Limite des 10 000 résultats ----------

def _resultat_unique(siren, lat):
    donnees = charger("juridique_69.10Z_page2.json")
    entreprise = copy.deepcopy(donnees["results"][0])
    entreprise["siren"] = siren
    entreprise["matching_etablissements"][0].update(siret=siren + "00011", latitude=str(lat))
    return {"results": [entreprise], "total_results": 1, "page": 1, "per_page": 25, "total_pages": 1}


def test_zone_trop_dense_decoupee_en_7_cercles():
    rayons = []

    def repondre(requete):
        params = requete.url.params
        rayons.append(int(params["radius"]))
        if params["radius"] == "20":
            return httpx.Response(200, json=charger("trop_de_resultats.json"))
        siren = f"9000002{len(rayons):02d}"
        return httpx.Response(200, json=_resultat_unique(siren, params["lat"]))

    async def chercher():
        async with nouveau_client(httpx.MockTransport(repondre)) as client:
            return await lister_zone(client, rythme_factice(), 50.0, 3.0, 20, "69.10Z")

    zone = asyncio.run(chercher())
    assert zone.decoupages == 1 and not zone.incomplete
    assert rayons == [20] + [11] * 7
    assert len(zone.entreprises) == 7


def test_zone_toujours_trop_dense_signalee_incomplete():
    pages = []

    def repondre(requete):
        page = int(requete.url.params["page"])
        pages.append(page)
        donnees = _resultat_unique(f"9{page:08d}", 50.0)
        donnees.update(total_results=12000, total_pages=480)
        return httpx.Response(200, json=donnees)

    async def chercher():
        async with nouveau_client(httpx.MockTransport(repondre)) as client:
            return await lister_zone(client, rythme_factice(), 50.0, 3.0, 5, "69.10Z", profondeur_max=0)

    zone = asyncio.run(chercher())
    assert zone.incomplete
    assert max(pages) == 400  # page × 25 ≤ 10 000 : on ne demande jamais au-delà
    assert len(zone.entreprises) == 400


def test_sous_cercles_recouvrent_la_zone():
    lat0, lon0, rayon = 50.0, 3.0, 20
    cercles = sous_cercles(lat0, lon0, rayon)
    for i in range(41):
        for j in range(41):
            dlat = (i - 20) / 20 * rayon / 111.32
            dlon = (j - 20) / 20 * rayon / (111.32 * math.cos(math.radians(lat0)))
            lat, lon = lat0 + dlat, lon0 + dlon
            if distance_km(lat0, lon0, lat, lon) <= rayon:
                assert any(distance_km(c_lat, c_lon, lat, lon) <= r for c_lat, c_lon, r in cercles)


# ---------- Classement et petites règles ----------

def _entreprise(nom="CABINET EXEMPLE", nature="5499", est_avocat=False, idcc=None, enseignes=None):
    return {"nom_complet": nom, "nature_juridique": nature,
            "complements": {"est_avocat": est_avocat, "liste_idcc": idcc},
            "matching_etablissements": [{"liste_enseignes": enseignes, "liste_idcc": None}]}


@pytest.mark.parametrize("entreprise, attendu", [
    (_entreprise(est_avocat=True, nature="6565"), M.AVOCAT),          # l'annuaire passe en premier
    (_entreprise(nature="6565", nom="EXEMPLE AVOCATS"), M.NOTAIRE),   # puis la nature juridique
    (_entreprise(nature="6564"), M.AUTRE),
    (_entreprise(idcc=["2205"]), M.NOTAIRE),                          # puis la convention collective
    (_entreprise(idcc=["3253"]), M.AVOCAT),
    (_entreprise(idcc=["3244"]), M.AUTRE),
    (_entreprise(idcc=["2205", "3253"], nom="SELARL EXEMPLE"), M.INCONNU),  # contradiction
    (_entreprise(nom="Étude Notariale Exemple"), M.NOTAIRE),          # enfin le nom
    (_entreprise(nom="EXEMPLE", enseignes=["CABINET D'AVOCATS EXEMPLE"]), M.AVOCAT),
    (_entreprise(nom="EXEMPLE COMMISSAIRES DE JUSTICE"), M.AUTRE),
    (_entreprise(nom="EXEMPLE AVOCATS ET NOTAIRES"), M.INCONNU),
    (_entreprise(nom="EXEMPLE CONSEIL"), M.INCONNU),
])
def test_classement_juridique(entreprise, attendu):
    assert M.classer_juridique(entreprise)[0] == attendu


@pytest.mark.parametrize("nom, attendu", [
    ("EXEMPLE COURTAGE", True), ("CRÉDIT EXEMPLE", True), ("EXEMPLE PRÊTS", True),
    ("EXEMPLE FINANCEMENT", True), ("EXEMPLE PAIEMENTS", False), ("INTERPRETE EXEMPLE", False),
])
def test_courtier_probable(nom, attendu):
    assert M.courtier_probable(_entreprise(nom=nom)) is attendu


def test_tailles():
    assert [M.taille(c) for c in ("NN", "00", "02", "12", "21", "53", None, "")] == \
        ["0 salarié", "0 salarié", "1 à 9", "10 à 49", "50 et plus", "50 et plus", "inconnue", "inconnue"]


def test_distance():
    assert distance_km(50.0, 3.0, 51.0, 3.0) == pytest.approx(111.19, abs=0.05)


# ---------- Clients directs et données en plus ----------

def test_metiers_clients_directs():
    assert M.FAMILLES["medecins"].codes[:4] == ("86.21Z", "86.22A", "86.22B", "86.22C")
    assert M.FAMILLES["dentaire"].codes[0] == "86.23Z"
    assert M.FAMILLES["pharmacie"].codes[0] == "47.73Z"
    assert M.FAMILLES["ingenierie"].codes[0] == "71.12B"
    assert M.type_cible("médecin") == M.type_cible("ingénierie") == M.CLIENT_DIRECT
    assert M.type_cible("notaire") == M.type_cible("courtier") == M.PRESCRIPTEUR
    for metier, (famille, categorie) in M.METIERS.items():
        assert famille in M.FAMILLES and all(c in M.LIBELLES_NAF for c in M.FAMILLES[famille].codes)


def test_medecins_donnees_en_plus_et_finances(base):
    bilan, faux = rechercher(base, metiers=("medecins",))
    codes = [p["activite_principale"] for chemin, p in faux.appels if "activite_principale" in p]
    assert set(codes) == set(M.FAMILLES["medecins"].codes)
    assert sum("86.2" in a and "Code ignoré" in a for a in bilan.avertissements) == 2  # 86.21Y, 86.22Y
    assert bilan.categories["médecin"].nombre == 2

    c = base.execute("SELECT * FROM cabinets WHERE siren = '900000502'").fetchone()
    assert (c["categorie"], c["nombre_etablissements"], c["nombre_etablissements_ouverts"],
            c["annee_categorie_entreprise"], c["date_creation"]) == ("médecin", 3, 2, "2024", "1998-01-15")
    finances = base.execute("SELECT annee, chiffre_affaires, resultat_net, source, lu_le FROM finances "
                            "WHERE siren = '900000502' ORDER BY annee").fetchall()
    assert [tuple(f)[:3] for f in finances] == [("2023", 1250000, -12500), ("2024", 1480000, 95000)]
    assert all(f["source"] and f["lu_le"] for f in finances)
    assert base.execute("SELECT COUNT(*) FROM finances WHERE siren = '900000501'").fetchone()[0] == 0


def test_mois_et_annee_de_naissance_jamais_stockes(base):
    rechercher(base, metiers=("medecins", "notaires"))
    tout = []
    for (table,) in base.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall():
        tout += [str(v) for ligne in base.execute(f"SELECT * FROM {table}") for v in tuple(ligne)]
    assert not any(v in ("1975", "1975-04", "1970", "1970-01", "Française") for v in tout)
