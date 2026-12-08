"""Métiers prescripteurs, codes NAF et classement des cabinets juridiques.

Sources vérifiées le 8 décembre 2026 :
- Codes NAF 2025 : table de correspondance NAF rév. 2 → NAF 2025 de l'INSEE
  (insee.fr/fr/information/8181066, édition d'octobre 2026). 69.10Z → 69.10Y,
  69.20Z → 69.20Y, 68.31Z → 68.31Y (en partie 68.32H, non retenu), 66.19B → 66.19H.
- Natures juridiques : liste des catégories juridiques de l'INSEE
  (insee.fr/fr/information/2028129, cj_septembre_2022).
- Conventions collectives (IDCC) : code.travail.gouv.fr (ministère du Travail)
  et liste DILA / Légifrance (KALI, mars 2023).
"""

import re
from dataclasses import dataclass

from app.registre.geocodage import simplifier


@dataclass(frozen=True)
class Famille:
    """Un groupe de codes NAF interrogés ensemble (anciens et nouveaux codes)."""
    cle: str
    libelle: str
    codes: tuple[str, ...]


FAMILLES = {
    "juridique": Famille("juridique", "Activités juridiques", ("69.10Z", "69.10Y")),
    "comptable": Famille("comptable", "Activités comptables", ("69.20Z", "69.20Y")),
    "immobilier": Famille("immobilier", "Agences immobilières", ("68.31Z", "68.31Y")),
    "credit": Famille("credit", "Intermédiaires en crédit", ("66.19B", "66.19H")),
}

# Métier choisi par le CGP → famille de codes et catégorie gardée
METIERS = {
    "notaires": ("juridique", "notaire"),
    "avocats": ("juridique", "avocat"),
    "experts-comptables": ("comptable", "expert-comptable"),
    "agents-immobiliers": ("immobilier", "agent immobilier"),
    "courtiers": ("credit", "courtier"),
}

# Catégorie des cabinets d'une famille qui n'a pas besoin d'être triée
CATEGORIE_DIRECTE = {
    "comptable": "expert-comptable",
    "immobilier": "agent immobilier",
    "credit": "courtier",
}

NOTAIRE, AVOCAT, AUTRE, INCONNU = "notaire", "avocat", "autre juridique", "inconnu"

# Natures juridiques (INSEE, niveau III)
NATURES = {
    "6565": (NOTAIRE, "SCP de notaires"),
    "6561": (AVOCAT, "SCP d'avocats"),
    "6562": (AVOCAT, "SCP d'avocats aux conseils"),
    "6563": (AUTRE, "SCP d'avoués d'appel"),
    "6564": (AUTRE, "SCP d'huissiers"),
    "6566": (AUTRE, "SCP de commissaires-priseurs"),
    "6567": (AUTRE, "SCP de greffiers de tribunal de commerce"),
}

# Conventions collectives (IDCC)
IDCC = {
    "2205": (NOTAIRE, "convention du notariat"),
    "3253": (AVOCAT, "convention des salariés des cabinets d'avocats"),
    "1850": (AVOCAT, "convention des cabinets d'avocats (avocats salariés)"),
    "1000": (AVOCAT, "convention des avocats et de leur personnel"),
    "3250": (AUTRE, "convention des commissaires de justice et sociétés de ventes volontaires"),
    "1921": (AUTRE, "convention du personnel des huissiers de justice"),
    "2785": (AUTRE, "convention des sociétés de ventes volontaires et commissaires-priseurs judiciaires"),
    # 3244 : administrateurs et mandataires judiciaires, greffiers des tribunaux de
    # commerce, avocats au Conseil d'État et à la Cour de cassation (Légifrance,
    # convention du 26 janvier 2022, article 1.1). Classée « autre » : ce ne sont
    # pas des avocats en cabinet classique ; un avocat aux Conseils inscrit à
    # l'annuaire du CNB reste repéré comme avocat par la première règle.
    "3244": (AUTRE, "convention des professions réglementées auprès des juridictions"),
    "2706": (AUTRE, "convention des administrateurs et mandataires judiciaires"),
}

