"""Client HTTP poli : débit limité, reprise après 429 et après coupure.

Adapté de Sellbird (sellbird/collectors/discover.py, classe TinyFish :
`_pace` pour l'espacement des requêtes et la reprise sur HTTP 429 avec
Retry-After). Modifié le 8 décembre 2026 pour le Prospecteur Charlie :
débit en requêtes par seconde, 3 reprises au plus, messages en français.
"""

import asyncio
import time
from email.utils import parsedate_to_datetime

import httpx

USER_AGENT = (
    "ProspecteurCharlie/0.2 (outil local et gratuit pour conseillers en gestion "
    "de patrimoine ; github.com/gauthiermsn/prospecteur-charlie)"
)
DELAI_RESEAU = 20.0  # secondes avant d'abandonner une requête
ATTENTE_429_MAX = 60.0
REPRISES_429 = 3
REPRISES_RESEAU = 2


class ErreurRegistre(RuntimeError):
    """Le service ne répond pas ou refuse : le message est lisible par le CGP."""


def nouveau_client(transport: httpx.AsyncBaseTransport | None = None) -> httpx.AsyncClient:
    """Client avec une identification honnête du programme."""
    return httpx.AsyncClient(
        timeout=DELAI_RESEAU,
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
        transport=transport,
    )


class Rythme:
    """Espace les requêtes : au plus `par_seconde` requêtes par seconde.

    `horloge` et `sommeil` sont remplaçables pour les tests (pas de vraie attente).
    """

    def __init__(self, par_seconde: float, horloge=time.monotonic, sommeil=asyncio.sleep):
        self.intervalle = 1.0 / par_seconde
        self.horloge = horloge
        self.sommeil = sommeil
        self._derniere: float | None = None
        self._verrou = asyncio.Lock()
        self.requetes = 0

    async def attendre(self) -> None:
        async with self._verrou:
            if self._derniere is not None:
                attente = self._derniere + self.intervalle - self.horloge()
                if attente > 0:
                    await self.sommeil(attente)
            self._derniere = self.horloge()
            self.requetes += 1


def delai_retry_after(valeur: str | None) -> float:
    """Lit l'en-tête Retry-After (secondes ou date HTTP), borné entre 1 et 60 s."""
    attente = 5.0
    if valeur:
        try:
            attente = float(valeur)
        except ValueError:
            try:
                date = parsedate_to_datetime(valeur)
                attente = date.timestamp() - time.time()
            except (TypeError, ValueError):
                pass
    return min(ATTENTE_429_MAX, max(1.0, attente))


async def obtenir(client: httpx.AsyncClient, rythme: Rythme, url: str, params: dict,
                  nom_service: str) -> httpx.Response:
    """GET poli. Renvoie la réponse (y compris une erreur 400, que l'appelant lit)."""
    return await _requete(client, rythme, nom_service, "GET", url, params=params)


async def obtenir_post(client: httpx.AsyncClient, rythme: Rythme, url: str, json: dict,
                       entetes: dict, nom_service: str) -> httpx.Response:
    """POST poli (JSON), mêmes reprises que obtenir()."""
    return await _requete(client, rythme, nom_service, "POST", url, json=json, headers=entetes)


async def _requete(client, rythme, nom_service, methode, url, **options) -> httpx.Response:
    """Requête polie.

    Erreur 429 : attend le délai demandé (60 s au plus) puis réessaie, 3 fois au plus.
    Coupure réseau ou erreur serveur (5xx) : réessaie 2 fois.
    """
    essais_429 = 0
    essais_reseau = 0
    while True:
        await rythme.attendre()
        try:
            reponse = await client.request(methode, url, **options)
        except httpx.TransportError as erreur:
            if essais_reseau < REPRISES_RESEAU:
                essais_reseau += 1
                await rythme.sommeil(2.0 * essais_reseau)
                continue
            raise ErreurRegistre(
                f"{nom_service} ne répond pas. Vérifiez la connexion internet, puis réessayez."
            ) from erreur

        if reponse.status_code == 429:
            if essais_429 < REPRISES_429:
                essais_429 += 1
                await rythme.sommeil(delai_retry_after(reponse.headers.get("Retry-After")))
                continue
            raise ErreurRegistre(
                f"{nom_service} reçoit trop de demandes en ce moment. Réessayez dans quelques minutes."
            )

        if reponse.status_code >= 500:
            if essais_reseau < REPRISES_RESEAU:
                essais_reseau += 1
                await rythme.sommeil(2.0 * essais_reseau)
                continue
            raise ErreurRegistre(
                f"{nom_service} a un problème (erreur {reponse.status_code}). Réessayez plus tard."
            )
        return reponse
