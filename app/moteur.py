"""Étape 7 : la recherche complète, en arrière-plan, étape par étape.

1. Lister les cabinets (registre) puis sélectionner les 150 premiers.
2. Trouver les sites (OpenStreetMap, Serper si clé, domaine deviné).
3. Lire les sites (politesse : 1 à 2 s entre pages, 6 pages au plus).
4. Vérifier les e-mails (Reoon, seulement si clé).
5. Préparer les fiches (liens LinkedIn si clé Serper ; la fiche elle-même est
   construite à l'affichage, à partir de la base).

La recherche tourne dans un fil à part, avec sa propre connexion à la base :
l'écran reste utilisable et les premiers résultats s'affichent dès l'étape 1.
« Arrêter » annule proprement : ce qui est déjà enregistré reste.
L'avancement est lu dans la base (ce qui est fait est compté), pas deviné.
"""

import asyncio
import json
import sqlite3
import threading
import traceback
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import httpx

from app import metiers_perso
from app.base import ouvrir_base
from app.emails import reoon
from app.emails.verification import verifier_emails
from app.lecture.lecture_sites import lire_sites
from app.registre.client import ErreurRegistre
from app.registre.recherche import lancer_recherche
from app.selection import TAILLE_LOT, selectionner
from app.sites import serper
from app.sites.linkedin import chercher_linkedin
from app.journal import OSM_INDISPONIBLE, noter, pour_le_cgp
from app.officiel.en_ligne import charger as charger_officiel, charger_departements
from app.officiel.rattachement import BilanRattachement, a_chercher_dans_le_departement, cabinets_concernes, rattacher
from app.registre.autres_societes import chercher_autres_societes
from app.sites.recherche_sites import chercher_sites, reessayer_osm
from app.sites.verification import Politesse

A_VENIR, EN_COURS, FAITE, SAUTEE, ERREUR = "à venir", "en cours", "faite", "sautée", "erreur"
EN_MARCHE, TERMINEE, ARRETEE, ECHOUEE = "en marche", "terminée", "arrêtée", "échouée"

ETAPES = (
    ("lister", "Lister les cabinets", "Registre officiel de l'État"),
    ("sites", "Trouver les sites", "Carte libre (OpenStreetMap), moteur de recherche si clé, adresse devinée"),
    ("lire", "Lire les sites", "Personnes, téléphones, e-mails, signaux"),
    ("verifier", "Vérifier les e-mails", "Reoon, si vous avez une clé"),
    ("fiches", "Préparer les fiches", "Contexte de chaque cabinet, liens LinkedIn si clé Serper"),
)


@dataclass
class Dependances:
    """Ce que la recherche utilise pour parler au monde : remplaçable dans les tests."""
    transport_api: httpx.AsyncBaseTransport | None = None
    transport_sites: httpx.AsyncBaseTransport | None = None
    politesse: Politesse | None = None
    rythme_api: object | None = None
    sommeil: object | None = None
    cle_serper: object = "coffre"      # "coffre" = lire la clé dans le coffre Windows
    cle_reoon: object = "coffre"
    linkedin_auto: bool = False       # recherche automatique des liens LinkedIn (désactivée, décision du 9/12/2026)
    officiel_auto: bool = True        # interroger en ligne les annuaires officiels (santé, FINESS, avocats)
    autres_societes: bool = True      # autres sociétés des dirigeants (registre, lot B)
    transport_officiel: httpx.AsyncBaseTransport | None = None

    def serper(self):
        return serper.lire_cle() if self.cle_serper == "coffre" else self.cle_serper

    def reoon(self):
        return reoon.lire_cle() if self.cle_reoon == "coffre" else self.cle_reoon


@dataclass
class Etape:
    cle: str
    titre: str
    detail: str
    etat: str = A_VENIR
    message: str = ""