# Mots du nom (texte simplifié : minuscules, sans accents)
MOTS_NOM = [
    (NOTAIRE, re.compile(r"\bnotaires?\b|\bnotari(?:al|ale|ales|aux|at)\b")),
    (AVOCAT, re.compile(r"\bavocats?\b|\baarpi\b|\bbarreau\b")),
    (AUTRE, re.compile(
        r"\bhuissiers?\b|\bcommissaires? de justice\b|\bcommissaires?[- ]priseurs?\b"
        r"|\bgreffes?\b|\bgreffiers?\b|\bmandataires? judiciaires?\b"
        r"|\badministrateurs? judiciaires?\b"
    )),
]

MOTS_COURTIER = re.compile(r"courtage|courtier|credit|\bprets?\b|financement")

# Tranches d'effectif salarié (codes INSEE, libellés de l'API Recherche d'entreprises)
TAILLES = {
    "NN": "0 salarié", "00": "0 salarié",
    "01": "1 à 9", "02": "1 à 9", "03": "1 à 9",
    "11": "10 à 49", "12": "10 à 49",
}
ORDRE_TAILLES = ["0 salarié", "1 à 9", "10 à 49", "50 et plus", "inconnue"]


def taille(code: str | None) -> str:
    if not code:
        return "inconnue"
    return TAILLES.get(code, "50 et plus" if code.isdigit() and int(code) >= 21 else "inconnue")


def _idcc_du_cabinet(entreprise: dict) -> list[str]:
    """Toutes les conventions collectives connues : unité légale et établissements."""
    codes = list((entreprise.get("complements") or {}).get("liste_idcc") or [])
    for etab in entreprise.get("matching_etablissements") or []:
        codes += etab.get("liste_idcc") or []
    return sorted({str(c).strip() for c in codes if c})


def _texte_du_nom(entreprise: dict) -> str:
    morceaux = [entreprise.get("nom_complet"), entreprise.get("nom_raison_sociale"), entreprise.get("sigle")]
    for etab in entreprise.get("matching_etablissements") or []:
        morceaux += etab.get("liste_enseignes") or []
        morceaux.append(etab.get("nom_commercial"))
    return simplifier(" ".join(m for m in morceaux if m))


def classer_juridique(entreprise: dict) -> tuple[str, str]:
    """Classe un cabinet du code 69.10 : (catégorie, raison).

    Ordre de fiabilité : annuaire des avocats, nature juridique, convention
    collective, puis le nom.
    """
    if (entreprise.get("complements") or {}).get("est_avocat"):
        return AVOCAT, "inscrit à l'annuaire des avocats (Conseil national des barreaux)"

    nature = str(entreprise.get("nature_juridique") or "")
    if nature in NATURES:
        categorie, libelle = NATURES[nature]
        return categorie, f"{libelle} (nature juridique {nature})"

    trouves = {}
    for code in _idcc_du_cabinet(entreprise):
        if code in IDCC:
            trouves.setdefault(IDCC[code][0], []).append(code)
    if len(trouves) == 1:
        categorie, codes = next(iter(trouves.items()))
        return categorie, f"{IDCC[codes[0]][1]} (IDCC {', '.join(codes)})"

    texte = _texte_du_nom(entreprise)
    par_nom = [categorie for categorie, motif in MOTS_NOM if motif.search(texte)]
    if len(par_nom) == 1:
        return par_nom[0], "nom du cabinet"
    if len(par_nom) > 1 or len(trouves) > 1:
        return INCONNU, "indices contradictoires dans le registre"
    return INCONNU, "aucun indice dans le registre"


def courtier_probable(entreprise: dict) -> bool:
    """Vrai si le nom évoque le courtage en crédit (le code 66.19B est très large)."""
    return bool(MOTS_COURTIER.search(_texte_du_nom(entreprise)))
