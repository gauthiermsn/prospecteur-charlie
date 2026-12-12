"""Métiers ciblés (prescripteurs et clients directs), codes NAF, classement des cabinets juridiques.

Sources vérifiées le 8 décembre 2026 :
- Codes NAF 2025 : table de correspondance NAF rév. 2 → NAF 2025 de l'INSEE
  (insee.fr/fr/information/8181066, édition d'octobre 2026). 69.10Z → 69.10Y,
  69.20Z → 69.20Y, 68.31Z → 68.31Y (en partie 68.32H, non retenu), 66.19B → 66.19H.
- Clients directs (vérifiés le 8 décembre 2026 auprès de l'API, une requête par
  code) : 86.21Z, 86.22A/B/C, 86.23Z, 47.73Z, 71.12B acceptés. Leurs équivalents
  NAF 2025, lus dans le champ activite_principale_naf25 de l'API : 86.21Y,
  86.22Y, 86.23Y, 47.73Y, 71.12Y (encore refusés en recherche, comme les autres).
  Attention : 71.12Y regroupera aussi les géomètres (71.12A) quand l'API passera
  au NAF 2025.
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
    "medecins": Famille("medecins", "Médecins",
                        ("86.21Z", "86.22A", "86.22B", "86.22C", "86.21Y", "86.22Y")),
    "dentaire": Famille("dentaire", "Dentistes", ("86.23Z", "86.23Y")),
    "pharmacie": Famille("pharmacie", "Pharmacies", ("47.73Z", "47.73Y")),
    "ingenierie": Famille("ingenierie", "Ingénierie, études techniques", ("71.12B", "71.12Y")),
}

# Ce que fait l'entreprise, d'après son code NAF (nomenclature INSEE)
LIBELLES_NAF = {
    "69.10Z": "activités juridiques", "69.10Y": "activités juridiques",
    "69.20Z": "activités comptables", "69.20Y": "activités comptables",
    "68.31Z": "agence immobilière", "68.31Y": "agence immobilière",
    "66.19B": "intermédiaire en crédit et services financiers",
    "66.19H": "intermédiaire en crédit et services financiers",
    "86.21Z": "médecine générale", "86.21Y": "médecine générale",
    "86.22A": "radiodiagnostic et radiothérapie", "86.22B": "chirurgie",
    "86.22C": "médecine spécialisée", "86.22Y": "médecine spécialisée",
    "86.23Z": "chirurgie dentaire", "86.23Y": "chirurgie dentaire",
    "47.73Z": "pharmacie d'officine", "47.73Y": "pharmacie d'officine",
    "71.12B": "ingénierie, études techniques", "71.12Y": "ingénierie, études techniques",
}

# Métier choisi par le CGP → famille de codes et catégorie gardée
METIERS = {
    "notaires": ("juridique", "notaire"),
    "avocats": ("juridique", "avocat"),
    "experts-comptables": ("comptable", "expert-comptable"),
    "agents-immobiliers": ("immobilier", "agent immobilier"),
    "courtiers": ("credit", "courtier"),
    "medecins": ("medecins", "médecin"),
    "dentistes": ("dentaire", "dentiste"),
    "pharmacies": ("pharmacie", "pharmacie"),
    "ingenierie": ("ingenierie", "ingénierie"),
}

# Deux sortes de cibles : ceux qui recommandent le CGP, et ceux qui peuvent devenir ses clients.
# Toujours des professionnels, jamais des particuliers.
PRESCRIPTEUR, CLIENT_DIRECT = "prescripteur", "client direct"
# Libellés affichés (décision de Gauthier, 12/12/2026), en un seul endroit : écrans, filtres, export.
GROUPES = {
    PRESCRIPTEUR: "Partenaires qui vous envoient des clients",
    CLIENT_DIRECT: "Clients à démarcher",
}
GROUPES_COURTS = {PRESCRIPTEUR: "Partenaire", CLIENT_DIRECT: "Client à démarcher"}
EXPLICATIONS = {
    PRESCRIPTEUR: "Ils conseillent vos futurs clients et peuvent vous les recommander : notaires, experts-comptables…",
    CLIENT_DIRECT: "Des professionnels que vous contactez directement pour leur propre patrimoine.",
}
CLIENTS_DIRECTS = frozenset({"médecin", "dentiste", "pharmacie", "ingénierie"})


def type_cible(categorie: str) -> str:
    return CLIENT_DIRECT if categorie in CLIENTS_DIRECTS or categorie in _CLIENTS_PERSO else PRESCRIPTEUR


# ---------- Métiers ajoutés par le CGP (12/12/2026, app/metiers_perso.py) ----------
# Rangés dans les mêmes tables que les métiers fixes : registre, sélection, sites et fiches
# les traitent sans cas particulier. Un métier supprimé reste connu (actif=False) pour que
# les cabinets déjà trouvés gardent leur métier et leur groupe.

@dataclass
class MetierPerso:
    cle: str
    nom: str
    categorie: str
    groupe: str          # PRESCRIPTEUR ou CLIENT_DIRECT
    codes: tuple[str, ...]
    actif: bool = True


PERSO: dict[str, MetierPerso] = {}
_CLIENTS_PERSO: set[str] = set()


def enregistrer_perso(m: MetierPerso, libelles_naf: dict[str, str] | None = None) -> None:
    PERSO[m.cle] = m
    FAMILLES[m.cle] = Famille(m.cle, m.nom, m.codes)
    METIERS[m.cle] = (m.cle, m.categorie)
    CATEGORIE_DIRECTE[m.cle] = m.categorie
    if m.groupe == CLIENT_DIRECT:
        _CLIENTS_PERSO.add(m.categorie)
    for code in m.codes:
        if code not in LIBELLES_NAF and libelles_naf and code in libelles_naf:
            libelle = libelles_naf[code]
            LIBELLES_NAF[code] = libelle[:1].lower() + libelle[1:]


def oublier_perso() -> None:
    for cle in list(PERSO):
        FAMILLES.pop(cle, None)
        METIERS.pop(cle, None)
        CATEGORIE_DIRECTE.pop(cle, None)
    PERSO.clear()
    _CLIENTS_PERSO.clear()

# Catégorie des cabinets d'une famille qui n'a pas besoin d'être triée
CATEGORIE_DIRECTE = {
    "comptable": "expert-comptable",
    "immobilier": "agent immobilier",
    "credit": "courtier",
    "medecins": "médecin",
    "dentaire": "dentiste",
    "pharmacie": "pharmacie",
    "ingenierie": "ingénierie",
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

# Libellés exacts des tranches INSEE (pour la fiche de contexte). NN = non publiée.
TRANCHES = {
    "00": "0 salarié", "01": "1 ou 2 salariés", "02": "3 à 5 salariés", "03": "6 à 9 salariés",
    "11": "10 à 19 salariés", "12": "20 à 49 salariés", "21": "50 à 99 salariés",
    "22": "100 à 199 salariés", "31": "200 à 249 salariés", "32": "250 à 499 salariés",
    "41": "500 à 999 salariés", "42": "1 000 à 1 999 salariés", "51": "2 000 à 4 999 salariés",
    "52": "5 000 à 9 999 salariés", "53": "10 000 salariés et plus",
}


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


# ---------- Rôles de contrôle : pas des dirigeants (2e test de Toulouse) ----------
# Le registre liste aussi les commissaires aux comptes, contrôleurs, liquidateurs et
# membres du conseil de surveillance. Ce ne sont pas des décideurs du cabinet : ils ne
# sont ni affichés, ni cherchés ailleurs. Une qualité mixte (« Gérant, Liquidateur »)
# garde la personne : elle dirige aussi.
_CONTROLE = re.compile(r"commissaire aux comptes|controleur des comptes|controleur de gestion|liquidateur"
                       r"|membre du conseil de surveillance|censeur|commissaire a la fusion|commissaire aux apports")


def est_role_de_controle(qualite: str | None) -> bool:
    if not qualite:
        return False
    roles = [r.strip() for r in re.split(r",| et (?=[a-z])", simplifier(qualite)) if r.strip()]
    return bool(roles) and all(_CONTROLE.search(r) for r in roles)
