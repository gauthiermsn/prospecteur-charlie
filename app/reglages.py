"""Écran 5 : réglages. Rien d'obligatoire : l'outil marche sans rien régler.

- Clés Serper et Reoon : rangées dans le coffre Windows (app/cles.py), jamais
  dans la base, jamais renvoyées à l'écran (seulement « enregistrée (…a1b2) »).
- Ville et site du cabinet, spécialités : table reglages de la base.
- Dossier de données : retenu dans un petit fichier de configuration
  (%APPDATA%\\ProspecteurCharlie\\config.json), car la base est dans ce dossier.
- Sauvegarde : copie complète et cohérente de la base (sqlite backup), datée.
"""

import json
import os
import sqlite3
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from app import base as B
from app import cles

NOMS_CLES = ("serper", "reoon")
NOM_BASE = B.CHEMIN_PAR_DEFAUT.name


def fichier_config() -> Path:
    """Où est retenu le dossier de données. PROSPECTEUR_CONFIG le remplace (tests)."""
    if os.environ.get("PROSPECTEUR_CONFIG"):
        return Path(os.environ["PROSPECTEUR_CONFIG"])
    racine = Path(os.environ.get("APPDATA") or Path.home())
    return racine / "ProspecteurCharlie" / "config.json"


def dossier_par_defaut() -> Path:
    """donnees/ à côté du programme ; pour le .exe, %LOCALAPPDATA%\\ProspecteurCharlie."""
    if getattr(sys, "frozen", False):
        return Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "ProspecteurCharlie"
    return B.DOSSIER_DONNEES


