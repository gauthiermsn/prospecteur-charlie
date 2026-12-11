"""Vérification d'un site candidat : robots.txt, page d'accueil, preuve forte (SIREN, nom + adresse…).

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
from urllib.parse import urlparse

from app.lecture.personnes import liens_du_menu
from app.sites.filtres import normaliser_domaine, raison_refus
from app.sites.preuve import Identite, autre_societe, chercher_preuve, page_de_parking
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


async def _lire(client, politesse, url):
    """(réponse, html) ; lève les erreurs httpx."""
    await politesse.attendre(normaliser_domaine(url))
    page = await client.get(url)
    html = page.content[:TAILLE_MAX_PAGE].decode(page.encoding or "utf-8", "replace")
    return page, html


def _meme_domaine(a: str, b: str) -> bool:
    """Même site : seuls « www. » et http → https sont admis comme différence."""
    return normaliser_domaine(a) == normaliser_domaine(b)


async def verifier(client: httpx.AsyncClient, politesse: Politesse, url: str,
                   identite: Identite, exigeant: bool = False) -> Verdict:
    """Lit robots.txt puis la page d'accueil (et, si besoin, les mentions légales et la
    page contact) et décide : trouvé, douteux ou refusé.

    Trouvé seulement avec une preuve forte (app/sites/preuve.py). exigeant=True
    (domaine deviné par nous) : une redirection vers un autre domaine est refusée,
    et le nom + le métier ne suffisent pas (SIREN ou adresse exigés).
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
    regles = None
    if robots.status_code == 200 and "text/html" not in robots.headers.get("content-type", ""):
        regles = RobotFileParser()
        regles.parse(robots.text.splitlines())
        if not regles.can_fetch(NOM_ROBOT, url):
            return Verdict(DOUTEUX, url, "robots.txt interdit la lecture du site")

    # 2. Page d'accueil (chaque redirection est contrôlée par le transport public)
    try:
        page, html = await _lire(client, politesse, url)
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
    if exigeant and not _meme_domaine(url, finale):
        return Verdict(REFUSE, finale, f"redirige vers un autre domaine ({normaliser_domaine(finale)})")
    if page.status_code != 200:
        return Verdict(DOUTEUX, finale, f"la page d'accueil répond par une erreur {page.status_code}")
    if "html" not in page.headers.get("content-type", "text/html"):
        return Verdict(DOUTEUX, finale, "la page d'accueil n'est pas une page web")
    texte = texte_de_page(html)
    if page_de_parking(texte):
        return Verdict(REFUSE, finale, "page de parking ou de revente de nom de domaine")

    # 3. Preuve forte sur l'accueil, sinon sur les mentions légales et la page contact.
    #    Une preuve par le nom est contre-vérifiée sur les mentions légales : le SIREN d'une
    #    autre société y annule tout (test de Vannes).
    pages = [(finale, texte)]
    raison = chercher_preuve(identite, pages, exigeant=exigeant)
    autre = autre_societe(identite, texte)
    hote = urlparse(finale).netloc.lower().removeprefix("www.")
    if not autre and not (raison or "").startswith("SIREN"):
        familles = ("mentions",) if raison else ("mentions", "contact")
        for lien in liens_du_menu(html, finale, 2, familles=familles):
            if regles and not regles.can_fetch(NOM_ROBOT, lien):
                continue
            try:
                reponse, html_lien = await _lire(client, politesse, lien)
            except httpx.HTTPError:
                continue
            if reponse.status_code != 200 or urlparse(str(reponse.url)).netloc.lower().removeprefix("www.") != hote:
                continue
            texte_lien = texte_de_page(html_lien)
            pages.append((str(reponse.url), texte_lien))
            autre = autre_societe(identite, texte_lien)
            if autre:
                break
            nouvelle = chercher_preuve(identite, pages[-1:], exigeant=exigeant)
            if nouvelle and (not raison or nouvelle.startswith("SIREN")):
                raison = nouvelle
            if raison and raison.startswith("SIREN"):
                break
    if autre:
        return Verdict(DOUTEUX, finale, f"le site affiche le SIREN d'une autre société ({autre})")
    if raison:
        return Verdict(TROUVE, finale, raison)
    if not identite.forts:
        return Verdict(DOUTEUX, finale, "pas de SIREN sur le site, et le nom du cabinet est trop "
                                        "courant pour prouver que c'est le sien")
    return Verdict(DOUTEUX, finale, "aucune preuve que ce site est celui du cabinet "
                                    "(ni SIREN, ni nom avec adresse ou métier)")
