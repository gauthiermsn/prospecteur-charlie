"""Trouver le site web des cabinets sélectionnés d'une recherche.

1. Une requête OpenStreetMap pour toute la zone, puis rapprochement nom + distance.
   Un lieu OSM sans site donne au moins son téléphone (fixe seulement).
2. Si rien de sûr et qu'une clé Serper existe : « nom du cabinet + ville ».
3. Sinon, gratuit : quelques noms de domaine devinés (etude-dupont.fr…), gardés
   seulement si le nom complet du cabinet est sur la page.
4. Chaque site candidat est vérifié : robots.txt, page d'accueil, et une PREUVE FORTE
   que c'est bien le cabinet (SIREN, ou nom + adresse, ou nom + métier : app/sites/preuve.py).
Les cabinets déjà traités ne sont pas refaits. 8 cabinets en parallèle, mais
toujours 1 à 2 s entre deux pages d'un même site.
"""

import asyncio
import sqlite3
import time
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime

import httpx

from app.registre.client import USER_AGENT, ErreurRegistre, Rythme, nouveau_client
from app.lecture.coordonnees import FIXE, telephone_douteux, type_de_numero
from app.sites import domaines, osm, serper
from app.sites.filtres import normaliser_domaine
from app.registre.metiers import est_role_de_controle
from app.sites.reseau import TransportPublic, client_sites
from app.sites.preuve import identite as identite_de
from app.sites.verification import DOUTEUX, TROUVE, Politesse, verifier

PARALLELES = 8
SOURCE_OSM = "OpenStreetMap"
SOURCE_SERPER = "moteur de recherche (Serper)"
SOURCE_DEVINE = "nom de domaine deviné puis vérifié"
NON_TROUVE = "non trouvé"
# Version des règles de recherche des sites. À CHANGER à chaque amélioration : une nouvelle
# recherche réessaie alors les cabinets « non trouvé » cherchés avec des règles plus anciennes
# (trouvés et douteux jamais touchés ; suivi et notes sont dans d'autres tables).
# 2026-12-15 : nom de famille seul pour un entrepreneur individuel (domaines.MODELES_EI).
REGLES_SITES = "2026-12-15"
_PAS_DE_CLE = object()  # valeur par défaut : lire la clé dans le coffre


@dataclass
class BilanSites:
    selectionnes: int = 0
    osm: int = 0
    serper: int = 0
    devines: int = 0
    douteux: int = 0
    non_trouves: int = 0

    @property
    def taux(self) -> float:
        return (self.osm + self.serper + self.devines) / self.selectionnes if self.selectionnes else 0.0


@dataclass
class Bilan:
    categories: dict[str, BilanSites] = field(default_factory=lambda: defaultdict(BilanSites))
    lieux_osm: int = 0
    recherches_serper: int = 0
    telephones_osm: int = 0
    deja_traites: int = 0
    osm_indisponible: bool = False     # Overpass surchargé : un nouvel essai est fait plus tard
    avertissements: list[str] = field(default_factory=list)
    duree: float = 0.0


def _a_traiter(connexion: sqlite3.Connection, recherche_id: int) -> list[sqlite3.Row]:
    return connexion.execute(
        """SELECT c.siren, c.nom, c.categorie, c.nature_juridique, e.latitude, e.longitude, e.commune
           FROM selections s
           JOIN cabinets c ON c.siren = s.siren
           JOIN etablissements e ON e.siren = c.siren
           WHERE s.recherche_id = ? AND c.siren NOT IN (
               SELECT siren FROM sites WHERE statut != ? OR COALESCE(regles, '') >= ?)
           GROUP BY c.siren ORDER BY s.rang""",
        (recherche_id, NON_TROUVE, REGLES_SITES),
    ).fetchall()


