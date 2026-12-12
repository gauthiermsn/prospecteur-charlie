"""Étape 6 : le cabinet du CGP lui-même — ses spécialités et les cibles proposées.

1. Lecture FACULTATIVE de son site (mêmes règles de politesse que pour les
   cabinets : robots.txt, 6 pages au plus, 1 à 2 s entre pages) ; ses
   spécialités sont repérées par mots-clés, avec l'extrait et la page.
2. Correspondance spécialités → cibles proposées, en deux groupes
   (prescripteurs et clients directs), chacune avec sa raison. Le CGP coche
   ou décoche librement : ce n'est qu'une proposition, sans IA.
"""

import re
from dataclasses import dataclass, field

import httpx

from app.lecture.lecture_sites import LU, lire_un_site
from app.lecture.texte import phrases, retirer_citations, retirer_code, sans_accents
from app.registre import metiers as M
from app.registre.client import USER_AGENT
from app.sites.filtres import normaliser_url
from app.sites.reseau import client_sites
from app.sites.verification import Politesse

# Spécialités du CGP (ordre de l'écran) et leurs mots-clés (texte sans accents, minuscules)
SPECIALITES_CGP = (
    ("Transmission", r"\btransmission\b|\btransmettre\b|\bsuccession\b|\bdonation\b|pacte dutreil|\bcession\b"),
    ("Chefs d'entreprise", r"chefs? d'entreprises?|dirigeants?(?: d'entreprise| de pme)?\b|\bentrepreneurs?\b"
                           r"|\btns\b|travailleurs? non salaries?|\bholding\b|tresorerie d'entreprise"),
    ("Retraite", r"\bretraite\b|\bper\b|plan d'epargne retraite|\bmadelin\b"),
    ("Immobilier", r"\bimmobilier\b|\bscpi\b|\blmnp\b|\bpinel\b|investissement locatif|\bsci\b"),
    ("Professions libérales", r"professions? liberales?|\bmedecins?\b|\bdentistes?\b|\bpharmaciens?\b|\bliberaux\b"),
    ("Expatriés", r"\bexpatrie(?:e|s|es)?\b|\bnon-residents?\b|\bnon residents?\b|\bexpatriation\b"),
    ("Fiscalité", r"\bfiscalite\b|\bdefiscalisation\b|optimisation fiscale|\bifi\b|impot sur le revenu"),
    ("Prévoyance", r"\bprevoyance\b|assurance emprunteur|protection du conjoint|garantie deces"),
)
NOMS_SPECIALITES = tuple(nom for nom, _ in SPECIALITES_CGP)

# Métier visé → libellé à l'écran (clé = clé de app.registre.metiers.METIERS)
LIBELLES_CIBLES = {
    "notaires": "Notaires",
    "experts-comptables": "Experts-comptables",
    "avocats": "Avocats",
    "agents-immobiliers": "Agents immobiliers",
    "courtiers": "Courtiers en crédit",
    "medecins": "Médecins",
    "dentistes": "Dentistes",
    "pharmacies": "Pharmacies",
    "ingenierie": "Bureaux d'ingénierie",
}

# Spécialité du CGP → métiers proposés (prescripteurs ET clients directs)
CORRESPONDANCE = {
    "Transmission": ("notaires", "avocats", "experts-comptables"),
    "Chefs d'entreprise": ("experts-comptables", "avocats", "ingenierie"),
    "Retraite": ("experts-comptables", "medecins", "dentistes", "pharmacies"),
    "Immobilier": ("agents-immobiliers", "courtiers", "notaires"),
    "Professions libérales": ("medecins", "dentistes", "pharmacies", "experts-comptables"),
    "Expatriés": ("avocats", "notaires"),
    "Fiscalité": ("experts-comptables", "avocats"),
    "Prévoyance": ("courtiers", "medecins", "dentistes"),
}
# Sans spécialité connue : les deux prescripteurs les plus courants
PAR_DEFAUT = ("notaires", "experts-comptables")


@dataclass
class SpecialiteTrouvee:
    nom: str
    extrait: str
    source_url: str


