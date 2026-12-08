"""Recherche des cabinets autour d'un point : API Recherche d'entreprises (near_point).

Limites de l'API (documentation officielle) : 7 requêtes/s, 25 résultats par
page, et pas plus de 10 000 résultats lisibles (page × per_page ≤ 10 000).
Au-delà, la zone est découpée en 7 cercles plus petits qui la recouvrent.
"""

import math
from dataclasses import dataclass, field

import httpx

from app.registre.client import ErreurRegistre, Rythme, obtenir

URL_NEAR_POINT = "https://recherche-entreprises.api.gouv.fr/near_point"
PAR_PAGE = 25
MAX_RESULTATS = 10_000
PROFONDEUR_MAX = 3  # découpages successifs au plus (50 km → 28 → 16 → 9 km)


class CodeRefuse(ErreurRegistre):
    """L'API ne connaît pas (encore) ce code NAF."""


@dataclass
class ResultatZone:
    entreprises: dict[str, dict] = field(default_factory=dict)  # SIREN → réponse brute
    incomplete: bool = False
    decoupages: int = 0


def distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Distance à vol d'oiseau (formule de haversine)."""
    rayon_terre = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * rayon_terre * math.asin(math.sqrt(a))


def sous_cercles(lat: float, lon: float, rayon: float) -> list[tuple[float, float, int]]:
    """7 cercles de rayon ≈ 0,55 × rayon qui recouvrent le cercle de départ.

    Un au centre et six autour, à √3/2 × rayon (recouvrement connu pour 7 cercles
    de rayon 0,5 ; 0,55 laisse une marge).
    """
    petit = max(1, math.ceil(rayon * 0.55))
    ecart = rayon * math.sqrt(3) / 2
    cercles = [(lat, lon, petit)]
    for i in range(6):
        angle = math.radians(60 * i)
        dlat = ecart * math.cos(angle) / 111.32
        dlon = ecart * math.sin(angle) / (111.32 * math.cos(math.radians(lat)))
        cercles.append((lat + dlat, lon + dlon, petit))
    return cercles


async def _page(client, rythme, lat, lon, rayon, code, page) -> dict:
    params = {
        "lat": f"{lat:.6f}", "long": f"{lon:.6f}", "radius": rayon,
        "activite_principale": code, "per_page": PAR_PAGE, "page": page,
        "limite_matching_etablissements": 25,
    }
    reponse = await obtenir(client, rythme, URL_NEAR_POINT, params, "Le registre des entreprises")
    if reponse.status_code == 400:
        try:
            message = str(reponse.json().get("erreur", ""))
        except ValueError:
            message = ""
        message = message.split(". ")[0].split(" Les valeurs valides")[0].strip(" .")
        raise CodeRefuse(f"Le registre refuse le code {code} : {message}".strip(" :"))
    if reponse.status_code != 200:
        raise ErreurRegistre(f"Le registre des entreprises a répondu par une erreur {reponse.status_code}.")
    return reponse.json()


async def lister_zone(client: httpx.AsyncClient, rythme: Rythme, lat: float, lon: float,
                      rayon: int, code: str, profondeur_max: int = PROFONDEUR_MAX) -> ResultatZone:
    """Toutes les unités légales d'un code NAF dans le cercle. Lève CodeRefuse si code inconnu."""
    resultat = ResultatZone()

    async def parcourir(lat, lon, rayon, profondeur):
        premiere = await _page(client, rythme, lat, lon, rayon, code, 1)
        total = premiere.get("total_results") or 0
        if total > MAX_RESULTATS and profondeur < profondeur_max:
            resultat.decoupages += 1
            for sous_lat, sous_lon, sous_rayon in sous_cercles(lat, lon, rayon):
                await parcourir(sous_lat, sous_lon, sous_rayon, profondeur + 1)
            return
        if total > MAX_RESULTATS:
            resultat.incomplete = True  # zone encore trop dense : on lit ce qui est permis

        pages_max = MAX_RESULTATS // PAR_PAGE
        nb_pages = min(premiere.get("total_pages") or 1, pages_max)
        donnees, page = premiere, 1
        while True:
            for entreprise in donnees.get("results") or []:
                ajouter(entreprise)
            page += 1
            if page > nb_pages or not donnees.get("results"):
                break
            donnees = await _page(client, rythme, lat, lon, rayon, code, page)

    def ajouter(entreprise: dict):
        siren = entreprise.get("siren")
        if not siren:
            return
        deja = resultat.entreprises.get(siren)
        if deja is None:
            resultat.entreprises[siren] = entreprise
            return
        # Même cabinet vu depuis deux cercles : on réunit ses établissements
        connus = {e.get("siret") for e in deja.get("matching_etablissements") or []}
        for etab in entreprise.get("matching_etablissements") or []:
            if etab.get("siret") not in connus:
                deja.setdefault("matching_etablissements", []).append(etab)

    await parcourir(lat, lon, rayon, 0)
    return resultat


def etablissement_le_plus_proche(entreprise: dict, lat: float, lon: float,
                                 rayon: float) -> tuple[dict, float] | None:
    """L'établissement actif le plus proche du centre, s'il est dans le rayon."""
    candidats = list(entreprise.get("matching_etablissements") or [])
    if not candidats and entreprise.get("siege"):
        candidats = [entreprise["siege"]]
    meilleur = None
    for etab in candidats:
        if etab.get("etat_administratif") != "A":
            continue
        try:
            e_lat, e_lon = float(etab["latitude"]), float(etab["longitude"])
        except (KeyError, TypeError, ValueError):
            continue
        d = distance_km(lat, lon, e_lat, e_lon)
        if d <= rayon and (meilleur is None or d < meilleur[1]):
            meilleur = (etab, d)
    return meilleur


async def compter_zone(client: httpx.AsyncClient, rythme: Rythme, lat: float, lon: float,
                       rayon: int, code: str) -> int:
    """Nombre d'unités légales d'un code NAF dans le cercle (une seule requête). Lève CodeRefuse."""
    params = {"lat": f"{lat:.6f}", "long": f"{lon:.6f}", "radius": rayon,
              "activite_principale": code, "per_page": 1, "page": 1}
    reponse = await obtenir(client, rythme, URL_NEAR_POINT, params, "Le registre des entreprises")
    if reponse.status_code == 400:
        raise CodeRefuse(f"Le registre refuse le code {code}")
    if reponse.status_code != 200:
        raise ErreurRegistre(f"Le registre des entreprises a répondu par une erreur {reponse.status_code}.")
    try:
        return int(reponse.json().get("total_results") or 0)
    except (ValueError, TypeError):
        return 0
