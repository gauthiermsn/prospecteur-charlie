"""Vérification d'une adresse e-mail par Reoon (option : seulement si le CGP a une clé).

Adapté de Sellbird (sellbird/integrations/email_finder.py : verify_reoon,
_status_from_verdict, _redact). Modifié le 8 décembre 2026 : verdicts en
français, client poli du Prospecteur (débit limité, reprises), arrêt propre si la
clé est refusée ou les crédits épuisés.

Reoon ne prend la clé que dans l'adresse de la requête : la bibliothèque httpx
est donc tenue au niveau WARNING (elle n'écrit pas les adresses appelées) et
aucun message ne contient la clé.
"""

import logging
from dataclasses import dataclass

import httpx

from app import cles
from app.registre.client import ErreurRegistre, Rythme, obtenir

URL_REOON = "https://emailverifier.reoon.com/api/v1/verify"
NOM_CLE = "reoon"
NOM_SERVICE = "Le service de vérification (Reoon)"

VERIFIEE = "vérifiée"
RISQUEE = "risquée"            # le serveur accepte toutes les adresses : impossible de trancher
INVALIDE = "invalide"
NON_CONCLUANTE = "non concluante"

logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)


class ReoonArrete(ErreurRegistre):
    """Clé refusée ou crédits épuisés : inutile de continuer."""


@dataclass
class Verdict:
    resultat: str      # vérifiée, risquée, invalide, non concluante
    detail: str        # ce que Reoon a répondu, en français


DETAILS = {
    "safe": "boîte aux lettres confirmée",
    "valid": "boîte aux lettres confirmée",
    "invalid": "adresse inexistante",
    "disabled": "boîte désactivée",
    "disposable": "adresse jetable",
    "spamtrap": "piège à spam",
    "catch_all": "le serveur accepte toutes les adresses",
    "inbox_full": "boîte pleine",
    "role_account": "adresse de service",
    "unknown": "le serveur n'a pas répondu clairement",
}


def lire_cle() -> str | None:
    return cles.lire_cle(NOM_CLE)


def traduire(donnees: dict) -> Verdict:
    """Réponse Reoon (mode power) → notre verdict. Même logique que Sellbird."""
    statut = str(donnees.get("status") or "").lower()
    detail = DETAILS.get(statut, f"réponse « {statut or 'vide'} »")
    if statut == "role_account":
        statut = "valid" if donnees.get("is_deliverable") is True else "unknown"
    if donnees.get("is_catch_all") or statut == "catch_all":
        return Verdict(RISQUEE, DETAILS["catch_all"])
    if statut in ("valid", "safe"):
        return Verdict(VERIFIEE, detail)
    if statut in ("invalid", "disabled", "disposable", "spamtrap"):
        return Verdict(INVALIDE, detail)
    return Verdict(NON_CONCLUANTE, detail)


def _sans_cle(texte: str, cle: str) -> str:
    return texte.replace(cle, "***") if cle else texte


async def verifier(client: httpx.AsyncClient, rythme: Rythme, cle: str, adresse: str) -> Verdict:
    """Vérifie une adresse. Lève ReoonArrete (clé refusée, crédits épuisés) ou ErreurRegistre."""
    try:
        reponse = await obtenir(client, rythme, URL_REOON,
                                {"email": adresse, "key": cle, "mode": "power"}, NOM_SERVICE)
    except ErreurRegistre as erreur:
        raise ErreurRegistre(_sans_cle(str(erreur), cle)) from None
    if reponse.status_code in (401, 403):
        raise ReoonArrete("La clé Reoon est refusée : vérifiez-la dans les réglages.")
    if reponse.status_code == 402:
        raise ReoonArrete("Plus de crédits Reoon : vérification arrêtée pour cette fois.")
    try:
        donnees = reponse.json()
    except ValueError:
        donnees = None
    if reponse.status_code != 200 or not isinstance(donnees, dict):
        message = str((donnees or {}).get("reason") or (donnees or {}).get("message") or "") \
            if isinstance(donnees, dict) else ""
        if "credit" in message.lower() or "quota" in message.lower() or "limit" in message.lower():
            raise ReoonArrete("Plus de crédits Reoon : vérification arrêtée pour cette fois.")
        return Verdict(NON_CONCLUANTE, f"Reoon a répondu par une erreur {reponse.status_code}")
    if str(donnees.get("status", "")).lower() == "error":
        raison = str(donnees.get("reason") or "")
        if any(m in raison.lower() for m in ("credit", "quota", "limit")):
            raise ReoonArrete("Plus de crédits Reoon : vérification arrêtée pour cette fois.")
        if any(m in raison.lower() for m in ("key", "api")):
            raise ReoonArrete("La clé Reoon est refusée : vérifiez-la dans les réglages.")
        return Verdict(NON_CONCLUANTE, "Reoon n'a pas pu vérifier cette adresse")
    return traduire(donnees)
