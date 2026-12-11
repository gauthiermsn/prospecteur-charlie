"""Lire le site des cabinets sélectionnés dont le site a été trouvé (étape 3).

Lecture polie : robots.txt respecté, 1 à 2 s entre deux pages d'un même site,
6 pages au plus par cabinet (accueil + 5 liens du menu), 8 cabinets en
parallèle, adresses publiques seulement. Un site protégé contre les robots
est noté « site protégé » et laissé tel quel : on ne contourne jamais.

Minimisation (RGPD) : des personnes du site, on ne garde que les décideurs
(2 au plus) et leurs adresses ; les adresses générales et les téléphones du
cabinet sont gardés. Chaque ligne a sa page source et sa date.
Relancer ne relit pas un cabinet déjà lu.
"""

import asyncio
import sqlite3
import time
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import httpx

from app.lecture.analyse import Lecture, analyser
from app.lecture.coordonnees import GENERALE, telephone_douteux
from app.lecture.personnes import liens_du_menu
from app.registre.metiers import est_role_de_controle
from app.lecture.texte import page_protegee
from app.registre.client import USER_AGENT
from app.sites.filtres import normaliser_domaine, raison_refus
from app.sites.reseau import AdresseInterdite, client_sites
from app.sites.verification import NOM_ROBOT, Politesse

PARALLELES = 8
PAGES_MAX = 6
TAILLE_MAX_PAGE = 2_000_000
LU, PROTEGE, INTERDIT, MUET = "lu", "site protégé", "robots.txt interdit", "ne répond pas"
SOURCE_INDIQUE = "site indiqué par vous"


@dataclass
class BilanLecture:
    a_lire: int = 0
    lus: int = 0
    proteges: int = 0
    interdits: int = 0
    muets: int = 0
    pages: int = 0
    avec_decideur: int = 0
    avec_telephone: int = 0
    avec_email: int = 0
    avec_email_nominatif: int = 0
    avec_presentation: int = 0
    avec_specialites: int = 0
    avec_equipe: int = 0
    siren_confirme: int = 0
    reclasses: int = 0


@dataclass
class Bilan:
    categories: dict[str, BilanLecture] = field(default_factory=lambda: defaultdict(BilanLecture))
    deja_lus: int = 0
    duree: float = 0.0
    duree_analyse: float = 0.0


def _maintenant() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _a_lire(connexion: sqlite3.Connection, recherche_id: int) -> list[sqlite3.Row]:
    return connexion.execute(
        """SELECT c.siren, c.nom, c.categorie, c.date_creation, si.url
           FROM selections s
           JOIN cabinets c ON c.siren = s.siren
           JOIN sites si ON si.siren = c.siren AND si.statut = 'trouvé'
           WHERE s.recherche_id = ? AND NOT EXISTS (SELECT 1 FROM lectures l WHERE l.siren = c.siren)
           ORDER BY s.rang""", (recherche_id,)).fetchall()


async def _robots(client, politesse, url) -> RobotFileParser | None:
    await politesse.attendre(normaliser_domaine(url))
    try:
        reponse = await client.get(url.rstrip("/") + "/robots.txt")
    except httpx.HTTPError:
        return None
    if reponse.status_code != 200 or "text/html" in reponse.headers.get("content-type", ""):
        return None
    regles = RobotFileParser()
    regles.parse(reponse.text.splitlines())
    return regles


async def _page(client, politesse, url) -> tuple[int | None, str, str]:
    """(statut HTTP, adresse finale, html) ; statut None si la page ne répond pas."""
    await politesse.attendre(normaliser_domaine(url))
    try:
        reponse = await client.get(url)
    except AdresseInterdite:
        return None, url, ""
    except httpx.HTTPError:
        return None, url, ""
    if "html" not in reponse.headers.get("content-type", "text/html"):
        return reponse.status_code, str(reponse.url), ""
    html = reponse.content[:TAILLE_MAX_PAGE].decode(reponse.encoding or "utf-8", "replace")
    return reponse.status_code, str(reponse.url), html


