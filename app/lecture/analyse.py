"""Ce que disent les pages lues d'un cabinet : sans IA, par mots-clés et règles.

Tout ce qui est retenu garde l'adresse de la page et un extrait recopié
(jamais réécrit). Ce qui n'est pas trouvé reste vide : la fiche affichera
« non publiée ».
"""

import html as html_lib
import re
from dataclasses import dataclass, field
from datetime import date

from app.contexte import annee_creation
from app.lecture import coordonnees as C
from app.lecture.personnes import Personne, confirme_par_le_registre, decideurs, trouver_personnes
from app.lecture.texte import phrases, retirer_citations, retirer_code, sans_accents, texte_visible
from app.registre import metiers as M

PRESENTATION_MAX = 300
ANNEES_INSTALLATION_RECENTE = 3

# ---------- Signaux ----------

# (signal, motif sur le texte sans accents, en minuscules)
SIGNAUX_PRESCRIPTEURS = (
    ("transmission", r"transmission (?:d'entreprise|de (?:votre |l')?entreprise|de patrimoine|du patrimoine|familiale)"
                     r"|transmettre (?:votre|son|leur) (?:entreprise|patrimoine|societe)"),
    ("cession", r"cessions? (?:d'entreprise|de (?:fonds|parts|titres|societe|droits sociaux|clientele)|d'actions)"
                r"|ceder (?:votre|son) (?:entreprise|societe|fonds)"),
    ("succession", r"\bsuccessions?\b|reglement successoral|\bheritage\b"),
    ("donation", r"\bdonations?\b"),
    ("création d'entreprise", r"creation (?:d'entreprise|de (?:votre |la )?(?:societe|entreprise))|creer votre (?:entreprise|societe)"),
    ("patrimoine", r"gestion de patrimoine|\bpatrimoine\b|\bpatrimoni(?:al|ale|aux|ales)\b"),
    ("recrutement", r"\bnous recrutons\b|\brecrute\b|offres? d'emploi|poste a pourvoir|rejoignez(?:-nous| notre equipe)"
                    r"|\brecrutement\b"),
    ("partenaires cités", r"\bnos partenaires\b|en partenariat avec|\bpartenaires? :|\bnotre reseau de partenaires\b"),
)
SIGNAUX_CLIENTS_DIRECTS = (
    ("installation récente", r"nouvelle installation|recemment installee?s?|vient de s'installer|nouvellement installee?s?"
                             r"|s'est installee? (?:en|depuis) 20\d\d|installee?s? depuis 20(?:2[3-9]|3\d)"
                             r"|ouverture (?:du cabinet|de la pharmacie|de l'officine|du bureau)|nouveau cabinet"),
    ("recherche d'associé ou de successeur", r"recherch(?:e|ons) (?:un |une )?(?:associee?|successeur|remplacant)"
                                             r"|cherch(?:e|ons) (?:un |une )?(?:associee?|successeur)"
                                             r"|association (?:proposee|possible|envisagee)|en vue d'une association"),
    ("cession de patientèle ou de clientèle", r"cession (?:de |d'une )?(?:la )?(?:patientele|clientele|cabinet|officine|pharmacie)"
                                              r"|(?:patientele|clientele|cabinet|officine|pharmacie)(?: est)? a (?:ceder|vendre|reprendre)"
                                              r"|reprise (?:du |de la |d'un |d'une )?(?:cabinet|patientele|officine)"),
    ("départ en retraite", r"depart (?:a|en) (?:la )?retraite|prend(?:re)? sa retraite|cessation d'activite"),
    ("création de SEL, SCM ou SELARL", r"(?:creation|constitution|passage en|transformation en)\s+(?:d'une\s+|de la\s+|en\s+)?"
                                       r"(?:selarl|selas|selafa|sel|scm|sisa|spfpl)\b"),
    ("recrutement", r"\bnous recrutons\b|\brecrute\b|offres? d'emploi|poste a pourvoir|\brecrutement\b"),
)
MENTION_CGP = r"conseill(?:er|ere|ers)? en gestion de patrimoine|\bcgp\b|conseil(?:ler)? en investissements? financiers?"
AUCUN_CGP = "aucun conseiller en patrimoine cité"

# ---------- Spécialités par métier ----------