@dataclass
class Travail:
    """Une recherche lancée depuis l'écran 1."""
    numero: int
    ville: str
    rayon_km: int
    metiers: list[str]
    afficher_refus: bool = False
    taille_lot: int = TAILLE_LOT
    recherche_id: int | None = None
    etat: str = EN_MARCHE
    etapes: list[Etape] = field(default_factory=lambda: [Etape(*e) for e in ETAPES])
    avertissements: list[str] = field(default_factory=list)   # bruts (journal) ; filtrés à l'affichage
    osm_retabli: bool = False
    listes: int = 0                    # cabinets listés au registre, en direct
    codes: tuple[int, int] = (0, 0)    # codes NAF faits / total (barre de l'étape « Lister »)
    chemin_base: str | None = None
    erreur: str = ""
    lancee_le: str = field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))
    _boucle: asyncio.AbstractEventLoop | None = field(default=None, repr=False)
    _tache: asyncio.Task | None = field(default=None, repr=False)
    _fil: threading.Thread | None = field(default=None, repr=False)
    _arret_demande: bool = False

    def etape(self, cle: str) -> Etape:
        return next(e for e in self.etapes if e.cle == cle)

    def arreter(self) -> None:
        self._arret_demande = True
        if self._boucle and self._tache and not self._tache.done():
            self._boucle.call_soon_threadsafe(self._tache.cancel)

    def attendre(self, delai: float | None = None) -> None:
        if self._fil:
            self._fil.join(delai)


class Moteur:
    """Les recherches lancées pendant que l'application est ouverte."""

    def __init__(self):
        self.travaux: dict[int, Travail] = {}
        self._verrou = threading.Lock()

    def lancer(self, chemin_base: Path, ville: str, rayon_km: int, metiers: list[str], *,
               afficher_refus: bool = False, dependances: Dependances | None = None,
               recherche_id: int | None = None, taille_lot: int = TAILLE_LOT) -> Travail:
        """Démarre une recherche en arrière-plan (ou « 150 de plus » si recherche_id est donné)."""
        with self._verrou:
            numero = max(self.travaux, default=0) + 1
            travail = Travail(numero, ville, rayon_km, list(metiers), afficher_refus, taille_lot, recherche_id)
            travail.chemin_base = str(chemin_base)
            self.travaux[numero] = travail
        dependances = dependances or Dependances()
        travail._fil = threading.Thread(target=self._executer, args=(travail, Path(chemin_base), dependances),
                                        daemon=True, name=f"recherche-{numero}")
        travail._fil.start()
        return travail

    def en_cours(self) -> Travail | None:
        return next((t for t in reversed(self.travaux.values()) if t.etat == EN_MARCHE), None)

    def _executer(self, travail: Travail, chemin_base: Path, dependances: Dependances) -> None:
        boucle = asyncio.new_event_loop()
        travail._boucle = boucle
        connexion = ouvrir_base(chemin_base)
        metiers_perso.charger(connexion)   # métiers ajoutés par le CGP
        try:
            travail._tache = boucle.create_task(_derouler(travail, connexion, dependances))
            if travail._arret_demande:
                travail._tache.cancel()
            boucle.run_until_complete(travail._tache)
            travail.etat = TERMINEE
        except asyncio.CancelledError:
            travail.etat = ARRETEE
            for etape in travail.etapes:
                if etape.etat in (EN_COURS, A_VENIR):
                    etape.etat, etape.message = SAUTEE, "arrêtée à votre demande"
        except (ErreurRegistre, ValueError) as erreur:
            travail.etat, travail.erreur = ECHOUEE, str(erreur)
            _marquer_erreur(travail)
        except Exception:  # erreur inattendue : on garde la trace, l'appli continue
            travail.etat = ECHOUEE
            travail.erreur = "Erreur inattendue pendant la recherche. Ce qui a été trouvé est gardé."
            travail.avertissements.append(traceback.format_exc(limit=3))
            _marquer_erreur(travail)
        finally:
            noter(chemin_base, [f"recherche {travail.numero} ({travail.ville}) : {a}"
                                for a in travail.avertissements])
            connexion.close()
            boucle.close()