def _telephone_osm(connexion, siren, lieu: osm.LieuOSM) -> bool:
    """Le téléphone d'un lieu OSM rapproché. Fixes seulement : un portable n'est gardé
    que s'il est publié sur le site du cabinet (décision de l'étape 4)."""
    if not lieu.telephone or type_de_numero(lieu.telephone) != FIXE:
        return False
    codes_postaux = [r[0] for r in connexion.execute("SELECT code_postal FROM etablissements WHERE siren = ?", (siren,))]
    curseur = connexion.execute(
        "INSERT OR IGNORE INTO telephones (siren, numero, type, source_url, lu_le, source, douteux) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (siren, lieu.telephone, FIXE, lieu.lien, datetime.now().isoformat(timespec="seconds"), SOURCE_OSM,
         telephone_douteux(lieu.telephone, codes_postaux)))
    connexion.commit()
    return curseur.rowcount > 0


def _autres_noms(connexion, siren) -> list[str]:
    """Enseignes, nom commercial et sigle du registre."""
    noms = [r[0] for r in connexion.execute("SELECT nom FROM noms_commerciaux WHERE siren = ?", (siren,))]
    sigle = connexion.execute("SELECT sigle FROM cabinets WHERE siren = ?", (siren,)).fetchone()
    return noms + ([sigle[0]] if sigle and sigle[0] else [])


def _dirigeants(connexion, siren) -> list[tuple[str, str]]:
    """Dirigeants personnes physiques non protégés (pas les rôles de contrôle)."""
    return [(d["nom"], d["prenoms"]) for d in connexion.execute(
        "SELECT nom, prenoms, qualite FROM dirigeants WHERE siren = ? AND type = 'personne' AND protege = 0",
        (siren,)) if d["nom"] and not est_role_de_controle(d["qualite"])]


def _enregistrer(connexion, siren, statut, url, source, raison):
    """Nouvelle ligne ; une ligne existante n'est remplacée que si elle était « non trouvé »
    (nouvel essai après un changement de règles)."""
    connexion.execute(
        """INSERT INTO sites (siren, statut, url, domaine, source, raison, lu_le, regles)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)
           ON CONFLICT(siren) DO UPDATE SET statut = excluded.statut, url = excluded.url,
               domaine = excluded.domaine, source = excluded.source, raison = excluded.raison,
               lu_le = excluded.lu_le, regles = excluded.regles
           WHERE sites.statut = ?""",
        (siren, statut, url, normaliser_domaine(url) if url else None, source, raison,
         datetime.now().isoformat(timespec="seconds"), REGLES_SITES, NON_TROUVE),
    )
    connexion.commit()