SPECIALITES = {
    "notaire": ("droit de la famille", "immobilier", "droit des affaires", "succession", "donation",
                "divorce", "droit rural", "international", "négociation immobilière", "baux commerciaux",
                "patrimoine", "entreprise"),
    "avocat": ("droit des affaires", "droit des sociétés", "droit fiscal", "droit social", "droit du travail",
               "droit de la famille", "droit pénal", "droit immobilier", "droit de la construction",
               "droit commercial", "propriété intellectuelle", "droit du numérique", "droit public",
               "dommage corporel", "recouvrement", "entreprises en difficulté", "droit bancaire",
               "droit des assurances", "droit patrimonial", "successions"),
    "expert-comptable": ("création d'entreprise", "transmission", "paie", "social", "fiscalité", "audit",
                         "commissariat aux comptes", "conseil en gestion", "juridique", "patrimoine",
                         "professions libérales", "agriculture", "associations", "start-up", "SCI", "LMNP"),
    "agent immobilier": ("vente", "location", "gestion locative", "syndic", "immobilier d'entreprise",
                         "locaux commerciaux", "viager", "immobilier neuf", "estimation", "prestige"),
    "courtier": ("crédit immobilier", "regroupement de crédits", "rachat de crédit", "assurance emprunteur",
                 "prêt professionnel", "financement professionnel"),
    "médecin": ("médecine générale", "pédiatrie", "cardiologie", "dermatologie", "gynécologie", "ophtalmologie",
                "radiologie", "rhumatologie", "psychiatrie", "ORL", "gastro-entérologie", "chirurgie",
                "médecine du sport", "échographie", "angiologie", "endocrinologie", "pneumologie",
                "neurologie", "urologie", "médecine esthétique", "allergologie", "gériatrie"),
    "dentiste": ("orthodontie", "implantologie", "parodontologie", "endodontie", "esthétique dentaire",
                 "blanchiment", "prothèse", "pédodontie", "chirurgie orale"),
    "pharmacie": ("orthopédie", "matériel médical", "homéopathie", "phytothérapie", "aromathérapie",
                  "vaccination", "préparations magistrales", "nutrition", "dermocosmétique",
                  "téléconsultation", "maintien à domicile", "tests de dépistage"),
    "ingénierie": ("structure", "béton armé", "thermique", "fluides", "CVC", "électricité", "VRD",
                   "géotechnique", "acoustique", "environnement", "maîtrise d'œuvre", "BIM",
                   "économie de la construction", "diagnostic", "énergie", "hydraulique", "infrastructures",
                   "industrie"),
}
SPECIALITES["autre juridique"] = SPECIALITES["inconnu"] = SPECIALITES["notaire"] + SPECIALITES["avocat"]

# ---------- Taille de l'équipe ----------

_NOMBRES = {"deux": 2, "trois": 3, "quatre": 4, "cinq": 5, "six": 6, "sept": 7, "huit": 8, "neuf": 9,
            "dix": 10, "onze": 11, "douze": 12, "treize": 13, "quatorze": 14, "quinze": 15, "seize": 16,
            "vingt": 20, "trente": 30, "quarante": 40, "cinquante": 50, "cent": 100}
_PERSONNES = (r"(?:personnes|collaborat(?:eurs|rices)|salariee?s|associee?s|notaires|avocate?s|praticien(?:ne)?s|"
              r"professionnel(?:le)?s|experts?(?:-comptables)?|ingenieure?s|pharmaciens|medecins|dentistes|"
              r"techniciens|juristes|clercs|negociateurs|conseillers|membres)")
_EQUIPE = re.compile(
    rf"(?:equipe|cabinet|etude|office|agence|bureau|pharmacie|officine|structure|societe)"
    rf"(?:\s+\w+){{0,3}}?\s+(?:de|compte|composee de|constituee de|reunit|regroupe|rassemble|forte de|d'environ|"
    rf"compte aujourd'hui|est composee de)\s+(?:plus de\s+|pres de\s+|environ\s+)?"
    rf"(?P<n>\d{{1,4}}|{'|'.join(_NOMBRES)})\s+{_PERSONNES}"
    rf"|(?P<n2>\d{{1,4}}|{'|'.join(_NOMBRES)})\s+{_PERSONNES}\s+(?:a votre (?:service|ecoute)|vous accompagnent|"
    rf"travaillent|composent|forment|au service)")
_EQUIPE_CARTES_MIN = 3

# ---------- Métier confirmé (69.10 « inconnu ») ----------

_NOTAIRE = r"\boffice notarial\b|\betude notariale\b|\bnotaires? associee?s?\b|\bvotre notaire\b|\bchambre des notaires\b"
_AVOCAT = r"\bavocate?s? (?:au barreau|associee?s?|inscrite? au barreau)\b|\bbarreau de\b|\bcabinet d'avocats?\b"


