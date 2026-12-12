"""Spécialités ajoutées par le CGP (décision de Gauthier, 12/12/2026).

Un nom libre (ex. « Médecins hospitaliers », « Viticulteurs ») et les cibles que le CGP coche
lui-même : cochée sur l'écran 1, la spécialité propose ces cibles, comme les spécialités fixes
de app/cgp.py. Gardée dans la base (table specialites_perso) pour les prochaines recherches,
et supprimable. Elle n'est jamais repérée sur le site du CGP (pas de mots-clés).
"""

from __future__ import annotations

import json
import re
import sqlite3
import unicodedata
from datetime import datetime

from app.cgp import CORRESPONDANCE, LIBELLES_CIBLES, NOMS_SPECIALITES
from app.registre import metiers as M


class ErreurSpecialite(ValueError):
    """Message simple, montré tel quel au CGP."""


def _simple(texte: str) -> str:
    return unicodedata.normalize("NFKD", texte or "").encode("ascii", "ignore").decode().lower().strip()


def _cibles_possibles() -> set[str]:
    """Cibles fixes et métiers ajoutés encore actifs (chargés par metiers_perso.charger)."""
    return set(LIBELLES_CIBLES) | {m.cle for m in M.PERSO.values() if m.actif}


def lister(connexion: sqlite3.Connection) -> list[dict]:
    """Les spécialités ajoutées, avec leurs cibles encore possibles (un métier supprimé disparaît)."""
    possibles = _cibles_possibles()
    return [{"id": r["id"], "nom": r["nom"], "cibles": [c for c in json.loads(r["cibles"]) if c in possibles]}
            for r in connexion.execute("SELECT * FROM specialites_perso ORDER BY cree_le, id")]


def noms(connexion: sqlite3.Connection) -> list[str]:
    return [r["nom"] for r in connexion.execute("SELECT nom FROM specialites_perso ORDER BY cree_le, id")]


def correspondance(connexion: sqlite3.Connection) -> dict[str, tuple[str, ...]]:
    """Table spécialité → cibles proposées : spécialités fixes, puis celles ajoutées."""
    return {**CORRESPONDANCE, **{s["nom"]: tuple(s["cibles"]) for s in lister(connexion)}}


def ajouter(connexion: sqlite3.Connection, nom: str, cibles: list[str],
            maintenant: datetime | None = None) -> dict:
    nom = re.sub(r"\s+", " ", (nom or "").strip())
    if not 2 <= len(nom) <= 40:
        raise ErreurSpecialite("Donnez un nom à la spécialité (2 à 40 caractères).")
    if _simple(nom) in {_simple(n) for n in (*NOMS_SPECIALITES, *noms(connexion))}:
        raise ErreurSpecialite(f"La spécialité « {nom} » existe déjà.")
    possibles = _cibles_possibles()
    cibles = list(dict.fromkeys(c for c in cibles or [] if isinstance(c, str)))
    if not cibles:
        raise ErreurSpecialite("Cochez au moins une cible qui va avec cette spécialité.")
    if any(c not in possibles for c in cibles):
        raise ErreurSpecialite("Cible inconnue.")
    quand = (maintenant or datetime.now()).isoformat(timespec="seconds")
    curseur = connexion.execute("INSERT INTO specialites_perso (nom, cibles, cree_le) VALUES (?, ?, ?)",
                                (nom, json.dumps(cibles), quand))
    connexion.commit()
    return {"id": curseur.lastrowid, "nom": nom, "cibles": cibles}


def supprimer(connexion: sqlite3.Connection, identifiant: int) -> str | None:
    """Supprime la spécialité ; renvoie son nom (None si inconnue)."""
    ligne = connexion.execute("SELECT nom FROM specialites_perso WHERE id = ?", (identifiant,)).fetchone()
    if not ligne:
        return None
    connexion.execute("DELETE FROM specialites_perso WHERE id = ?", (identifiant,))
    connexion.commit()
    return ligne["nom"]