async def chercher_sites(connexion: sqlite3.Connection, recherche_id: int, *,
                         cle_serper=_PAS_DE_CLE, paralleles: int = PARALLELES, deviner: bool = True,
                         transport_api: httpx.AsyncBaseTransport | None = None,
                         transport_sites: httpx.AsyncBaseTransport | None = None,
                         politesse: Politesse | None = None, rythme: Rythme | None = None,
                         sommeil=asyncio.sleep) -> Bilan:
    """Cherche et vérifie le site de chaque cabinet sélectionné et pas encore traité."""
    debut = time.monotonic()
    bilan = Bilan()
    if cle_serper is _PAS_DE_CLE:
        cle_serper = serper.lire_cle()
    politesse = politesse or Politesse()
    rythme = rythme or Rythme(5, sommeil=sommeil)

    recherche = connexion.execute(
        "SELECT latitude, longitude, rayon_km, ville FROM recherches WHERE id = ?", (recherche_id,)
    ).fetchone()
    cabinets = _a_traiter(connexion, recherche_id)
    bilan.deja_traites = connexion.execute(
        "SELECT COUNT(*) FROM selections WHERE recherche_id = ? AND siren IN (SELECT siren FROM sites)",
        (recherche_id,)).fetchone()[0] - len(cabinets)
    if not cabinets:
        return bilan

    transport_web = transport_sites or TransportPublic()
    async with nouveau_client(transport_api) as client_api, \
            client_sites(USER_AGENT, transport_web) as client_web:
        # 1. OpenStreetMap : une seule requête pour toute la zone (marge de 1,5 km)
        lieux = []
        try:
            lieux = await osm.lieux_de_la_zone(
                client_api, recherche["latitude"], recherche["longitude"],
                recherche["rayon_km"] + osm.DISTANCE_MAX_KM, sommeil=sommeil)
        except osm.OverpassIndisponible as erreur:
            bilan.osm_indisponible = True
            bilan.avertissements.append(str(erreur))
        bilan.lieux_osm = len(lieux)

        etat_serper = {"cle": cle_serper}
        limite = asyncio.Semaphore(paralleles)

        async def traiter(cab):
            async with limite:
                statut, url, source, raison = await _un_cabinet(cab)
            _enregistrer(connexion, cab["siren"], statut, url, source, raison)
            ligne = bilan.categories[cab["categorie"]]
            ligne.selectionnes += 1
            if statut == TROUVE:
                if source == SOURCE_OSM:
                    ligne.osm += 1
                elif source == SOURCE_DEVINE:
                    ligne.devines += 1
                else:
                    ligne.serper += 1
            elif statut == DOUTEUX:
                ligne.douteux += 1
            else:
                ligne.non_trouves += 1

        async def _un_cabinet(cab):
            ville = cab["commune"] or recherche["ville"]
            identite = identite_de(connexion, cab["siren"])
            douteux = None
            essayes = set()

            lieu = osm.rapprocher(cab["nom"], cab["latitude"], cab["longitude"], lieux)
            site_osm_prouve = False
            if lieu and lieu.url:
                essayes.add(normaliser_domaine(lieu.url))
                verdict = await verifier(client_web, politesse, lieu.url, identite)
                site_osm_prouve = verdict.statut == TROUVE
                if verdict.statut == DOUTEUX:
                    douteux = (verdict.url, SOURCE_OSM, verdict.raison)
            # Téléphone OSM : seulement si le lieu est sûrement le cabinet (site prouvé, ou nom + 300 m)
            if lieu and (site_osm_prouve or osm.lieu_sur(cab["nom"], identite.communes, cab["latitude"],
                                                          cab["longitude"], lieu, cab["categorie"])):
                if _telephone_osm(connexion, cab["siren"], lieu):
                    bilan.telephones_osm += 1
            if site_osm_prouve:
                return TROUVE, verdict.url, SOURCE_OSM, verdict.raison

            if etat_serper["cle"]:
                try:
                    resultats = await serper.chercher(client_api, rythme, etat_serper["cle"], cab["nom"], ville)
                    bilan.recherches_serper += 1
                    serper.compter_recherche(connexion)
                except ErreurRegistre as erreur:
                    if etat_serper["cle"]:
                        bilan.avertissements.append(f"{erreur} Moteur de recherche arrêté pour cette fois.")
                    etat_serper["cle"] = None
                    resultats = []
                url = serper.choisir(cab["nom"], resultats)
                if url and normaliser_domaine(url) not in essayes:
                    verdict = await verifier(client_web, politesse, url, identite)
                    if verdict.statut == TROUVE:
                        return TROUVE, verdict.url, SOURCE_SERPER, verdict.raison
                    if verdict.statut == DOUTEUX and douteux is None:
                        douteux = (verdict.url, SOURCE_SERPER, verdict.raison)

            if deviner:
                for candidat in domaines.candidats(cab["nom"], cab["categorie"], identite.communes,
                                                   autres_noms=_autres_noms(connexion, cab["siren"]),
                                                   dirigeants=_dirigeants(connexion, cab["siren"]),
                                                   entrepreneur_individuel=cab["nature_juridique"] == "1000"):
                    if normaliser_domaine(candidat) in essayes:
                        continue
                    essayes.add(normaliser_domaine(candidat))
                    existe = getattr(transport_web, "nom_existe", None)
                    if existe and not await existe(normaliser_domaine(candidat)):
                        continue   # domaine inexistant : pas de requête web
                    verdict = await verifier(client_web, politesse, candidat, identite, exigeant=True)
                    if verdict.statut == TROUVE:
                        return TROUVE, verdict.url, SOURCE_DEVINE, verdict.raison

            if douteux:
                return (DOUTEUX, *douteux)
            raison = "aucun site sur OpenStreetMap"
            raison += " ni par le moteur de recherche" if cle_serper else " (pas de clé Serper)"
            if deviner:
                raison += ", aucun nom de domaine deviné confirmé"
            return NON_TROUVE, None, None, raison

        await asyncio.gather(*(traiter(cab) for cab in cabinets))

    bilan.duree = time.monotonic() - debut
    return bilan