@dataclass
class Signal:
    signal: str
    extrait: str
    source_url: str
    source: str = "site"     # site ou registre


@dataclass
class Lecture:
    personnes: list[Personne] = field(default_factory=list)
    decideurs: list[Personne] = field(default_factory=list)
    telephones: list[tuple[str, str, str]] = field(default_factory=list)   # (numéro, type, page)
    emails: list[C.Email] = field(default_factory=list)
    signaux: list[Signal] = field(default_factory=list)
    specialites: list[tuple[str, str]] = field(default_factory=list)        # (spécialité, page)
    presentation: str = ""
    presentation_url: str = ""
    taille_equipe: int | None = None
    equipe_texte: str = ""
    equipe_url: str = ""
    siren_confirme: bool = False
    categorie_site: str | None = None     # notaire / avocat lu sur le site (pour les 69.10 « inconnu »)


def _extrait(phrase: str, longueur: int = 160) -> str:
    phrase = re.sub(r"\s+", " ", phrase).strip()
    return phrase if len(phrase) <= longueur else phrase[:longueur - 1].rsplit(" ", 1)[0] + "…"


def couper(texte: str, longueur: int = PRESENTATION_MAX) -> str:
    """Au plus `longueur` caractères, coupé sur un mot, « … » compris."""
    texte = re.sub(r"\s+", " ", texte).strip()
    if len(texte) <= longueur:
        return texte
    coupe = texte[:longueur - 1]
    if texte[longueur - 1] != " ":      # on est au milieu d'un mot : on le retire
        coupe = coupe.rsplit(" ", 1)[0]
    return coupe.rstrip(" ,;:") + "…"


def _chercher(motif: str, pages_phrases) -> tuple[str, str] | None:
    regex = re.compile(motif)
    for url, liste in pages_phrases:
        for phrase in liste:
            if regex.search(sans_accents(phrase).lower()):
                return phrase, url
    return None


def signaux(pages_phrases, categorie: str) -> list[Signal]:
    regles = SIGNAUX_CLIENTS_DIRECTS if M.type_cible(categorie) == M.CLIENT_DIRECT else SIGNAUX_PRESCRIPTEURS
    trouves = []
    for nom, motif in regles:
        if (t := _chercher(motif, pages_phrases)):
            trouves.append(Signal(nom, _extrait(t[0]), t[1]))
    if M.type_cible(categorie) == M.PRESCRIPTEUR:
        if (t := _chercher(MENTION_CGP, pages_phrases)):
            trouves.append(Signal("conseiller en patrimoine cité", _extrait(t[0]), t[1]))
        else:
            trouves.append(Signal(AUCUN_CGP, "sur les pages lues", ""))
    return trouves


def specialites(pages_phrases, categorie: str) -> list[tuple[str, str]]:
    trouves = []
    for specialite in SPECIALITES.get(categorie, ()):
        motif = re.escape(sans_accents(specialite).lower()).replace(r"\ ", r"\s+").replace("œ", "oe")
        if (t := _chercher(rf"(?<![a-z]){motif}(?![a-z])", pages_phrases)):
            trouves.append((specialite, t[1]))
    return trouves


def taille_equipe(pages_phrases, personnes: list[Personne]) -> tuple[int | None, str, str]:
    for url, liste in pages_phrases:
        for phrase in liste:
            m = _EQUIPE.search(sans_accents(phrase).lower())
            if m:
                brut = m.group("n") or m.group("n2")
                n = int(brut) if brut.isdigit() else _NOMBRES[brut]
                if 2 <= n <= 5000:
                    return n, _extrait(phrase), url
    if len(personnes) >= _EQUIPE_CARTES_MIN:
        url = personnes[0].source_url
        return len(personnes), f"{len(personnes)} personnes nommées sur le site", url
    return None, "", ""


_HORS_PRESENTATION = re.compile(
    r"(?i)cookie|javascript|copyright|©|tous droits|mentions l[ée]gales|newsletter|cliquez|menu|"
    r"prendre rendez-vous|rendez-vous en ligne|lundi|mardi|horaires")


def _paragraphes(html: str) -> list[str]:
    sortie = []
    for brut in re.findall(r"(?is)<p\b[^>]*>(.*?)</p>", retirer_citations(retirer_code(html))):
        texte = re.sub(r"\s+", " ", html_lib.unescape(re.sub(r"(?s)<[^>]+>", " ", brut))).strip()
        if len(texte) >= 80 and not _HORS_PRESENTATION.search(texte):
            sortie.append(texte)
    return sortie