@dataclass
class Cible:
    metier: str                 # clé de METIERS
    libelle: str
    groupe: str                 # M.GROUPES : partenaires ou clients à démarcher
    proposee: bool = False
    raisons: list[str] = field(default_factory=list)   # spécialités du CGP qui la proposent
    perso: bool = False         # métier ajouté par le CGP (app/metiers_perso.py)


def libelle_cible(metier: str) -> str:
    if metier in LIBELLES_CIBLES:
        return LIBELLES_CIBLES[metier]
    return M.PERSO[metier].nom if metier in M.PERSO else metier


def groupe_du_metier(metier: str) -> str:
    categorie = M.METIERS[metier][1]
    return M.GROUPES[M.type_cible(categorie)]


def specialites_dans_les_pages(pages: list[tuple[str, str]]) -> list[SpecialiteTrouvee]:
    """Spécialités repérées, dans l'ordre de l'écran, chacune avec la première phrase qui la cite."""
    trouvees: dict[str, SpecialiteTrouvee] = {}
    for url, html in pages:
        for phrase in phrases(retirer_citations(retirer_code(html))):
            simple = sans_accents(phrase).lower()
            for nom, motif in SPECIALITES_CGP:
                if nom not in trouvees and re.search(motif, simple):
                    trouvees[nom] = SpecialiteTrouvee(nom, phrase[:200], url)
    return [trouvees[n] for n in NOMS_SPECIALITES if n in trouvees]


def cibles_proposees(specialites: list[str] | tuple[str, ...],
                     correspondance: dict[str, tuple[str, ...]] | None = None) -> list[Cible]:
    """Toutes les cibles possibles, celles proposées cochées avec leur raison.

    `correspondance` : table spécialité → cibles (par défaut CORRESPONDANCE ; avec les
    spécialités ajoutées par le CGP : specialites_perso.correspondance)."""
    correspondance = CORRESPONDANCE if correspondance is None else correspondance
    cibles = {m: Cible(m, LIBELLES_CIBLES[m], groupe_du_metier(m)) for m in LIBELLES_CIBLES}
    for m in M.PERSO.values():   # métiers ajoutés (chargés par metiers_perso.charger)
        if m.actif:
            cibles[m.cle] = Cible(m.cle, m.nom, M.GROUPES[m.groupe], perso=True)
    for specialite in specialites:
        for metier in correspondance.get(specialite, ()):
            if metier in cibles:
                cibles[metier].proposee = True
                cibles[metier].raisons.append(specialite.lower())
    if not any(c.proposee for c in cibles.values()):
        for metier in PAR_DEFAUT:
            cibles[metier].proposee = True
            cibles[metier].raisons.append("proposition par défaut")
    ordre = {M.GROUPES[M.PRESCRIPTEUR]: 0, M.GROUPES[M.CLIENT_DIRECT]: 1}
    rang = {m: i for i, m in enumerate(cibles)}
    return sorted(cibles.values(), key=lambda c: (ordre[c.groupe], not c.proposee, rang[c.metier]))


@dataclass
class LectureCGP:
    statut: str                         # lu, site protégé, robots.txt interdit, ne répond pas, adresse invalide
    url: str | None
    specialites: list[SpecialiteTrouvee] = field(default_factory=list)
    pages: int = 0


async def lire_site_cgp(url: str, *, transport: httpx.AsyncBaseTransport | None = None,
                        politesse: Politesse | None = None) -> LectureCGP:
    """Lit le site du CGP (facultatif) et en tire ses spécialités."""
    propre = normaliser_url((url or "").strip())
    if not propre or not re.fullmatch(r"https?://[a-z0-9.-]+\.[a-z]{2,}/", propre):
        return LectureCGP("adresse invalide", None)
    async with client_sites(USER_AGENT, transport) as client:
        statut, pages, _ = await lire_un_site(client, politesse or Politesse(), propre)
    if statut != LU:
        return LectureCGP(statut, propre, pages=len(pages))
    return LectureCGP(statut, propre, specialites_dans_les_pages(pages), len(pages))
