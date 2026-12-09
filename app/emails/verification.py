"""Étape 5 : vérifier les adresses e-mail des cabinets sélectionnés (Reoon, en option).

Sans clé Reoon, rien n'est envoyé : les adresses restent « publiée »,
« générale » ou « déduite », sans vérification. Avec une clé : chaque adresse
pas encore vérifiée l'est une fois (les déduites d'abord, puis les publiées,
puis les générales) ; le résultat, son détail, le service et la date sont gardés
sur la ligne de l'adresse. Relancer ne revérifie rien.
"""

import asyncio
import sqlite3
import time
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime

import httpx

from app.emails import reoon
from app.lecture.coordonnees import DEVINEE, GENERALE, PUBLIEE
from app.registre.client import ErreurRegistre, Rythme, nouveau_client

PARALLELES = 4
PAR_SECONDE = 2
SERVICE = "Reoon"
_PAS_DE_CLE = object()

ORDRE = {DEVINEE: 0, PUBLIEE: 1, GENERALE: 2}


@dataclass
class BilanVerification:
    a_verifier: int = 0
    verifiees: int = 0
    deja_verifiees: int = 0
    resultats: Counter = field(default_factory=Counter)
    sans_cle: bool = False
    avertissements: list[str] = field(default_factory=list)
    duree: float = 0.0


def fiabilite(statut: str, verification: str | None) -> str:
    """Le libellé à afficher : la vérification si elle a eu lieu, sinon l'origine de l'adresse."""
    if verification in (reoon.VERIFIEE, reoon.RISQUEE, reoon.INVALIDE):
        return verification
    origine = {PUBLIEE: "publiée", GENERALE: "générale", DEVINEE: "déduite"}.get(statut, statut)
    return origine + (" (vérification non concluante)" if verification == reoon.NON_CONCLUANTE else "")


def compter_verification(connexion: sqlite3.Connection) -> None:
    mois = datetime.now().strftime("%Y-%m")
    connexion.execute(
        "INSERT INTO utilisation_reoon VALUES (?, 1) "
        "ON CONFLICT(mois) DO UPDATE SET verifications = verifications + 1", (mois,))
    connexion.commit()


def _a_verifier(connexion, recherche_id):
    lignes = connexion.execute(
        """SELECT e.siren, e.adresse, e.statut FROM emails e
           JOIN selections s ON s.siren = e.siren AND s.recherche_id = ?
           WHERE e.verification IS NULL AND e.statut != ? ORDER BY s.rang""",
        (recherche_id, GENERALE)).fetchall()
    return sorted(lignes, key=lambda l: ORDRE.get(l["statut"], 3))


async def verifier_emails(connexion: sqlite3.Connection, recherche_id: int, *, cle=_PAS_DE_CLE,
                          transport_api: httpx.AsyncBaseTransport | None = None,
                          rythme: Rythme | None = None, sommeil=asyncio.sleep,
                          maximum: int | None = None) -> BilanVerification:
    debut = time.monotonic()
    bilan = BilanVerification()
    if cle is _PAS_DE_CLE:
        cle = reoon.lire_cle()
    bilan.deja_verifiees = connexion.execute(
        """SELECT COUNT(*) FROM emails e JOIN selections s ON s.siren = e.siren AND s.recherche_id = ?
           WHERE e.verification IS NOT NULL""", (recherche_id,)).fetchone()[0]
    lignes = _a_verifier(connexion, recherche_id)
    if maximum is not None:
        lignes = lignes[:maximum]
    bilan.a_verifier = len(lignes)
    if not cle:
        bilan.sans_cle = True
        return bilan
    rythme = rythme or Rythme(PAR_SECONDE, sommeil=sommeil)
    limite = asyncio.Semaphore(PARALLELES)
    arret = {"message": None}

    async with nouveau_client(transport_api) as client:
        async def une(ligne):
            async with limite:
                if arret["message"]:
                    return
                try:
                    verdict = await reoon.verifier(client, rythme, cle, ligne["adresse"])
                except reoon.ReoonArrete as erreur:
                    arret["message"] = str(erreur)
                    return
                except ErreurRegistre as erreur:
                    arret["message"] = f"{erreur} Vérification arrêtée pour cette fois."
                    return
            compter_verification(connexion)
            connexion.execute(
                """UPDATE emails SET verification = ?, verification_detail = ?, verifie_par = ?,
                   verifie_le = ? WHERE siren = ? AND adresse = ?""",
                (verdict.resultat, verdict.detail, SERVICE, datetime.now().isoformat(timespec="seconds"),
                 ligne["siren"], ligne["adresse"]))
            connexion.commit()
            bilan.verifiees += 1
            bilan.resultats[verdict.resultat] += 1

        await asyncio.gather(*(une(l) for l in lignes))
    if arret["message"]:
        bilan.avertissements.append(arret["message"])
    bilan.duree = time.monotonic() - debut
    return bilan
