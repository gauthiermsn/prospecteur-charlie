"""Accès aux sites des cabinets : adresses publiques seulement.

Adapté de Sellbird (sellbird/public_http.py : PublicHTTPTransport,
_public_address, public_http_client). Modifié le 8 décembre 2026 pour le
Prospecteur Charlie : commentaires en français, résolveur DNS et transport
interne remplaçables pour les tests sans réseau.

Chaque requête, redirections comprises, résout le nom du site, vérifie que
toutes les adresses sont publiques (jamais 127.0.0.1, 192.168.x.x, 10.x.x.x…),
puis se connecte à l'adresse vérifiée : un site ne peut pas faire lire au
programme une machine du réseau local du CGP.
"""

import asyncio
import ipaddress
import socket
from time import monotonic

import httpx


class AdresseInterdite(httpx.RequestError):
    """La destination n'est pas un site web public."""


_RESEAUX_TRADUCTION = (
    ipaddress.ip_network("64:ff9b::/96"),
    ipaddress.ip_network("64:ff9b:1::/48"),
)


def adresse_publique(valeur: str) -> str:
    """Refuse les adresses spéciales (locales, privées, réservées…)."""
    if "%" in valeur:
        raise ValueError("adresse à portée locale")
    adresse = ipaddress.ip_address(valeur)
    if (not adresse.is_global or adresse.is_multicast or adresse.is_reserved
            or adresse.is_unspecified):
        raise ValueError("adresse non publique")
    if isinstance(adresse, ipaddress.IPv6Address):
        if (adresse.is_site_local or adresse.ipv4_mapped or adresse.sixtofour or adresse.teredo
                or any(adresse in reseau for reseau in _RESEAUX_TRADUCTION)):
            raise ValueError("adresse IPv6 traduite non prise en charge")
    return str(adresse)


async def _resoudre_dns(hote: str, port: int, delai: float) -> list[str]:
    reponses = await asyncio.wait_for(
        asyncio.get_running_loop().getaddrinfo(hote, port, type=socket.SOCK_STREAM),
        timeout=delai,
    )
    return [ligne[4][0] for ligne in reponses]


class TransportPublic(httpx.AsyncBaseTransport):
    """Transport qui vérifie chaque destination avant de s'y connecter."""

    def __init__(self, resoudre=None, interne: httpx.AsyncBaseTransport | None = None):
        self._resoudre = resoudre or _resoudre_dns
        # Pas de connexion réutilisée d'un domaine à l'autre (même adresse possible).
        self._interne = interne or httpx.AsyncHTTPTransport(
            trust_env=False, limits=httpx.Limits(max_keepalive_connections=0),
        )

    async def handle_async_request(self, requete: httpx.Request) -> httpx.Response:
        url = requete.url
        hote = url.raw_host.decode("ascii")
        if (url.scheme not in {"http", "https"} or not hote
                or url.username or url.password or "%" in hote
                or hote.rstrip(".").lower() == "localhost"
                or hote.rstrip(".").lower().endswith(".localhost")):
            raise AdresseInterdite("Seuls les sites web publics sont autorisés", request=requete)
        port = url.port if url.port is not None else (443 if url.scheme == "https" else 80)
        if not 1 <= port <= 65535:
            raise AdresseInterdite("Port invalide", request=requete)
        delai = requete.extensions.get("timeout", {}).get("connect")
        budget = delai if delai is not None else 10.0
        echeance = monotonic() + budget

        try:
            litteral = ipaddress.ip_address(hote)
        except ValueError:
            litteral = None
        try:
            if litteral is not None:
                adresses = [adresse_publique(hote)]
            else:
                adresses = list(dict.fromkeys(
                    adresse_publique(a) for a in await self._resoudre(hote, port, budget)))
                if not adresses:
                    raise ValueError("aucune adresse")
                adresses.sort(key=lambda v: ipaddress.ip_address(v).version)  # IPv4 d'abord
        except ValueError as exc:
            raise AdresseInterdite("Le site mène à une adresse non publique", request=requete) from exc
        except asyncio.TimeoutError as exc:
            raise httpx.ConnectTimeout("Résolution DNS trop longue", request=requete) from exc
        except OSError as exc:
            raise httpx.ConnectError("Résolution DNS impossible", request=requete) from exc

        entetes = requete.headers.copy()
        entetes["Host"] = url.netloc.decode("ascii")
        for index, adresse in enumerate(adresses):
            restant = echeance - monotonic()
            if restant <= 0:
                raise httpx.ConnectTimeout("Délai de connexion dépassé", request=requete)
            extensions = {
                **requete.extensions, "sni_hostname": hote,
                "timeout": {**requete.extensions.get("timeout", {}), "connect": restant},
            }
            epinglee = httpx.Request(
                method=requete.method, url=url.copy_with(host=adresse),
                headers=entetes, stream=requete.stream, extensions=extensions,
            )
            try:
                return await self._interne.handle_async_request(epinglee)
            except (httpx.ConnectError, httpx.ConnectTimeout):
                if index == len(adresses) - 1:
                    raise

    async def nom_existe(self, hote: str, delai: float = 5.0) -> bool:
        """Le nom de domaine existe-t-il (DNS) ? Sert à ne jamais ouvrir un domaine deviné qui
        n'existe pas : aucune requête web pour rien."""
        try:
            return bool(await self._resoudre(hote, 443, delai))
        except (OSError, asyncio.TimeoutError, ValueError):
            return False

    async def aclose(self) -> None:
        await self._interne.aclose()


def client_sites(user_agent: str, transport: httpx.AsyncBaseTransport | None = None,
                 delai: float = 15.0) -> httpx.AsyncClient:
    """Client pour lire les sites : chaque connexion et redirection est vérifiée."""
    return httpx.AsyncClient(
        transport=transport or TransportPublic(), trust_env=False, timeout=delai,
        headers={"User-Agent": user_agent, "Accept": "text/html,application/xhtml+xml"},
        follow_redirects=True, max_redirects=5,
    )