async def lire_un_site(client, politesse, url: str) -> tuple[str, list[tuple[str, str]], list[tuple[str, int | None]]]:
    """(statut, pages lisibles [(url, html)], toutes les pages demandées [(url, statut HTTP)])."""
    regles = await _robots(client, politesse, url)
    if regles and not regles.can_fetch(NOM_ROBOT, url):
        return INTERDIT, [], []
    statut, finale, html = await _page(client, politesse, url)
    demandees = [(url, statut)]
    if statut is None or raison_refus(finale):
        return MUET, [], demandees
    if page_protegee(html, statut):
        return PROTEGE, [], demandees
    if statut != 200 or not html:
        return MUET, [], demandees
    pages = [(finale, html)]
    hote = urlparse(finale).netloc
    for lien in liens_du_menu(html, finale, PAGES_MAX - 1):
        if regles and not regles.can_fetch(NOM_ROBOT, lien):
            continue
        statut, finale_lien, html_lien = await _page(client, politesse, lien)
        demandees.append((lien, statut))
        if statut == 200 and html_lien and urlparse(finale_lien).netloc == hote and not page_protegee(html_lien):
            pages.append((finale_lien, html_lien))
    return LU, pages, demandees


def _enregistrer(connexion, cab, statut, url, pages, demandees, lecture: Lecture | None, source_tel: str = "site"):
    lu_le = _maintenant()
    for adresse, code in demandees:
        connexion.execute("INSERT OR IGNORE INTO pages_lues VALUES (?, ?, ?, ?)", (cab["siren"], adresse, code, lu_le))
    if lecture is None:
        connexion.execute("INSERT OR IGNORE INTO lectures (siren, statut, url_site, pages, lu_le) VALUES (?, ?, ?, ?, ?)",
                          (cab["siren"], statut, url, len(pages), lu_le))
        connexion.commit()
        return
    connexion.execute(
        """INSERT OR IGNORE INTO lectures (siren, statut, url_site, pages, siren_confirme, presentation,
           presentation_url, taille_equipe, equipe_texte, equipe_url, categorie_site, lu_le)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (cab["siren"], statut, url, len(pages), int(lecture.siren_confirme), lecture.presentation or None,
         lecture.presentation_url or None, lecture.taille_equipe, lecture.equipe_texte or None,
         lecture.equipe_url or None, lecture.categorie_site, lu_le))
    decideurs = {(p.prenom, p.nom) for p in lecture.decideurs}
    for p in lecture.decideurs:
        connexion.execute(
            """INSERT INTO personnes (siren, prenom, nom, titre, decideur, rang, confirme_registre, source_url,
               extrait, lu_le) VALUES (?, ?, ?, ?, 1, ?, ?, ?, ?, ?)""",
            (cab["siren"], p.prenom, p.nom, p.titre, p.rang, int(p.confirme_registre), p.source_url, p.extrait, lu_le))
    codes_postaux = [r[0] for r in connexion.execute(
        "SELECT code_postal FROM etablissements WHERE siren = ?", (cab["siren"],))]
    for numero, type_, source in lecture.telephones:
        # Publié sur le site : il remplace la même ligne venue d'OpenStreetMap.
        connexion.execute(
            """INSERT INTO telephones (siren, numero, type, source_url, lu_le, source, douteux)
               VALUES (?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(siren, numero) DO UPDATE SET type = excluded.type,
                   source_url = excluded.source_url, lu_le = excluded.lu_le, source = excluded.source,
                   douteux = excluded.douteux""",
            (cab["siren"], numero, type_, source, lu_le, source_tel, telephone_douteux(numero, codes_postaux)))
    for e in lecture.emails:
        if e.statut != GENERALE and e.personne not in decideurs:
            continue  # adresse d'un salarié ou sans propriétaire : pas utile, pas gardée
        prenom, nom = e.personne or (None, None)
        connexion.execute("INSERT OR IGNORE INTO emails (siren, adresse, statut, prenom, nom, raison, source_url, lu_le) "
                          "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                          (cab["siren"], e.adresse, e.statut, prenom, nom, e.raison, e.source_url or None, lu_le))
    for s in lecture.signaux:
        connexion.execute("INSERT OR IGNORE INTO signaux VALUES (?, ?, ?, ?, ?, ?)",
                          (cab["siren"], s.signal, s.extrait, s.source, s.source_url or None, lu_le))
    for specialite, source in lecture.specialites:
        connexion.execute("INSERT OR IGNORE INTO specialites VALUES (?, ?, ?, ?)",
                          (cab["siren"], specialite, source, lu_le))
    if lecture.categorie_site and cab["categorie"] == "inconnu":
        connexion.execute(
            "UPDATE cabinets SET categorie = ?, raison_categorie = ? WHERE siren = ? AND categorie = 'inconnu'",
            (lecture.categorie_site, f"confirmé par son site ({url})", cab["siren"]))
    connexion.commit()


def _analyser(connexion, cab, url, pages, aujourdhui=None) -> Lecture:
    dirigeants = [(d["nom"], d["prenoms"]) for d in connexion.execute(
        "SELECT nom, prenoms, qualite FROM dirigeants WHERE siren = ? AND type = 'personne'",
        (cab["siren"],)) if not est_role_de_controle(d["qualite"])]
    return analyser(pages, siren=cab["siren"], nom=cab["nom"], categorie=cab["categorie"],
                    domaine=normaliser_domaine(url), dirigeants=dirigeants,
                    date_creation=cab["date_creation"], aujourdhui=aujourdhui,
                    codes_postaux=[r[0] for r in connexion.execute(
                        "SELECT code_postal FROM etablissements WHERE siren = ?", (cab["siren"],))])


def _compter(ligne: BilanLecture, statut: str, pages, lecture: Lecture | None, reclasse: bool):
    ligne.pages += len(pages)
    if statut == PROTEGE:
        ligne.proteges += 1
    elif statut == INTERDIT:
        ligne.interdits += 1
    elif statut == MUET:
        ligne.muets += 1
    if lecture is None:
        return
    ligne.lus += 1
    ligne.avec_decideur += bool(lecture.decideurs)
    ligne.avec_telephone += bool(lecture.telephones)
    gardes = [e for e in lecture.emails if e.statut == GENERALE or e.personne in {(p.prenom, p.nom) for p in lecture.decideurs}]
    ligne.avec_email += bool(gardes)
    ligne.avec_email_nominatif += any(e.statut != GENERALE for e in gardes)
    ligne.avec_presentation += bool(lecture.presentation)
    ligne.avec_specialites += bool(lecture.specialites)
    ligne.avec_equipe += lecture.taille_equipe is not None
    ligne.siren_confirme += lecture.siren_confirme
    ligne.reclasses += reclasse


async def lire_sites(connexion: sqlite3.Connection, recherche_id: int, *, paralleles: int = PARALLELES,
                     transport_sites: httpx.AsyncBaseTransport | None = None, politesse: Politesse | None = None,
                     aujourdhui: date | None = None) -> Bilan:
    """Lit les sites trouvés des cabinets sélectionnés et enregistre ce qu'ils disent."""
    debut = time.monotonic()
    bilan = Bilan()
    bilan.deja_lus = connexion.execute(
        """SELECT COUNT(*) FROM selections s JOIN lectures l ON l.siren = s.siren
           WHERE s.recherche_id = ?""", (recherche_id,)).fetchone()[0]
    cabinets = _a_lire(connexion, recherche_id)
    politesse = politesse or Politesse()
    verrou_base = asyncio.Lock()
    semaphore = asyncio.Semaphore(paralleles)

    async with client_sites(USER_AGENT, transport_sites) as client:
        async def un_cabinet(cab):
            async with semaphore:
                statut, pages, demandees = await lire_un_site(client, politesse, cab["url"])
            lecture = None
            if statut == LU:
                debut_analyse = time.monotonic()
                lecture = _analyser(connexion, cab, cab["url"], pages, aujourdhui)
                bilan.duree_analyse += time.monotonic() - debut_analyse
            async with verrou_base:
                _enregistrer(connexion, cab, statut, cab["url"], pages, demandees, lecture)
                ligne = bilan.categories[cab["categorie"]]
                ligne.a_lire += 1
                _compter(ligne, statut, pages, lecture,
                         bool(lecture and lecture.categorie_site and cab["categorie"] == "inconnu"))

        await asyncio.gather(*(un_cabinet(c) for c in cabinets))
    bilan.duree = time.monotonic() - debut
    return bilan


@dataclass
class LectureIndiquee:
    statut: str                      # lu, site protégé, robots.txt interdit, ne répond pas
    telephones: int = 0
    emails: int = 0
    decideurs: int = 0
    avertissement: str | None = None  # SIREN d'une autre société affiché sur le site


async def lire_site_indique(connexion: sqlite3.Connection, siren: str, url: str, *,
                            transport_sites: httpx.AsyncBaseTransport | None = None,
                            politesse: Politesse | None = None, aujourdhui: date | None = None) -> LectureIndiquee:
    """Lit le site que le CGP a indiqué pour ce cabinet (mêmes règles de politesse).

    La preuve forte n'est pas exigée : c'est le CGP qui a choisi le site. Mais si le site affiche le
    SIREN d'une autre société, un avertissement est noté et renvoyé. Ce que disait un site lu avant
    pour ce cabinet (décideurs, e-mails, téléphones du site, signaux, spécialités) est remplacé ;
    les numéros des annuaires officiels et d'OpenStreetMap, le suivi et les notes ne sont pas touchés.
    """
    from app.sites.preuve import autre_societe, identite as identite_de
    from app.sites.verification import texte_de_page
    cab = connexion.execute("SELECT siren, nom, categorie, date_creation FROM cabinets WHERE siren = ?",
                            (siren,)).fetchone()
    if cab is None:
        raise KeyError(siren)
    async with client_sites(USER_AGENT, transport_sites) as client:
        try:
            statut, pages, demandees = await lire_un_site(client, politesse or Politesse(), url)
        except AdresseInterdite:
            statut, pages, demandees = MUET, [], []
    lecture = _analyser(connexion, cab, url, pages, aujourdhui) if statut == LU else None
    autre = None
    if pages:
        ident = identite_de(connexion, siren)
        autre = next((a for a in (autre_societe(ident, texte_de_page(h)) for _, h in pages) if a), None)
    avertissement = (f"Attention : ce site affiche le SIREN d'une autre société ({autre}). "
                     "Vérifiez que c'est bien celui du cabinet.") if autre else None

    for table in ("lectures", "pages_lues", "personnes", "emails", "specialites"):
        connexion.execute(f"DELETE FROM {table} WHERE siren = ?", (siren,))
    connexion.execute("DELETE FROM telephones WHERE siren = ? AND source IN ('site', ?)", (siren, SOURCE_INDIQUE))
    connexion.execute("DELETE FROM signaux WHERE siren = ? AND source = 'site'", (siren,))
    connexion.execute("INSERT OR REPLACE INTO sites (siren, statut, url, domaine, source, raison, lu_le) "
                      "VALUES (?, ?, ?, ?, ?, ?, ?)",
                      (siren, "trouvé", url, normaliser_domaine(url), SOURCE_INDIQUE, avertissement or "indiqué par vous", _maintenant()))
    _enregistrer(connexion, cab, statut, url, pages, demandees, lecture, source_tel=SOURCE_INDIQUE)
    if lecture is None:
        return LectureIndiquee(statut, avertissement=avertissement)
    decideurs = {(p.prenom, p.nom) for p in lecture.decideurs}
    return LectureIndiquee(
        statut, telephones=len(lecture.telephones),
        emails=sum(1 for e in lecture.emails if e.statut == GENERALE or e.personne in decideurs),
        decideurs=len(lecture.decideurs), avertissement=avertissement)
