"""Sites web connus d'OpenStreetMap : une requête Overpass pour toute la zone.

Adapté de Sellbird (sellbird/collectors/discover.py, classe OpenStreetMap :
miroirs Overpass, délai de garde, statuts à réessayer, User-Agent honnête).
Modifié le 8 décembre 2026 : une seule requête par zone, rapprochement par nom
et distance, messages en français. Lot A : tous les métiers (bureaux, agences
immobilières, pharmacies, médecins, dentistes, santé) et lieux sans site gardés
pour leur téléphone.

Règles d'usage d'Overpass : peu de requêtes, jamais en parallèle, un
User-Agent qui dit qui on est, et on patiente quand le serveur est chargé.
"""

import asyncio
import math
from dataclasses import dataclass

import httpx

from app.registre.client import USER_AGENT, delai_retry_after
from app.registre.entreprises import distance_km
from app.lecture.coordonnees import normaliser_numero
import re

from app.registre.geocodage import simplifier
from app.sites.filtres import mots_forts, normaliser_url, raison_refus, similarite_noms

# Instances publiques et gratuites listées sur wiki.openstreetmap.org/wiki/Overpass_API (vérifié le
# 11/12/2026) : ovp.dresel.systems (4 requêtes en parallèle par adresse au plus, User-Agent demandé)
# et overpass.private.coffee (sans limite annoncée). Une seule requête par recherche, jamais en parallèle.
MIROIRS = (
    "https://overpass-api.de/api/interpreter",
    "https://ovp.dresel.systems/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
)
STATUTS_A_REESSAYER = frozenset({429, 500, 502, 503, 504})
DELAI_SERVEUR = 180  # secondes accordées à Overpass pour calculer
DELAI_HTTP = httpx.Timeout(connect=10.0, read=240.0, write=10.0, pool=10.0)
TOURS = 2           # passages sur la liste des miroirs
ATTRIBUTION = "© les contributeurs d'OpenStreetMap (licence ODbL)"
ATTENTE = 5.0       # secondes avant le 2e essai, puis doublées à chaque essai (demandé par Overpass)

# Rapprochement : nom assez proche ET point assez près de l'établissement
SIMILARITE_MIN = 0.5
DISTANCE_MAX_KM = 1.5
DISTANCE_SURE_KM = 0.3  # téléphone d'un lieu sans site prouvé : à moins de 300 m


class OverpassIndisponible(RuntimeError):
    pass


# Ce qu'on cherche dans OpenStreetMap. office=* couvre aussi office=engineer (ingénierie),
# office=notary, office=lawyer, office=accountant, office=financial_advisor…
FILTRES = (
    '["office"]',
    '["shop"="estate_agent"]',
    '["amenity"="pharmacy"]',
    '["amenity"="doctors"]',
    '["amenity"="dentist"]',
    '["healthcare"]',
)
CLES_UTILES = ("website", "contact:website", "phone", "contact:phone")
LIEN_OSM = "https://www.openstreetmap.org/{}"


@dataclass
class LieuOSM:
    nom: str
    url: str | None          # None : lieu sans site (ou lien refusé : annuaire, réseau social)
    latitude: float
    longitude: float
    osm_id: str              # « node/123 »
    telephone: str | None = None   # « 03 20 00 00 00 »
    genre: str | None = None       # type OSM : pharmacy, dentist, notary, estate_agent…

    @property
    def lien(self) -> str:
        return LIEN_OSM.format(self.osm_id)


def requete_overpass(lat: float, lon: float, rayon_km: float) -> str:
    """Tous les lieux des métiers visés qui ont un nom et un site OU un téléphone.

    Un RECTANGLE autour du cercle (et non « around ») : bien plus rapide à calculer. Mesure du
    11/12/2026 sur Toulouse (11,5 km) : « around » dépassait la limite de temps des instances de
    secours, le rectangle répond en 62 s. Les coins en trop sont écartés au rapprochement (1,5 km)."""
    dlat = rayon_km / 111.0
    dlon = rayon_km / (111.0 * max(math.cos(math.radians(lat)), 0.01))
    autour = f"({lat - dlat:.6f},{lon - dlon:.6f},{lat + dlat:.6f},{lon + dlon:.6f})"
    clauses = "".join(
        f'nwr{filtre}["name"]["{cle}"]{autour};'
        for filtre in FILTRES
        for cle in CLES_UTILES
    )
    return f"[out:json][timeout:{DELAI_SERVEUR}];({clauses});out tags center;"