@dataclass
class BilanReessai:
    lieux_osm: int = 0
    sites: int = 0
    telephones: int = 0
    indisponible: bool = False
    avertissements: list[str] = field(default_factory=list)


async def reessayer_osm(connexion: sqlite3.Connection, recherche_id: int, *,
                        transport_api: httpx.AsyncBaseTransport | None = None,
                        transport_sites: httpx.AsyncBaseTransport | None = None,
                        politesse: Politesse | None = None, sommeil=asyncio.sleep,
                        paralleles: int = PARALLELES) -> BilanReessai:
    """Nouvel essai OpenStreetMap quand la carte était surchargée au premier passage
    (test de Toulouse) : pour les cabinets sans site sûr, un site ou un téléphone trouvé
    maintenant est ajouté. Un site trouvé remplace « non trouvé » ou « douteux »."""
    bilan = BilanReessai()
    politesse = politesse or Politesse()
    recherche = connexion.execute(
        "SELECT latitude, longitude, rayon_km, ville FROM recherches WHERE id = ?", (recherche_id,)).fetchone()
    cabinets = connexion.execute(
        """SELECT c.siren, c.nom, c.categorie, e.latitude, e.longitude, e.commune
           FROM selections s JOIN cabinets c ON c.siren = s.siren
           JOIN etablissements e ON e.siren = c.siren
           LEFT JOIN sites si ON si.siren = c.siren
           WHERE s.recherche_id = ? AND COALESCE(si.statut, '') != ?
           GROUP BY c.siren ORDER BY s.rang""", (recherche_id, TROUVE)).fetchall()
    if not cabinets:
        return bilan
    async with nouveau_client(transport_api) as client_api, \
            client_sites(USER_AGENT, transport_sites) as client_web:
        try:
            lieux = await osm.lieux_de_la_zone(
                client_api, recherche["latitude"], recherche["longitude"],
                recherche["rayon_km"] + osm.DISTANCE_MAX_KM, sommeil=sommeil)
        except osm.OverpassIndisponible as erreur:
            bilan.indisponible = True
            bilan.avertissements.append(str(erreur))
            return bilan
        bilan.lieux_osm = len(lieux)
        limite = asyncio.Semaphore(paralleles)

        async def un(cab):
            lieu = osm.rapprocher(cab["nom"], cab["latitude"], cab["longitude"], lieux)
            if not lieu:
                return
            identite = identite_de(connexion, cab["siren"])
            verdict = None
            if lieu.url:
                async with limite:
                    verdict = await verifier(client_web, politesse, lieu.url, identite)
            prouve = verdict is not None and verdict.statut == TROUVE
            if (prouve or osm.lieu_sur(cab["nom"], identite.communes, cab["latitude"], cab["longitude"], lieu,
                                         cab["categorie"])) \
                    and _telephone_osm(connexion, cab["siren"], lieu):
                bilan.telephones += 1
            if prouve:
                connexion.execute("DELETE FROM sites WHERE siren = ?", (cab["siren"],))
                _enregistrer(connexion, cab["siren"], TROUVE, verdict.url, SOURCE_OSM,
                             verdict.raison + " (second essai OpenStreetMap)")
                bilan.sites += 1

        await asyncio.gather(*(un(cab) for cab in cabinets))
    return bilan
