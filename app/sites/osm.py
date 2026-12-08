"""Sites web connus d'OpenStreetMap : une requête Overpass pour toute la zone.

Adapté de Sellbird (sellbird/collectors/discover.py, classe OpenStreetMap :
miroirs Overpass, délai de garde, statuts à réessayer, User-Agent honnête).
Modifié le 8 décembre 2026 : une seule requête par zone (bureaux et agences
qui ont un site), rapprochement par nom et distance, messages en français.

Règles d'usage d'Overpass : peu de requêtes, jamais en parallèle, un
User-Agent qui dit qui on est, et on patiente quand le serveur est chargé.
"""

import asyncio
from dataclasses import dataclass

import httpx

from app.registre.client import USER_AGENT, delai_retry_after
from app.registre.entreprises import distance_km
from app.sites.filtres import normaliser_url, raison_refus, similarite_noms

MIROIRS = (
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
)
STATUTS_A_REESSAYER = frozenset({429, 500, 502, 503, 504})
DELAI_SERVEUR = 90  # secondes accordées à Overpass pour calculer
DELAI_HTTP = httpx.Timeout(connect=10.0, read=120.0, write=10.0, pool=10.0)
TOURS = 3           # passages sur la liste des miroirs
ATTENTE = 5.0       # secondes avant le 2e essai, puis doublées à chaque essai (demandé par Overpass)

# Rapprochement : nom assez proche ET point assez près de l'établissement
SIMILARITE_MIN = 0.5
DISTANCE_MAX_KM = 1.5


class OverpassIndisponible(RuntimeError):
    pass


@dataclass
class LieuOSM:
    nom: str
    url: str
    latitude: float
    longitude: float
    osm_id: str


def requete_overpass(lat: float, lon: float, rayon_km: float) -> str:
    """Bureaux (office=*) et agences immobilières (shop=estate_agent) avec un site."""
    autour = f"(around:{int(rayon_km * 1000)},{lat:.6f},{lon:.6f})"
    clauses = "".join(
        f'nwr{filtre}["name"]["{cle}"]{autour};'
        for filtre in ('["office"]', '["shop"="estate_agent"]')
        for cle in ("website", "contact:website")
    )
    return f"[out:json][timeout:{DELAI_SERVEUR}];({clauses});out tags center;"


def lire_elements(donnees: dict) -> list[LieuOSM]:
    lieux = []
    for el in donnees.get("elements") or []:
        tags = el.get("tags") or {}
        url = normaliser_url(tags.get("website") or tags.get("contact:website") or "")
        lat = el.get("lat", (el.get("center") or {}).get("lat"))
        lon = el.get("lon", (el.get("center") or {}).get("lon"))
        if not url or lat is None or lon is None or not tags.get("name"):
            continue
        if raison_refus(url):
            continue  # un lien Facebook ou d'annuaire n'est pas un site de cabinet
        lieux.append(LieuOSM(tags["name"], url, float(lat), float(lon), f"{el.get('type')}/{el.get('id')}"))
    return lieux


async def lieux_de_la_zone(client: httpx.AsyncClient, lat: float, lon: float, rayon_km: float,
                           sommeil=asyncio.sleep) -> list[LieuOSM]:
    """Tous les lieux de la zone qui ont un site. Lève OverpassIndisponible si aucun miroir ne répond."""
    corps = {"data": requete_overpass(lat, lon, rayon_km)}
    entetes = {"User-Agent": USER_AGENT}
    essai = 0
    for _ in range(TOURS):
        for miroir in MIROIRS:
            if essai:
                await sommeil(ATTENTE * 2 ** (essai - 1))
            essai += 1
            try:
                reponse = await client.post(miroir, data=corps, headers=entetes, timeout=DELAI_HTTP)
            except httpx.HTTPError:
                continue
            if reponse.status_code in STATUTS_A_REESSAYER:
                if reponse.status_code == 429:
                    await sommeil(delai_retry_after(reponse.headers.get("Retry-After")))
                continue
            if reponse.status_code != 200:
                raise OverpassIndisponible(f"OpenStreetMap a refusé la demande (erreur {reponse.status_code}).")
            donnees = lire_json(reponse)
            if donnees is None:
                continue  # page d'erreur ou calcul interrompu : on essaie ailleurs
            return lire_elements(donnees)
    raise OverpassIndisponible(
        "OpenStreetMap (service bénévole) est surchargé en ce moment : sites cherchés sans lui."
    )


def lire_json(reponse: httpx.Response) -> dict | None:
    """Le JSON d'Overpass, ou None si le serveur a renvoyé une page d'erreur
    (certains miroirs répondent 200 avec du HTML) ou un calcul interrompu."""
    try:
        donnees = reponse.json()
    except ValueError:
        return None
    if not isinstance(donnees, dict) or "elements" not in donnees:
        return None
    if "error" in str(donnees.get("remark", "")).lower():
        return None
    return donnees


def rapprocher(nom: str, lat: float, lon: float, lieux: list[LieuOSM]) -> LieuOSM | None:
    """Le lieu OSM qui correspond au cabinet : nom proche et à moins de 1,5 km."""
    meilleur, cle_meilleure = None, None
    for lieu in lieux:
        similarite = similarite_noms(nom, lieu.nom)
        if similarite < SIMILARITE_MIN:
            continue
        distance = distance_km(lat, lon, lieu.latitude, lieu.longitude)
        if distance > DISTANCE_MAX_KM:
            continue  # homonyme ailleurs
        cle = (similarite, -distance)
        if cle_meilleure is None or cle > cle_meilleure:
            meilleur, cle_meilleure = lieu, cle
    return meilleur
