"""Recherche du site par moteur de recherche (Serper), seulement si le CGP a une clé.

La clé n'est jamais dans le code : elle est lue dans le coffre Windows
(keyring, service « prospecteur-charlie », nom « serper ») ou dans la variable
d'environnement SERPER_API_KEY. L'écran Réglages la gérera à l'étape 8.

Appel adapté de Sellbird (sellbird/collectors/discover.py, classe Serper :
point d'entrée, en-tête X-API-KEY, num ≤ 10 pour les comptes gratuits).
"""

import os
import sqlite3
from datetime import datetime

import httpx

from app.registre.client import ErreurRegistre, Rythme, obtenir_post
from app.sites.filtres import nom_correspond_domaine, normaliser_url, raison_refus, similarite_noms

URL_SERPER = "https://google.serper.dev/search"
SERVICE_COFFRE = "prospecteur-charlie"
NOM_CLE = "serper"


def lire_cle() -> str | None:
    """La clé Serper du CGP, ou None. Aucune erreur si le coffre est indisponible."""
    try:
        import keyring
        cle = keyring.get_password(SERVICE_COFFRE, NOM_CLE)
    except Exception:  # coffre absent ou verrouillé : on fait sans
        cle = None
    cle = cle or os.environ.get("SERPER_API_KEY")
    return cle.strip() if cle and cle.strip() else None


def compter_recherche(connexion: sqlite3.Connection) -> None:
    mois = datetime.now().strftime("%Y-%m")
    connexion.execute(
        "INSERT INTO utilisation_serper VALUES (?, 1) "
        "ON CONFLICT(mois) DO UPDATE SET recherches = recherches + 1", (mois,))
    connexion.commit()


async def chercher(client: httpx.AsyncClient, rythme: Rythme, cle: str, nom: str,
                   ville: str) -> list[tuple[str, str]]:
    """Résultats (url, titre) pour « nom du cabinet + ville »."""
    return await rechercher(client, rythme, cle, f"{nom} {ville}")


async def rechercher(client: httpx.AsyncClient, rythme: Rythme, cle: str, requete: str) -> list[tuple[str, str]]:
    """Résultats (url, titre) d'une recherche Serper. Le compteur est tenu par l'appelant."""
    reponse = await obtenir_post(
        client, rythme, URL_SERPER,
        {"q": requete, "gl": "fr", "hl": "fr", "num": 10},
        {"X-API-KEY": cle}, "Le moteur de recherche",
    )
    if reponse.status_code in (401, 403):
        raise ErreurRegistre("La clé Serper est refusée : vérifiez-la dans les réglages.")
    if reponse.status_code != 200:
        raise ErreurRegistre(f"Le moteur de recherche a répondu par une erreur {reponse.status_code}.")
    return [(r.get("link") or "", r.get("title") or "") for r in reponse.json().get("organic") or []]


def choisir(nom: str, resultats: list[tuple[str, str]]) -> str | None:
    """Premier résultat qui n'est pas un annuaire et dont le domaine ou le titre correspond au nom."""
    for lien, titre in resultats:
        url = normaliser_url(lien)
        if not url or raison_refus(url):
            continue
        if nom_correspond_domaine(nom, url) or similarite_noms(nom, titre) >= 0.5:
            return url
    return None
