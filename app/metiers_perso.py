"""Métiers ajoutés par le CGP (décision de Gauthier, 12/12/2026).

Le CGP tape un mot (vétérinaires, kinés, architectes…) ; on lui propose les activités
officielles correspondantes, lues dans la nomenclature NAF rév. 2 de l'INSEE copiée une fois
dans app/registre/naf2008.json (aucune requête sur internet pendant la saisie). Il choisit
une ou plusieurs activités, donne un nom et dit si ce métier lui envoie des clients
(partenaire) ou devient client (client à démarcher).

Le métier est gardé dans la base (table metiers_perso) pour les prochaines recherches, puis
rangé dans les mêmes tables que les métiers fixes (metiers.enregistrer_perso) : il est cherché
dans le registre et ses sites lus comme les autres.

Jamais de particuliers : les activités des ménages (97, 98) et des organismes
extraterritoriaux (99) ne sont jamais proposées. Une activité déjà couverte par un métier
(fixe ou ajouté) est montrée mais ne peut pas être prise deux fois.
Supprimer un métier le retire des choix ; les cabinets déjà trouvés restent (et gardent
leur métier et leur groupe).
"""

from __future__ import annotations

import json
import re
import sqlite3
import unicodedata
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from app.cgp import LIBELLES_CIBLES
from app.registre import metiers as M

FICHIER_NAF = Path(__file__).parent / "registre" / "naf2008.json"
SOURCE_NAF = "INSEE, nomenclature NAF rév. 2"

# Jamais de particuliers : ménages employeurs ou producteurs (97, 98), extraterritoriaux (99)
DIVISIONS_EXCLUES = ("97", "98", "99")

# Mots courants → activités officielles (le libellé NAF ne les contient pas toujours).
# Codes vérifiés dans naf2008.json (un test le contrôle).
MOTS_COURANTS: dict[str, tuple[str, ...]] = {
    "kine": ("86.90E",), "kinesitherapeute": ("86.90E",), "masseur": ("86.90E",),
    "orthophoniste": ("86.90E",), "orthoptiste": ("86.90E",), "podologue": ("86.90E",),
    "ergotherapeute": ("86.90E",), "psychomotricien": ("86.90E",),
    "infirmier": ("86.90D",), "infirmiere": ("86.90D",), "sage-femme": ("86.90D",), "sages-femmes": ("86.90D",),
    "osteo": ("86.90F",), "osteopathe": ("86.90F",), "psychologue": ("86.90F",), "chiropracteur": ("86.90F",),
    "dieteticien": ("86.90F",), "psychotherapeute": ("86.90F",),
    "laboratoire": ("86.90B",), "biologiste": ("86.90B",), "ambulance": ("86.90A",), "ambulancier": ("86.90A",),
    "veterinaire": ("75.00Z",), "veto": ("75.00Z",),
    "architecte": ("71.11Z",), "geometre": ("71.12A",), "economiste de la construction": ("71.12B",),
    "opticien": ("47.78A",), "audioprothesiste": ("47.74Z",),
    "assureur": ("66.22Z",), "assurance": ("66.22Z",), "agent general": ("66.22Z",),
    "syndic": ("68.32A",), "administrateur de biens": ("68.32A",), "gestion locative": ("68.32A",),
    "marchand de biens": ("68.10Z",), "promoteur": ("41.10A", "41.10B", "41.10C", "41.10D"),
    "consultant": ("70.22Z",), "conseil en gestion": ("70.22Z",),
    "publicite": ("73.11Z",), "agence web": ("62.01Z", "73.11Z"), "informaticien": ("62.01Z", "62.02A"),
    "restaurant": ("56.10A", "56.10C"), "boulanger": ("10.71C",), "boulangerie": ("10.71C",),
    "garage": ("45.20A",), "garagiste": ("45.20A",),
    "plombier": ("43.22A",), "electricien": ("43.21A",), "macon": ("43.99C",), "menuisier": ("43.32A",),
    "coiffeur": ("96.02A",), "fleuriste": ("47.76Z",),
}

PLUS_DE_RESULTATS = 15


class ErreurMetier(ValueError):
    """Message simple, montré tel quel au CGP."""