async def _sources_officielles(travail: "Travail", connexion: sqlite3.Connection, dep: "Dependances",
                               etape: "Etape") -> BilanRattachement:
    """Annuaire Santé, FINESS (Atlasanté), avocats (CNB) : interrogés EN LIGNE pour les seuls
    codes postaux des cabinets choisis, puis rattachés (lien sûr seulement). Aucun fichier
    complet n'est téléchargé ; seules les informations rattachées sont gardées."""
    if not dep.officiel_auto:
        return BilanRattachement()
    cabinets = cabinets_concernes(connexion, travail.recherche_id, None)
    if not cabinets:
        return BilanRattachement()
    etape.message = "annuaires officiels en ligne"
    chargement = await charger_officiel(cabinets, transport=dep.transport_officiel, rythme=dep.rythme_api)
    travail.avertissements += chargement.avertissements
    try:
        etape.message = "rattachement des annuaires officiels"
        bilan = rattacher(connexion, chargement.connexion, travail.recherche_id)
        # Médecins ou dentistes absents de leur code postal : tout leur département, si besoin
        demandes, sirens = a_chercher_dans_le_departement(connexion, bilan)
        if demandes:
            etape.message = "annuaire santé du département"
            await charger_departements(chargement, demandes, transport=dep.transport_officiel, rythme=dep.rythme_api)
            travail.avertissements += [a for a in chargement.avertissements if a not in travail.avertissements]
            second = rattacher(connexion, chargement.connexion, sirens=sirens)
            bilan.rattaches += second.rattaches
            bilan.telephones += second.telephones
            bilan.professionnels += second.professionnels
            bilan.par_source.update(second.par_source)
            bilan.par_methode.update(second.par_methode)
            bilan.echecs = {s: r for s, r in {**bilan.echecs, **second.echecs}.items()
                            if s in second.echecs or s not in sirens}
        return bilan
    finally:
        chargement.connexion.close()


def sites_trouves(connexion: sqlite3.Connection, recherche_id: int) -> int:
    return connexion.execute(
        "SELECT COUNT(*) FROM selections s JOIN sites t ON t.siren = s.siren "
        "WHERE s.recherche_id = ? AND t.statut = 'trouvé'", (recherche_id,)).fetchone()[0]


def messages_pour_le_cgp(travail: "Travail") -> list[str]:
    """Ce que le CGP voit : traduit, sans le technique ; rien sur OSM s'il est revenu."""
    montres = pour_le_cgp(travail.avertissements)
    return [m for m in montres if not (travail.osm_retabli and m == OSM_INDISPONIBLE)]


def _marquer_erreur(travail: Travail) -> None:
    for etape in travail.etapes:
        if etape.etat == EN_COURS:
            etape.etat, etape.message = ERREUR, travail.erreur
        elif etape.etat == A_VENIR:
            etape.etat = SAUTEE


