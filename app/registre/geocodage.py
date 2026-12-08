"""Géocodage d'une ville avec le service de l'IGN (Géoplateforme).

Chaque ville trouvée est gardée dans la base : elle n'est demandée qu'une fois
(idée reprise de Sellbird, sellbird/collectors/discover.py, `geocode_city`).
"""

import re
import sqlite3
import unicodedata
from dataclasses import dataclass
from datetime import datetime

import httpx

from app.registre.client import ErreurRegistre, Rythme, obtenir

URL_GEOCODAGE = "https://data.geopf.fr/geocodage/search"
SOURCE_GEOCODAGE = "Géoplateforme IGN (data.geopf.fr/geocodage)"


class VilleIntrouvable(ErreurRegistre):
    pass


@dataclass
class Lieu:
    nom: str
    code_insee: str | None
    code_postal: str | None
    latitude: float
    longitude: float


def simplifier(texte: str) -> str:
    """Minuscules, sans accents, espaces réduits : « Marcq-en-Barœul » → « marcq-en-baroeul »."""
    texte = texte.replace("œ", "oe").replace("Œ", "OE")
    texte = unicodedata.normalize("NFD", texte)
    texte = "".join(c for c in texte if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", texte).strip().lower()


def separer_code_postal(ville: str) -> tuple[str, str | None]:
    """« Lille (59000) » → (« Lille », « 59000 »)."""
    trouve = re.search(r"\b(\d{5})\b", ville)
    code = trouve.group(1) if trouve else None
    nom = re.sub(r"[()]|\b\d{5}\b", " ", ville)
    return re.sub(r"\s+", " ", nom).strip(" ,"), code


async def geocoder(connexion: sqlite3.Connection, client: httpx.AsyncClient,
                   rythme: Rythme, ville: str) -> Lieu:
    """Renvoie le centre de la commune. Lève VilleIntrouvable si rien ne correspond."""
    requete = simplifier(ville)
    if not requete:
        raise VilleIntrouvable("Indiquez une ville.")

    ligne = connexion.execute(
        "SELECT nom, code_insee, code_postal, latitude, longitude FROM villes WHERE requete = ?",
        (requete,),
    ).fetchone()
    if ligne:
        return Lieu(**dict(ligne))

    nom, code_postal = separer_code_postal(ville)
    params = {"q": nom or ville, "type": "municipality", "limit": 1}
    if code_postal:
        params["postcode"] = code_postal
    reponse = await obtenir(client, rythme, URL_GEOCODAGE, params, "Le service de géocodage")
    if reponse.status_code != 200:
        raise ErreurRegistre(f"Le service de géocodage a refusé la demande (erreur {reponse.status_code}).")

    resultats = reponse.json().get("features") or []
    if not resultats:
        raise VilleIntrouvable(f"Ville introuvable : « {ville} ». Vérifiez l'orthographe.")

    proprietes = resultats[0].get("properties", {})
    longitude, latitude = resultats[0]["geometry"]["coordinates"][:2]  # ordre GeoJSON
    lieu = Lieu(
        nom=proprietes.get("name") or proprietes.get("city") or nom,
        code_insee=proprietes.get("citycode"),
        code_postal=proprietes.get("postcode"),
        latitude=float(latitude),
        longitude=float(longitude),
    )
    connexion.execute(
        "INSERT OR REPLACE INTO villes VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (requete, lieu.nom, lieu.code_insee, lieu.code_postal, lieu.latitude,
         lieu.longitude, SOURCE_GEOCODAGE, datetime.now().isoformat(timespec="seconds")),
    )
    connexion.commit()
    return lieu