@lru_cache(maxsize=1)
def activites() -> dict[str, str]:
    """Code NAF → libellé officiel, sans les activités de particuliers."""
    toutes = json.loads(FICHIER_NAF.read_text(encoding="utf-8"))["activites"]
    return {code: libelle for code, libelle in toutes.items() if not code.startswith(DIVISIONS_EXCLUES)}


def _simple(texte: str) -> str:
    texte = unicodedata.normalize("NFKD", texte or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9 -]+", " ", texte).strip()


def _racine(mot: str) -> str:
    """Pluriel simple : kinés → kine, vétérinaires → veterinaire, travaux → travau."""
    mot = _simple(mot)
    return re.sub(r"(?<=\w{3})[sx]$", "", mot)


def _mots(texte: str) -> list[str]:
    return [m for m in re.split(r"[ -]+", _simple(texte)) if m]


# ---------- Qui couvre déjà un code ----------

def _codes_fixes() -> dict[str, str]:
    """Code → libellé de la cible fixe qui le couvre (Avocats, Médecins…)."""
    couverts: dict[str, list[str]] = {}
    for cle, libelle in LIBELLES_CIBLES.items():
        for code in M.FAMILLES[M.METIERS[cle][0]].codes:
            couverts.setdefault(code, []).append(libelle)
    return {code: ", ".join(libelles) for code, libelles in couverts.items()}


def _codes_perso(connexion: sqlite3.Connection, sauf: str | None = None) -> dict[str, tuple[str, bool]]:
    """Code → (nom du métier ajouté, actif). `sauf` : clé d'un métier à ne pas compter."""
    couverts: dict[str, tuple[str, bool]] = {}
    for r in connexion.execute("SELECT nom, codes, supprime_le FROM metiers_perso WHERE cle IS NOT ?", (sauf,)):
        for code in r["codes"].split(","):
            couverts[code] = (r["nom"], r["supprime_le"] is None)
    return couverts


# ---------- Recherche d'activités ----------

def chercher_activites(connexion: sqlite3.Connection, mot: str) -> list[dict]:
    """Activités officielles qui correspondent au mot tapé, les plus sûres d'abord.

    Chaque résultat : code, libellé officiel, `deja` (nom du métier qui le couvre déjà) ou None,
    et `ancien` : nom d'un métier supprimé qui l'avait (on le reprend pour l'ajouter à nouveau)."""
    racine = _racine(mot)
    if len(racine) < 3:
        return []
    naf = activites()
    trouves: list[str] = []
    # 1. Mots courants (kiné, ostéo, véto…)
    for cle, codes in MOTS_COURANTS.items():
        if cle.startswith(racine) or racine.startswith(cle) or (" " in racine and racine in cle):
            trouves += [c for c in codes if c in naf]
    # 2. Libellés officiels : un mot du libellé qui commence comme le mot tapé
    mots_tapes = [_racine(m) for m in _mots(mot) if len(_racine(m)) >= 3]
    for code, libelle in naf.items():
        mots = [_racine(m) for m in _mots(libelle)]
        if mots_tapes and all(any(m.startswith(t) for m in mots) for t in mots_tapes):
            trouves.append(code)
    fixes, perso = _codes_fixes(), _codes_perso(connexion)
    resultats = []
    for code in dict.fromkeys(trouves):
        deja, ancien = fixes.get(code), None
        if deja is None and code in perso:
            nom, actif = perso[code]
            deja, ancien = (nom, None) if actif else (None, nom)
        resultats.append({"code": code, "libelle": naf[code], "deja": deja, "ancien": ancien})
    return resultats[:PLUS_DE_RESULTATS]


# ---------- Ajout, liste, suppression ----------

def _cle(nom: str) -> str:
    return "perso-" + re.sub(r"[^a-z0-9]+", "-", _simple(nom)).strip("-")


def _noms_pris() -> set[str]:
    """Noms simplifiés déjà portés par une cible fixe ou une catégorie du registre."""
    pris = {_simple(v) for v in LIBELLES_CIBLES.values()}
    pris |= {_simple(M.METIERS[c][1]) for c in LIBELLES_CIBLES}
    return pris | {"autre juridique", "inconnu"}