async def _derouler(travail: Travail, connexion: sqlite3.Connection, dep: Dependances) -> None:
    options_api = {"transport_api": dep.transport_api}
    if dep.sommeil:
        options_api["sommeil"] = dep.sommeil

    # 1. Lister + sélectionner
    etape = travail.etape("lister")
    etape.etat = EN_COURS
    if travail.recherche_id is None:
        def progres(trouves, faits, total):
            travail.listes, travail.codes = trouves, (faits, total)

        bilan = await lancer_recherche(connexion, travail.ville, travail.rayon_km, travail.metiers,
                                       transport=dep.transport_api, rythme=dep.rythme_api, progres=progres)
        travail.recherche_id = bilan.recherche_id
        travail.avertissements += bilan.avertissements
        trouves = bilan.nb_trouves
    else:
        trouves = connexion.execute("SELECT COUNT(*) FROM recherche_cabinets WHERE recherche_id = ?",
                                    (travail.recherche_id,)).fetchone()[0]
    lot = selectionner(connexion, travail.recherche_id, travail.metiers, taille_lot=travail.taille_lot,
                       afficher_refus=travail.afficher_refus)
    etape.etat, etape.message = FAITE, f"{trouves} au registre, {len(lot)} retenus"
    connexion.execute("UPDATE recherches SET avertissements = ? WHERE id = ?",
                      (json.dumps(pour_le_cgp(travail.avertissements), ensure_ascii=False), travail.recherche_id))
    connexion.commit()

    # 2. Sites
    etape = travail.etape("sites")
    etape.etat = EN_COURS
    sites = await chercher_sites(connexion, travail.recherche_id, cle_serper=dep.serper(),
                                 transport_sites=dep.transport_sites, politesse=dep.politesse,
                                 rythme=dep.rythme_api, **options_api)
    travail.avertissements += sites.avertissements
    trouves = sum(c.osm + c.serper + c.devines for c in sites.categories.values())
    etape.etat, etape.message = FAITE, f"{trouves} sites trouvés"

    # 3. Lecture
    etape = travail.etape("lire")
    etape.etat = EN_COURS
    lecture = await lire_sites(connexion, travail.recherche_id, transport_sites=dep.transport_sites,
                               politesse=dep.politesse)
    lus = sum(c.lus for c in lecture.categories.values())
    proteges = sum(c.proteges for c in lecture.categories.values())
    etape.etat = FAITE
    etape.message = f"{lus} sites lus" + (f", {proteges} protégés (laissés de côté)" if proteges else "")

    # 3 bis. OpenStreetMap était surchargé : nouvel essai avant d'abandonner (lot B)
    if sites.osm_indisponible:
        etape = travail.etape("sites")
        etape.etat, etape.message = EN_COURS, "nouvel essai de la carte OpenStreetMap"
        reessai = await reessayer_osm(connexion, travail.recherche_id, transport_api=dep.transport_api,
                                      transport_sites=dep.transport_sites, politesse=dep.politesse,
                                      **({"sommeil": dep.sommeil} if dep.sommeil else {}))
        travail.avertissements += reessai.avertissements
        if not reessai.indisponible:
            travail.osm_retabli = True
            await lire_sites(connexion, travail.recherche_id, transport_sites=dep.transport_sites,
                             politesse=dep.politesse)
        etape.etat = FAITE
        etape.message = (f"{sites_trouves(connexion, travail.recherche_id)} trouvés"
                         + (f" (dont {reessai.sites} au second essai)" if reessai.sites else ""))

    # 4. Vérification des e-mails
    etape = travail.etape("verifier")
    cle_reoon = dep.reoon()
    if not cle_reoon:
        etape.etat, etape.message = SAUTEE, "pas de clé Reoon : adresses non vérifiées"
    else:
        etape.etat = EN_COURS
        from app.reglages import plafond_reoon
        verif = await verifier_emails(connexion, travail.recherche_id, cle=cle_reoon,
                                      transport_api=dep.transport_api, rythme=dep.rythme_api,
                                      maximum=plafond_reoon(connexion))
        travail.avertissements += verif.avertissements
        etape.etat, etape.message = FAITE, f"{verif.verifiees} adresses vérifiées"

    # 5. Fiches (+ liens LinkedIn seulement si activé ET clé Serper ; désactivé par défaut)
    etape = travail.etape("fiches")
    etape.etat = EN_COURS
    officiels = await _sources_officielles(travail, connexion, dep, etape)
    if dep.autres_societes:
        etape.message = "autres sociétés des dirigeants"
        autres = await chercher_autres_societes(connexion, travail.recherche_id, transport=dep.transport_api,
                                                rythme=dep.rythme_api)
        travail.avertissements += autres.avertissements
    cle_serper = dep.serper() if dep.linkedin_auto else None
    liens = 0
    if cle_serper:
        bilan_liens = await chercher_linkedin(connexion, travail.recherche_id, cle_serper,
                                              transport_api=dep.transport_api, rythme=dep.rythme_api)
        travail.avertissements += bilan_liens.avertissements
        liens = bilan_liens.trouves
    nombre = connexion.execute("SELECT COUNT(*) FROM selections WHERE recherche_id = ?",
                               (travail.recherche_id,)).fetchone()[0]
    etape.etat = FAITE
    etape.message = (f"{nombre} fiches prêtes" + (f", {liens} liens LinkedIn" if cle_serper else "")
                     + (f", {officiels.telephones} numéros des annuaires officiels" if officiels.telephones else ""))
    connexion.execute("UPDATE recherches SET terminee_le = ?, avertissements = ? WHERE id = ?",
                      (datetime.now().isoformat(timespec="seconds"),
                       json.dumps(messages_pour_le_cgp(travail), ensure_ascii=False), travail.recherche_id))
    connexion.commit()


