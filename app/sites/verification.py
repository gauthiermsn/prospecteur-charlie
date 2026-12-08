"""Vérification légère d'un site candidat : robots.txt, page d'accueil, nom ou ville.

Lecture polie : robots.txt respecté, 1 à 2 secondes entre deux pages d'un même
site (plusieurs sites différents peuvent être lus en même temps).
"""

import asyncio
import random
import re
import time
from dataclasses import dataclass
from html import unescape
from urllib.robotparser import RobotFileParser

import httpx

from app.registre.geocodage import simplifier
from app.sites.filtres import mots_distinctifs, nom_correspond_domaine, normaliser_domaine, raison_refus
from app.sites.reseau import AdresseInterdite

NOM_ROBOT = "ProspecteurCharlie"
TAILLE_MAX_PAGE = 2_000_000  # octets lus au plus sur une page d'accueil

TROUVE, DOUTEUX, REFUSE = "trouvé", "douteux", "refusé"


@dataclass
class Verdict:
    statut: str          # trouvé, douteux ou refusé (site à écarter)
    url: str             # adresse finale, après redirections
    raison: str


class Politesse:
    """1 à 2 secondes entre deux pages d'un même site."""

    def __init__(self, minimum=1.0, maximum=2.0, horloge=time.monotonic, sommeil=asyncio.sleep):
        self.minimum, self.maximum = minimum, maximum
        self.horloge, self.sommeil = horloge, sommeil
        self._derniere: dict[str, float] = {}
        self._verrous: dict[str, asyncio.Lock] = {}

    async def attendre(self, domaine: str) -> None:
        verrou = self._verrous.setdefault(domaine, asyncio.Lock())
        async with verrou:
            derniere = self._derniere.get(domaine)
            if derniere is not None:
                attente = derniere + random.uniform(self.minimum, self.maximum) - self.horloge()
                if attente > 0:
                    await self.sommeil(attente)
            self._derniere[domaine] = self.horloge()


def texte_de_page(html: str) -> str:
    html = re.sub(r"(?is)<(script|style|noscript)\b.*?</\1>", " ", html)
    return simplifier(unescape(re.sub(r"<[^>]+>", " ", html)))


async def verifier(client: httpx.AsyncClient, politesse: Politesse, url: str,
                   nom: str, ville: str | None, exigeant: bool = False) -> Verdict:
    """Lit robots.txt puis la page d'accueil et décide : trouvé, douteux ou refusé.

    exigeant=True (domaine deviné par nous) : tous les mots distinctifs du nom
    doivent être sur la page ; la ville ou le nom dans l'adresse ne suffisent pas.
    """
    domaine = normaliser_domaine(url)

    # 1. robots.txt : s'il interdit la page d'accueil à notre programme, on ne la lit pas.
    await politesse.attendre(domaine)
    try:
        robots = await client.get(url.rstrip("/") + "/robots.txt")
    except AdresseInterdite:
        return Verdict(REFUSE, url, "le site mène à une adresse non publique")
    except httpx.HTTPError:
        return Verdict(DOUTEUX, url, "le site ne répond pas")
    if robots.status_code == 200 and "text/html" not in robots.headers.get("content-type", ""):
        regles = RobotFileParser()
        regles.parse(robots.text.splitlines())
        if not regles.can_fetch(NOM_ROBOT, url):
            return Verdict(DOUTEUX, url, "robots.txt interdit la lecture du site")

    # 2. Page d'accueil (chaque redirection est contrôlée par le transport public)
    await politesse.attendre(domaine)
    try:
        page = await client.get(url)
    except AdresseInterdite:
        return Verdict(REFUSE, url, "le site redirige vers une adresse non publique")
    except httpx.TooManyRedirects:
        return Verdict(DOUTEUX, url, "trop de redirections")
    except httpx.HTTPError:
        return Verdict(DOUTEUX, url, "le site ne répond pas")

    finale = str(page.url)
    motif = raison_refus(finale)
    if motif:
        return Verdict(REFUSE, finale, f"redirige vers un site refusé ({motif})")
    if page.status_code != 200:
        return Verdict(DOUTEUX, finale, f"la page d'accueil répond par une erreur {page.status_code}")
    if "html" not in page.headers.get("content-type", "text/html"):
        return Verdict(DOUTEUX, finale, "la page d'accueil n'est pas une page web")

    # 3. Le nom du cabinet ou sa ville apparaît-il ?
    texte = texte_de_page(page.content[:TAILLE_MAX_PAGE].decode(page.encoding or "utf-8", "replace"))
    mots = re.findall(r"[a-z0-9]+", texte)
    if exigeant:
        attendus = mots_distinctifs(nom)
        if attendus and attendus <= set(mots):
            return Verdict(TROUVE, finale, f"nom complet du cabinet sur la page ({', '.join(sorted(attendus))})")
        return Verdict(DOUTEUX, finale, "le nom complet du cabinet n'est pas sur la page")
    presents = {m for m in mots_distinctifs(nom) if len(m) >= 4} & set(mots)
    if presents:
        return Verdict(TROUVE, finale, f"nom du cabinet sur la page ({', '.join(sorted(presents))})")
    if nom_correspond_domaine(nom, finale):
        return Verdict(TROUVE, finale, "nom du cabinet dans l'adresse du site")
    if ville and re.search(rf"\b{re.escape(simplifier(ville))}\b", texte):
        return Verdict(TROUVE, finale, f"ville du cabinet sur la page ({ville})")
    return Verdict(DOUTEUX, finale, "ni le nom ni la ville du cabinet sur la page d'accueil")