def presentation(pages: list[tuple[str, str]]) -> tuple[str, str]:
    """Premier vrai paragraphe : page « le cabinet / qui sommes-nous » d'abord, puis l'accueil,
    puis la description de la page d'accueil. Recopié, 300 caractères au plus."""
    def priorite(i_page):
        i, (url, _) = i_page
        chemin = sans_accents(url.lower())
        return (0 if re.search(r"cabinet|etude|office|qui-sommes|presentation|a-propos|equipe|agence|pharmacie|"
                               r"officine|societe", chemin.split("/", 3)[-1]) else 1, i)
    for _, (url, html) in sorted(enumerate(pages), key=priorite):
        paragraphes = _paragraphes(html)
        if paragraphes:
            return couper(paragraphes[0]), url
    for url, html in pages[:1]:
        m = re.search(r"""(?is)<meta\s+[^>]*name=["']description["'][^>]*content=["']([^"']{60,})["']""", html)
        if m:
            return couper(html_lib.unescape(m.group(1))), url
    return "", ""


def siren_sur_le_site(siren: str, pages: list[tuple[str, str]]) -> bool:
    # Le SIREN seul ou en tête du SIRET (14 chiffres), avec ou sans espaces
    motif = re.compile(r"(?<!\d)" + r"[\s. ]?".join(siren) + r"(?:[\s. ]?\d{5})?(?!\d)")
    return any(motif.search(texte_visible(html)) for _, html in pages)


def categorie_lue(pages_phrases) -> str | None:
    texte = sans_accents(" ".join(" ".join(liste) for _, liste in pages_phrases)).lower()
    notaire, avocat = len(re.findall(_NOTAIRE, texte)), len(re.findall(_AVOCAT, texte))
    if notaire and not avocat:
        return M.NOTAIRE
    if avocat and not notaire:
        return M.AVOCAT
    return None


def analyser(pages: list[tuple[str, str]], *, siren: str, nom: str, categorie: str, domaine: str,
             dirigeants: list[tuple[str | None, str | None]] = (), date_creation: str | None = None,
             aujourdhui: date | None = None, codes_postaux=()) -> Lecture:
    """Tout ce que les pages (url, html) disent du cabinet. Fonction pure : aucun accès réseau."""
    lecture = Lecture()
    pages_phrases = [(url, phrases(retirer_citations(html))) for url, html in pages]

    lecture.personnes = trouver_personnes(pages, domaine, nom)
    lecture.decideurs = decideurs(lecture.personnes)

    for url, html in pages:
        autres_agences = C.numeros_d_autres_agences(html, codes_postaux)
        for numero in C.telephones_de_la_page(html):
            if numero in autres_agences:
                continue
            if numero not in [t[0] for t in lecture.telephones]:
                lecture.telephones.append((numero, C.type_de_numero(numero), url))

    # Seulement les adresses du domaine du site (ou d'une messagerie connue) : test de Toulouse.
    adresses = [(a, url) for url, html in pages for a in C.emails_de_la_page(html)
                if C.email_du_cabinet(a, domaine)]
    noms = [(p.prenom, p.nom) for p in lecture.personnes]
    lecture.emails = C.classer_emails(adresses, noms, [(p.prenom, p.nom) for p in lecture.decideurs])

    lecture.signaux = signaux(pages_phrases, categorie)
    annee = annee_creation(date_creation)
    aujourdhui = aujourdhui or date.today()
    if M.type_cible(categorie) == M.CLIENT_DIRECT and annee and aujourdhui.year - annee <= ANNEES_INSTALLATION_RECENTE \
            and not any(s.signal == "installation récente" for s in lecture.signaux):
        lecture.signaux.insert(0, Signal("installation récente", f"créé en {annee} (registre)", "", "registre"))

    lecture.specialites = specialites(pages_phrases, categorie)
    lecture.taille_equipe, lecture.equipe_texte, lecture.equipe_url = taille_equipe(pages_phrases, lecture.personnes)
    lecture.presentation, lecture.presentation_url = presentation(pages)
    lecture.siren_confirme = siren_sur_le_site(siren, pages)
    if categorie == M.INCONNU:
        lecture.categorie_site = categorie_lue(pages_phrases)
    for p in lecture.decideurs:
        p.confirme_registre = confirme_par_le_registre(p, list(dirigeants))
    return lecture