def ajouter(connexion: sqlite3.Connection, nom: str, codes: list[str], groupe: str,
            maintenant: datetime | None = None) -> M.MetierPerso:
    nom = re.sub(r"\s+", " ", (nom or "").strip())
    if not 2 <= len(nom) <= 60:
        raise ErreurMetier("Donnez un nom au métier (2 à 60 caractères).")
    if groupe not in (M.PRESCRIPTEUR, M.CLIENT_DIRECT):
        raise ErreurMetier("Dites s'il vous envoie des clients ou s'il devient client.")
    codes = list(dict.fromkeys(c.strip().upper() for c in codes or [] if c and c.strip()))
    if not codes:
        raise ErreurMetier("Choisissez au moins une activité.")
    naf = activites()
    for code in codes:
        if code[:2] in DIVISIONS_EXCLUES:
            raise ErreurMetier("Cette activité concerne des particuliers : elle ne peut pas être prospectée.")
        if code not in naf:
            raise ErreurMetier(f"Activité inconnue : {code}.")
    cle, simple = _cle(nom), _simple(nom)
    fixes, perso = _codes_fixes(), _codes_perso(connexion, sauf=cle)
    for code in codes:
        if code in fixes:
            raise ErreurMetier(f"L'activité {code} est déjà cherchée avec « {fixes[code]} ».")
        if code in perso:
            autre, actif = perso[code]
            raise ErreurMetier(f"L'activité {code} est déjà dans votre métier « {autre} »"
                               + ("." if actif else " (supprimé) : ajoutez-le à nouveau sous ce nom."))
    if simple in _noms_pris():
        raise ErreurMetier(f"« {nom} » existe déjà dans les cibles.")
    existant = connexion.execute("SELECT * FROM metiers_perso WHERE cle = ?", (cle,)).fetchone()
    if existant and existant["supprime_le"] is None:
        raise ErreurMetier(f"Vous avez déjà un métier « {existant['nom']} ».")
    quand = (maintenant or datetime.now()).isoformat(timespec="seconds")
    if existant:   # métier supprimé puis ajouté à nouveau : même catégorie, les cabinets le retrouvent
        codes_avant = existant["codes"].split(",")
        connexion.execute("UPDATE metiers_perso SET nom = ?, groupe = ?, codes = ?, supprime_le = NULL, cree_le = ? "
                          "WHERE cle = ?", (nom, groupe, ",".join(dict.fromkeys(codes_avant + codes)), quand, cle))
    else:
        connexion.execute(
            "INSERT INTO metiers_perso (cle, nom, categorie, groupe, codes, source, cree_le) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (cle, nom, nom.lower(), groupe, ",".join(codes), SOURCE_NAF, quand))
    connexion.commit()
    charger(connexion)
    return M.PERSO[cle]


def supprimer(connexion: sqlite3.Connection, cle: str, maintenant: datetime | None = None) -> bool:
    quand = (maintenant or datetime.now()).isoformat(timespec="seconds")
    fait = connexion.execute("UPDATE metiers_perso SET supprime_le = ? WHERE cle = ? AND supprime_le IS NULL",
                             (quand, cle)).rowcount
    connexion.commit()
    charger(connexion)
    return bool(fait)


def charger(connexion: sqlite3.Connection) -> list[M.MetierPerso]:
    """Range les métiers ajoutés dans les tables des métiers. Renvoie les actifs."""
    M.oublier_perso()
    naf = activites()
    for r in connexion.execute("SELECT * FROM metiers_perso ORDER BY cree_le, cle"):
        M.enregistrer_perso(M.MetierPerso(r["cle"], r["nom"], r["categorie"], r["groupe"],
                                          tuple(r["codes"].split(",")), r["supprime_le"] is None), naf)
    return [m for m in M.PERSO.values() if m.actif]


def en_dict(m: M.MetierPerso) -> dict:
    naf = activites()
    return {"cle": m.cle, "nom": m.nom, "groupe": m.groupe, "groupe_titre": M.GROUPES[m.groupe],
            "activites": [{"code": c, "libelle": naf.get(c, c)} for c in m.codes]}