def avancement(connexion: sqlite3.Connection, travail: Travail) -> dict:
    """État lisible par l'écran 2 : chaque étape avec son compte réel, et un pourcentage."""
    rid = travail.recherche_id
    comptes = {"selectionnes": 0, "sites_traites": 0, "sites_trouves": 0, "lus": 0, "a_lire": 0,
               "emails": 0, "emails_verifies": 0}
    if rid is not None:
        def nb(sql):
            return connexion.execute(sql, (rid,)).fetchone()[0]
        comptes["selectionnes"] = nb("SELECT COUNT(*) FROM selections WHERE recherche_id = ?")
        comptes["sites_traites"] = nb("SELECT COUNT(*) FROM selections s JOIN sites t ON t.siren = s.siren "
                                      "WHERE s.recherche_id = ?")
        comptes["sites_trouves"] = nb("SELECT COUNT(*) FROM selections s JOIN sites t ON t.siren = s.siren "
                                      "WHERE s.recherche_id = ? AND t.statut = 'trouvé'")
        comptes["lus"] = nb("SELECT COUNT(*) FROM selections s JOIN lectures l ON l.siren = s.siren "
                            "WHERE s.recherche_id = ?")
        comptes["emails"] = nb("SELECT COUNT(*) FROM selections s JOIN emails e ON e.siren = s.siren "
                               "WHERE s.recherche_id = ?")
        comptes["emails_verifies"] = nb("SELECT COUNT(*) FROM selections s JOIN emails e ON e.siren = s.siren "
                                        "WHERE s.recherche_id = ? AND e.verification IS NOT NULL")
    c = comptes
    poids = {"lister": 10, "sites": 35, "lire": 40, "verifier": 10, "fiches": 5}
    fait = 0.0
    for etape in travail.etapes:
        if etape.etat in (FAITE, SAUTEE):
            fait += poids[etape.cle]
        elif etape.etat == EN_COURS:
            part = {"lister": travail.codes,
                    "sites": (c["sites_traites"], c["selectionnes"]),
                    "lire": (c["lus"], c["sites_trouves"]),
                    "verifier": (c["emails_verifies"], c["emails"])}.get(etape.cle)
            if part and part[1]:
                fait += poids[etape.cle] * min(1.0, part[0] / part[1])
    en_direct = {
        "lister": f"{travail.listes:,} cabinets trouvés".replace(",", " "),
        "sites": f"{c['sites_traites']} sur {c['selectionnes']}",
        "lire": f"{c['lus']} sur {c['sites_trouves']}",
        "verifier": f"{c['emails_verifies']} sur {c['emails']}",
    }
    return {
        "numero": travail.numero, "etat": travail.etat, "recherche_id": rid,
        "ville": travail.ville, "rayon_km": travail.rayon_km, "metiers": travail.metiers,
        "pourcentage": 100 if travail.etat == TERMINEE else int(fait),
        "etapes": [{"cle": e.cle, "titre": e.titre, "detail": e.detail, "etat": e.etat,
                    "compte": e.message or (en_direct.get(e.cle, "") if e.etat == EN_COURS else e.etat)}
                   for e in travail.etapes],
        "comptes": comptes,
        "avertissements": messages_pour_le_cgp(travail),
        "erreur": travail.erreur,
        "premiers_resultats": comptes["selectionnes"] > 0,
    }
