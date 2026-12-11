"""Lot B, partie 5 : corrections après le test de Toulouse. Sans réseau."""

import httpx

from tests.test_ecrans import FauxAPI, attendre_fin, client  # noqa: F401  (fixture)
from tests.test_registre import charger

from app.base import ouvrir_base
from app.journal import OSM_INDISPONIBLE, pour_le_cgp
from app.main import app


def test_messages_techniques_caches():
    bruts = ["Le registre refuse le code 69.10Y : code inconnu. Code ignoré.",
             "Traceback (most recent call last): ...",
             "OpenStreetMap a refusé la demande (erreur 502).",
             "OpenStreetMap est indisponible (3 essais).",
             "Zone très dense pour le code 68.31Z : la liste est incomplète. Essayez un rayon plus petit."]
    assert pour_le_cgp(bruts) == [OSM_INDISPONIBLE, bruts[-1]]


class OverpassSurcharge(FauxAPI):
    """OpenStreetMap répond 502 au premier passage, puis répond normalement."""

    def __init__(self):
        super().__init__()
        self.appels_overpass = 0

    def __call__(self, requete):
        if requete.url.path.endswith("/interpreter"):   # overpass-api.de et instances de secours
            self.appels_overpass += 1
            if self.appels_overpass <= 6:          # tous les essais du premier passage
                return httpx.Response(502, text="surchargé")
            return httpx.Response(200, json=charger("overpass_zone.json"))
        return super().__call__(requete)


def test_osm_surcharge_puis_second_essai(client):
    faux = OverpassSurcharge()
    app.state.dependances.transport_api = httpx.MockTransport(faux)
    numero = client.post("/api/recherches", json={"ville": "Exempleville", "rayon": 10,
                                                  "metiers": ["notaires", "avocats", "courtiers"]}).json()["numero"]
    etat = attendre_fin(client, numero, delai=60)
    assert etat["etat"] == "terminée", etat
    assert faux.appels_overpass > 6                               # un second essai a eu lieu
    assert OSM_INDISPONIBLE not in etat["avertissements"]         # revenu : rien à signaler
    assert not any("refuse le code" in a for a in etat["avertissements"])
    connexion = ouvrir_base(app.state.chemin_base)
    raisons = [r[0] for r in connexion.execute("SELECT raison FROM sites WHERE statut = 'trouvé'")]
    connexion.close()
    assert any("second essai" in r for r in raisons)
    journal = (app.state.chemin_base.parent / "journal.txt").read_text(encoding="utf-8")
    assert "502" in journal or "OpenStreetMap" in journal          # le détail est dans le journal


def test_osm_toujours_indisponible(client):
    class Toujours(FauxAPI):
        def __call__(self, requete):
            if requete.url.path.endswith("/interpreter"):   # overpass-api.de et instances de secours
                return httpx.Response(502, text="surchargé")
            return super().__call__(requete)

    app.state.dependances.transport_api = httpx.MockTransport(Toujours())
    numero = client.post("/api/recherches", json={"ville": "Exempleville", "rayon": 10,
                                                  "metiers": ["notaires"]}).json()["numero"]
    etat = attendre_fin(client, numero, delai=60)
    assert etat["etat"] == "terminée" and etat["avertissements"] == [OSM_INDISPONIBLE]


def test_compte_en_direct_pendant_lister(client):
    numero = client.post("/api/recherches", json={"ville": "Exempleville", "rayon": 10,
                                                  "metiers": ["notaires", "avocats"]}).json()["numero"]
    attendre_fin(client, numero)
    travail = app.state.moteur.travaux[numero]
    assert travail.listes > 0 and travail.codes[0] == travail.codes[1] > 0