def lire_elements(donnees: dict) -> list[LieuOSM]:
    lieux, vus = [], set()
    for el in donnees.get("elements") or []:
        tags = el.get("tags") or {}
        osm_id = f"{el.get('type')}/{el.get('id')}"
        lat = el.get("lat", (el.get("center") or {}).get("lat"))
        lon = el.get("lon", (el.get("center") or {}).get("lon"))
        if lat is None or lon is None or not tags.get("name") or osm_id in vus:
            continue
        url = normaliser_url(tags.get("website") or tags.get("contact:website") or "") or None
        if url and raison_refus(url):
            url = None  # un lien Facebook ou d'annuaire n'est pas un site de cabinet
        brut = (tags.get("phone") or tags.get("contact:phone") or "").split(";")[0]
        telephone = normaliser_numero(brut)
        if not url and not telephone:
            continue
        vus.add(osm_id)
        genre = tags.get("amenity") or tags.get("shop") or tags.get("office") or tags.get("healthcare")
        lieux.append(LieuOSM(tags["name"], url, float(lat), float(lon), osm_id, telephone, genre))
    return lieux


async def lieux_de_la_zone(client: httpx.AsyncClient, lat: float, lon: float, rayon_km: float,
                           sommeil=asyncio.sleep) -> list[LieuOSM]:
    """Tous les lieux de la zone qui ont un site ou un téléphone. Lève OverpassIndisponible si aucun miroir ne répond."""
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


# Types OSM propres à chaque métier : un lieu d'un AUTRE métier n'est jamais le cabinet
# (contrôle de Bordeaux, 11/12/2026 : une pharmacie avait reçu le numéro d'un cabinet dentaire voisin
# portant le même nom de rue). Un type absent ou général (company, yes…) ne décide rien.
GENRES = {
    "pharmacie": {"pharmacy", "chemist"},
    "dentiste": {"dentist"},
    "médecin": {"doctors", "doctor", "clinic", "physician"},
    "notaire": {"notary"},
    "avocat": {"lawyer"},
    "expert-comptable": {"accountant", "tax_advisor"},
    "agent immobilier": {"estate_agent"},
    "courtier": {"financial", "financial_advisor", "insurance"},
    "ingénierie": {"engineer", "architect"},
}
_TOUS_LES_GENRES = set().union(*GENRES.values())


def genre_compatible(categorie: str | None, genre: str | None) -> bool:
    if not categorie or not genre or genre not in _TOUS_LES_GENRES or categorie not in GENRES:
        return True
    return genre in GENRES.get(categorie, set())


def _mots(texte: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", simplifier(texte or "")))


def lieu_sur(nom: str, communes, lat: float, lon: float, lieu: LieuOSM, categorie: str | None = None) -> bool:
    """Le lieu est-il SÛREMENT le cabinet ? Exigé pour garder son téléphone quand son site n'est pas
    prouvé (mesure du 11/12/2026 : « nom proche à 1,5 km » donnait des numéros faux).
    - tous les mots forts du nom du cabinet sont dans le nom du lieu, ET tous les mots forts du nom
      du lieu sont dans celui du cabinet (contrôle de Toulouse : « Pharmacie Dispan Puig » n'est pas
      « Pharmacie Dispan », autre officine, autre pharmacien) ;
    - le lieu est à moins de 300 m ;
    - son type OSM n'est pas celui d'un autre métier."""
    forts = mots_forts(nom, communes)
    if not forts or not forts <= _mots(lieu.nom):
        return False
    if not mots_forts(lieu.nom or "", communes) <= _mots(nom):
        return False
    if not genre_compatible(categorie, lieu.genre):
        return False
    return distance_km(lat, lon, lieu.latitude, lieu.longitude) <= DISTANCE_SURE_KM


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