def _lire_config() -> dict:
    try:
        return json.loads(fichier_config().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def dossier_donnees() -> Path:
    choisi = _lire_config().get("dossier_donnees")
    return Path(choisi) if choisi else dossier_par_defaut()


def chemin_base() -> Path:
    return dossier_donnees() / NOM_BASE


# ---------- Réglages simples (dans la base) ----------

def lire_tout(connexion: sqlite3.Connection) -> dict:
    valeurs = {r["cle"]: r["valeur"] for r in connexion.execute("SELECT cle, valeur FROM reglages")}
    try:
        valeurs["specialites"] = json.loads(valeurs.get("specialites") or "[]")
    except ValueError:
        valeurs["specialites"] = []
    return valeurs


def ecrire(connexion: sqlite3.Connection, cle: str, valeur: str | None) -> None:
    connexion.execute(
        """INSERT INTO reglages VALUES (?, ?, ?)
           ON CONFLICT(cle) DO UPDATE SET valeur = excluded.valeur, modifie_le = excluded.modifie_le""",
        (cle, valeur, datetime.now().isoformat(timespec="seconds")))
    connexion.commit()


PLAFOND_REOON = 100          # adresses vérifiées au plus par recherche (réglable)


def plafond_reoon(connexion: sqlite3.Connection) -> int:
    try:
        return max(0, int(lire_tout(connexion).get("plafond_reoon") or PLAFOND_REOON))
    except ValueError:
        return PLAFOND_REOON


def changer_plafond_reoon(connexion: sqlite3.Connection, valeur) -> int:
    try:
        nombre = int(valeur)
    except (TypeError, ValueError):
        raise ValueError("Indiquez un nombre entier.") from None
    if not 0 <= nombre <= 10000:
        raise ValueError("Indiquez un nombre entre 0 et 10 000.")
    ecrire(connexion, "plafond_reoon", str(nombre))
    return nombre


def _utilisation(connexion, table, colonne) -> int:
    mois = datetime.now().strftime("%Y-%m")
    ligne = connexion.execute(f"SELECT {colonne} FROM {table} WHERE mois = ?", (mois,)).fetchone()
    return ligne[0] if ligne else 0


def etat(connexion: sqlite3.Connection, chemin: Path) -> dict:
    r = lire_tout(connexion)
    taille = chemin.stat().st_size if chemin.exists() else 0
    return {
        "cles": {nom: cles.masquer(cles.lire_cle(nom)) for nom in NOMS_CLES},
        "utilisation": {"serper": _utilisation(connexion, "utilisation_serper", "recherches"),
                        "reoon": _utilisation(connexion, "utilisation_reoon", "verifications")},
        "ville_cabinet": r.get("ville_cabinet") or "",
        "site_cabinet": r.get("site_cabinet") or "",
        "plafond_reoon": plafond_reoon(connexion),
        "dossier": str(chemin.parent),
        "taille_mo": round(taille / 1_000_000, 1),
        "cabinets": connexion.execute("SELECT COUNT(DISTINCT siren) FROM selections").fetchone()[0],
    }


# ---------- Clés ----------

def _verifier_nom(nom: str) -> None:
    if nom not in NOMS_CLES:
        raise ValueError("Clé inconnue.")


def enregistrer_cle(nom: str, valeur: str) -> dict:
    _verifier_nom(nom)
    valeur = (valeur or "").strip()
    if not valeur or len(valeur) > 200 or any(c.isspace() for c in valeur):
        raise ValueError("Cette clé ne semble pas valable : collez-la sans espace.")
    cles.enregistrer_cle(nom, valeur)
    return {"nom": nom, "etat": cles.masquer(valeur)}


def effacer_cle(nom: str) -> dict:
    _verifier_nom(nom)
    cles.effacer_cle(nom)
    return {"nom": nom, "etat": cles.masquer(cles.lire_cle(nom))}


# ---------- Dossier de données et sauvegarde ----------

def _copier_base(source: Path, destination: Path) -> None:
    """Copie cohérente de la base, même si elle est ouverte (API de sauvegarde de SQLite)."""
    depart = sqlite3.connect(source)
    arrivee = sqlite3.connect(destination)
    try:
        depart.backup(arrivee)
    finally:
        arrivee.close()
        depart.close()


def changer_dossier(nouveau: str, chemin_actuel: Path) -> dict:
    """Déplace les données dans un autre dossier (copie ; l'ancien fichier n'est jamais effacé)."""
    dossier = Path((nouveau or "").strip().strip('"'))
    if not str(dossier) or not dossier.is_absolute():
        raise ValueError("Indiquez le chemin complet d'un dossier, par exemple C:\\Users\\vous\\Documents\\Prospecteur.")
    dossier.mkdir(parents=True, exist_ok=True)
    destination = dossier / NOM_BASE
    if destination.resolve() != chemin_actuel.resolve() and not destination.exists() and chemin_actuel.exists():
        _copier_base(chemin_actuel, destination)
    config = _lire_config()
    config["dossier_donnees"] = str(dossier)
    fichier_config().parent.mkdir(parents=True, exist_ok=True)
    fichier_config().write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"dossier": str(dossier), "copie": destination.exists()}


def sauvegarder(chemin: Path) -> dict:
    dossier = chemin.parent / "sauvegardes"
    dossier.mkdir(parents=True, exist_ok=True)
    destination = dossier / f"prospecteur-{datetime.now():%Y-%m-%d-%H%M%S}.sqlite"
    B.ouvrir_base(chemin).close()   # crée la base si elle n'existe pas encore
    _copier_base(chemin, destination)
    return {"fichier": str(destination)}


def ouvrir_dossier(chemin: Path) -> dict:
    """Ouvre le dossier des données dans l'Explorateur Windows."""
    dossier = chemin.parent
    dossier.mkdir(parents=True, exist_ok=True)
    if os.environ.get("PROSPECTEUR_SANS_EXPLORATEUR"):
        return {"dossier": str(dossier), "ouvert": False}
    try:
        if sys.platform == "win32":
            os.startfile(dossier)  # noqa: S606 (dossier local de l'application)
        else:
            subprocess.Popen(["xdg-open" if sys.platform.startswith("linux") else "open", str(dossier)])
    except OSError:
        return {"dossier": str(dossier), "ouvert": False}
    return {"dossier": str(dossier), "ouvert": True}
