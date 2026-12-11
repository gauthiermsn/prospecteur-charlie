"""Les personnes nommées sur le site d'un cabinet, et les 2 décideurs.

Adapté de Sellbird (sellbird/collectors/people.py : split_person_name,
people_from_lines, people_from_schema, people_from_prose, find_people,
menu_links ; sellbird/collectors/profile.py : detect_people,
_reads_like_title). Modifié le 8 décembre 2026 pour la France et les métiers
visés : civilités Me / Maître / Dr / Docteur, noms de famille en majuscules
(« Claire DUPONT »), titres français (notaire associée, avocat collaborateur,
pharmacien titulaire…), « notaire honoraire » = ancien, rang des décideurs,
liens du menu (l'étude, le cabinet, mentions légales, recrutement).

Prudence d'abord : un titre de rubrique n'est pas une personne, un client cité
dans un témoignage non plus, ni un associé parti ou décédé.
"""

import html as html_lib
import json
import re
from datetime import date
from dataclasses import dataclass
from urllib.parse import unquote, urljoin, urlparse

from app.lecture.texte import lignes, nfc, phrases, retirer_citations, retirer_code, sans_accents

MAX_DECIDEURS = 2
RANG_DECIDEUR = 80

# ---------- Ce qu'est un nom ----------

# Mots ordinaires des titres de rubriques et menus : un seul suffit à dire « ce n'est pas un nom ».
MOTS_COMMUNS = frozenset("""
a an and or the of for to in on at by with from our your team meet welcome about contact home
notre nos votre vos nous vous leur leurs et ou avec pour par chez dans qui que sur sans
accueil equipe equipes propos contactez contacter rejoindre rejoignez decouvrir decouvrez voir
lire plus savoir demande bienvenue merci histoire mission missions valeurs carriere carrieres
emploi emplois actualite actualites nouvelles politique confidentialite mentions legales legal
cookies plan site acces horaires rendez vous prendre ligne cabinet cabinets etude etudes office
notarial notariale notaires notaire avocat avocats avocate barreau droit droits expertise
expertises competence competences domaine domaines intervention honoraires tarifs service
services conseil conseils accompagnement famille entreprise entreprises particuliers
professionnels professionnel immobilier immobiliere patrimoine succession successions donation
donations divorce fiscalite fiscal social comptable comptables comptabilite audit gestion paie
juridique creation transmission cession agence agences pharmacie officine sante dentaire
medical medicale medecin medecins docteur generaliste centre clinique ingenierie bureau
structure thermique projets projet references realisations associe associes associee associees
collaborateur collaborateurs collaboratrice gerant gerante president presidente fondateur
fondatrice directeur directrice responsable assistante assistant secretaire secretariat clerc
clercs juriste juristes stagiaire titulaire adjoint adjointe ingenieur ingenieure technicien
chef informations telephone fax email adresse rue avenue boulevard place qui sommes
international nationale national general generale specialiste specialistes
""".split())
_PARTICULES = frozenset("de du des la le d' van von".split())
_CIVILITE = re.compile(
    r"^(?:Ma[iî]tre|Me|Docteure?|Dre?\.?|Pr\.?|Professeur|M\.|Mme\.?|Mlle\.?|Monsieur|Madame)\s+", re.I)
_SUFFIXE_NOM_COMMUN = re.compile(r"(tion|tions|sion|sions|ment|ments|ique|iques|isme)$")


def _mot_ok(mot: str) -> bool:
    bas = sans_accents(mot.strip(".,'’")).lower()
    return bool(bas) and bas not in MOTS_COMMUNS and not _SUFFIXE_NOM_COMMUN.search(bas)


def _nom_en_capitales(mot: str) -> bool:
    lettres = sans_accents(mot)
    return bool(re.fullmatch(r"[A-Z]{2,}(?:[-'’][A-Z]{2,})*", lettres))


def _joli(mot: str) -> str:
    """« DUPONT-MARTIN » → « Dupont-Martin », « BÉLANGER » → « Bélanger »."""
    return re.sub(r"[^\W\d_]+", lambda m: m.group(0).capitalize(), mot.lower())


def decouper_nom(texte: str) -> tuple[str, str] | None:
    """(prénom, nom) pour un vrai nom de personne, sinon None.

    « Me Claire DUPONT » → (« Claire », « Dupont ») ; « Dr Jean-François Bélanger »
    → (« Jean-François », « Bélanger ») ; « Notre Équipe » → None.
    """
    texte = html_lib.unescape(texte or "").replace("\xa0", " ")
    texte = re.sub(r"\s+", " ", texte).strip(" ,.-|–—:")
    texte = _CIVILITE.sub("", texte)
    texte = nfc(texte)
    mots = texte.split()
    if not 2 <= len(mots) <= 5 or len(texte) > 45 or re.search(r"[\d@]", texte):
        return None
    plie = sans_accents(texte).split()
    if not re.fullmatch(r"[A-Z][a-z]+(?:-[A-Z][a-z]+)*", plie[0]) or not _mot_ok(plie[0]):
        return None
    reste = plie[1:]
    # Nom de famille : les mots en capitales s'il y en a (« Claire DUPONT »), sinon le dernier mot
    capitales = [i for i, m in enumerate(reste) if _nom_en_capitales(m)]
    if capitales:
        debut = capitales[0]
        if capitales != list(range(debut, len(reste))):
            return None
    else:
        debut = len(reste) - 1
        if not re.fullmatch(r"[A-Z][a-z]+(?:[-'’][A-Z]?[a-z]+)*", reste[-1]) or len(reste[-1]) < 2:
            return None
    while debut > 0 and reste[debut - 1].lower() in _PARTICULES:
        debut -= 1
    for m in reste[:debut]:  # prénoms suivants
        if not (re.fullmatch(r"[A-Z][a-z]+(?:-[A-Z][a-z]+)*|[A-Z]\.", m) and (len(m) <= 2 or _mot_ok(m))):
            return None
    for m in reste[debut:]:
        if m.lower() not in _PARTICULES and not _mot_ok(m):
            return None
    nom = " ".join(_joli(m) if _nom_en_capitales(sans_accents(m)) else m for m in mots[1 + debut:])
    return mots[0], nom


def est_un_nom(texte: str) -> bool:
    return decouper_nom(texte) is not None


# ---------- Titres et rang ----------

_ROLE = re.compile(
    r"\b(?:notaires?|avocate?s?|expert[- ]comptable|experte[- ]comptable|commissaire aux comptes|"
    r"co-?gerante?|gerante?|presidente?|fondat(?:eur|rice)|co-?fondat(?:eur|rice)|direct(?:eur|rice)|"
    r"associee?s?|titulaire|docteure?|dre?|medecin|chirurgien(?:ne)?[- ]dentiste|dentiste|orthodontiste|"
    r"pharmacien(?:ne)?|ingenieure?|collaborat(?:eur|rice)|clerc|juriste|assistante?|secretaire|"
    r"comptable|negociat(?:eur|rice)|conseill(?:er|ere)|courtier|courtiere|mandataire|responsable|"
    r"chef de (?:mission|projet|groupe)|office manager|formaliste|stagiaire|chargee? d'affaires|"
    r"agent immobilier|gestionnaire|veterinaire|kinesitherapeute|pdg|economiste|dessinat(?:eur|rice)|"
    r"projeteur|projeteuse|technicien(?:ne)?)\b", re.I)
_ANCIEN = re.compile(
    r"(?i)\b(?:ancien(?:ne)?s?|honoraires?|retraitee?s?|emerite|defunte?|feue?|in memoriam|en memoire)\b"
    r"|\b(?:19|20)\d{2}\s*[-–—]\s*(?:19|20)\d{2}\b")
_SUBORDONNE = re.compile(
    r"(?i)\b(?:adjointe?s?|assistante?s?|salariee?s?|collaborat(?:eur|rice)s?|stagiaires?|junior|"
    r"clercs?|secretaires?|memorialiste|alternante?|apprentie?|eleves?|etudiante?s?|en formation|"
    r"interne|externe|remplacante?s?|futur(?:e)?)\b")
_DIRIGEANT = re.compile(
    r"(?i)\b(?:titulaire|co-?gerante?|gerante?|presidente?|co-?fondat(?:eur|rice)|fondat(?:eur|rice)|pdg|"
    r"direct(?:eur|rice) generale?|dirigeante?)\b")
_ASSOCIE = re.compile(r"(?i)\bassociee?s?\b(?!\s+(?:a|aux|au)\b)")
_PRATICIEN = re.compile(
    r"(?i)\b(?:notaire|avocate?|expert[e]?[- ]comptable|commissaire aux comptes|docteure?|dre?|medecin|"
    r"chirurgien(?:ne)?[- ]dentiste|dentiste|orthodontiste|pharmacien(?:ne)?|veterinaire)\b")
_CONNECTEURS = frozenset("de du des la le les et en au aux a d l".split())


def rang(titre: str) -> int:
    """Plus c'est haut, plus la personne décide. -1 : ancien ou honoraire (à écarter)."""
    t = sans_accents(titre or "").lower()
    if not t:
        return 0
    if _ANCIEN.search(t):
        return -1
    if _SUBORDONNE.search(t):
        return 10
    if _DIRIGEANT.search(t):
        return 100
    if _ASSOCIE.search(t):
        return 95
    if _PRATICIEN.search(t):
        return 80
    if re.search(r"\b(?:direct(?:eur|rice)|responsable|chef)\b", t):
        return 40
    return 10


def est_un_titre(texte: str) -> bool:
    """Un titre est court et contient un métier ; une phrase non."""
    texte = (texte or "").strip()
    mots = texte.split()
    if not mots or len(mots) > 8 or texte.endswith((".", "!", "?")):
        return False
    plie = sans_accents(texte).lower()
    if _PAS_UN_TITRE.search(plie):
        return False
    minuscules = [m for m in plie.split()[1:] if m not in _CONNECTEURS and not re.match(r"^[ld]['’]", m)]
    return len(minuscules) <= 5 and bool(_ROLE.search(plie))


# Une adresse (« 2 Av. du Président… ») ou une phrase (« La pharmacien réalise des tests »)
# n'est pas un titre (test de Nantes, 11/12/2026).
_PAS_UN_TITRE = re.compile(
    r"\d|\b(?:av|avenue|rue|boulevard|bd|place|chemin|allee|quai|route|impasse|cours|square|"
    r"zac|zone|technopole|parc|bp|cedex)\b\.?"
    r"|\b(?:realise|realisent|propose|proposent|accompagne|accompagnent|effectue|effectuent|assure|"
    r"assurent|permet|peut|peuvent|vous|nous|est|sont|offre|offrent)\b")


def _mots_structure(domaine: str, nom_cabinet: str) -> set[str]:
    etiquette = re.sub(r"^www\.", "", (domaine or "").lower()).split(".")[0]
    mots = set(re.findall(r"[a-z0-9]{3,}", sans_accents(f"{etiquette} {nom_cabinet}").lower()))
    return mots | {etiquette}


def titre_autre_structure(titre: str, domaine: str, nom_cabinet: str) -> bool:
    """« Gérante chez Quillnest », « Présidente de l'association X » : quelqu'un d'ailleurs."""
    m = re.search(r"(?i)\b(?:chez|@|de la societe|de l'entreprise|de la start-?up|du groupe|de l'association)"
                  r"\s+(.+)$|,\s*([A-Z][\w&'’ -]{2,})$", sans_accents(titre or ""))
    if not m:
        return False
    structure = (m.group(1) or m.group(2) or "").lower()
    mots = set(re.findall(r"[a-z0-9]{3,}", structure))
    return not (mots & _mots_structure(domaine, nom_cabinet))


# ---------- Une personne ----------

@dataclass
class Personne:
    prenom: str
    nom: str
    titre: str
    source_url: str
    extrait: str
    origine: str          # carte, schema, phrase
    rang: int = 0
    confirme_registre: bool = False

    @property
    def nom_complet(self) -> str:
        return f"{self.prenom} {self.nom}"

    @property
    def decideur(self) -> bool:
        return self.rang >= RANG_DECIDEUR

    @property
    def cle(self) -> tuple[str, str]:
        return sans_accents(self.prenom).lower(), sans_accents(self.nom.split()[-1]).lower()


def _personne(nom_decoupe, titre, url, extrait, origine) -> Personne:
    titre = re.sub(r"\s+", " ", titre).strip(" ,;:-–—|")[:80]
    return Personne(nom_decoupe[0], nom_decoupe[1], titre, url, extrait[:200], origine, rang(titre))


# ---------- Cartes : un nom, puis son titre ----------

_LIGNE_CITATION = re.compile(r"^\s*[\"“‘'«]|[\"”’»]\s*$|[★⭐]")
_SEPARE = re.compile(r"^(?P<nom>(?:[^,|–—\-]|(?<=\w)-(?=\w)){4,50}?)\s*(?:,|\||–|—|\s-\s|:)\s*(?P<titre>.{2,80})$")
_TITRE_AVANT = re.compile(r"^(?P<titre>[^:]{3,60}?)\s*:\s*(?P<nom>.{4,50})$")


def depuis_les_lignes(html: str, url: str, domaine: str = "", nom_cabinet: str = "") -> list[Personne]:
    """« Claire DUPONT » puis « Notaire associée » ; « Claire Dupont, notaire associée » ;
    « Pharmacien titulaire : Luc Bernard »."""
    tout = lignes(retirer_citations(html))
    trouves, vus = [], set()
    for i, ligne in enumerate(tout):
        precedente = tout[i - 1] if i else ""
        if _LIGNE_CITATION.search(precedente) or re.match(r"^[—–-]\s*\S", ligne):
            continue
        candidats = []
        nom = decouper_nom(ligne)
        suivante = tout[i + 1] if i + 1 < len(tout) else ""
        if nom and est_un_titre(suivante):
            candidats.append((nom, suivante, ligne))
        if not candidats:
            m = _SEPARE.match(ligne)
            if m and (nom2 := decouper_nom(m.group("nom"))) and est_un_titre(m.group("titre")):
                candidats.append((nom2, m.group("titre"), ligne))
        if not candidats:
            m = _TITRE_AVANT.match(ligne)
            if m and (nom3 := decouper_nom(m.group("nom"))) and est_un_titre(m.group("titre")):
                candidats.append((nom3, m.group("titre"), ligne))
        for nom_d, titre, brut in candidats:
            cle = (sans_accents(nom_d[0]).lower(), sans_accents(nom_d[1]).lower())
            if cle in vus or titre_autre_structure(titre, domaine, nom_cabinet):
                continue
            vus.add(cle)
            trouves.append(_personne(nom_d, titre, url, f"{brut} — {titre}" if brut != titre else brut, "carte"))
    return trouves


# ---------- schema.org ----------

_CLES_ORGANISATION = (("founder", "Fondateur"), ("founders", "Fondateur"), ("employee", ""),
                      ("employees", ""), ("member", ""), ("members", ""), ("owner", "Gérant"))


def _blocs_json(html: str) -> list:
    sortie = []
    for brut in re.findall(r'(?is)<script[^>]+application/ld\+json[^>]*>(.*?)</script>', html or ""):
        try:
            sortie.append(json.loads(brut.strip()))
        except (ValueError, TypeError):
            continue
    return sortie


def _noeuds(donnees):
    if isinstance(donnees, list):
        for element in donnees:
            yield from _noeuds(element)
    elif isinstance(donnees, dict):
        yield donnees
        for cle in ("@graph", "mainEntity", "about", "publisher", "provider", "parentOrganization"):
            if cle in donnees:
                yield from _noeuds(donnees[cle])


def _types(noeud) -> list[str]:
    t = noeud.get("@type", "")
    return [x.lower() for x in (t if isinstance(t, list) else [t]) if isinstance(x, str)]


def depuis_schema(html: str, url: str) -> list[Personne]:
    """Fondateurs et membres de l'organisation déclarés en schema.org (pas les auteurs d'articles)."""
    trouves, vus = [], set()
    for bloc in _blocs_json(html):
        noeuds = list(_noeuds(bloc))
        par_id = {n.get("@id"): n for n in noeuds if isinstance(n.get("@id"), str)}
        for noeud in noeuds:
            types = _types(noeud)
            if not types or any(t in ("person", "article", "blogposting", "newsarticle", "webpage",
                                      "website", "review", "imageobject") for t in types):
                continue
            for cle, titre_defaut in _CLES_ORGANISATION:
                valeurs = noeud.get(cle)
                if valeurs is None:
                    continue
                for v in valeurs if isinstance(valeurs, list) else [valeurs]:
                    if isinstance(v, dict) and set(v) <= {"@id"} and v.get("@id") in par_id:
                        v = par_id[v["@id"]]
                    nom, titre = "", titre_defaut
                    if isinstance(v, str):
                        nom = v
                    elif isinstance(v, dict):
                        if v.get("@type") and "person" not in _types(v):
                            continue
                        nom = v.get("name") or " ".join(
                            x for x in (v.get("givenName"), v.get("familyName")) if isinstance(x, str))
                        if isinstance(v.get("jobTitle"), str) and v["jobTitle"].strip():
                            titre = v["jobTitle"].strip()
                    decoupe = decouper_nom(nom if isinstance(nom, str) else "")
                    if not decoupe or not titre:
                        continue
                    k = (sans_accents(decoupe[0]).lower(), sans_accents(decoupe[1]).lower())
                    if k in vus:
                        continue
                    vus.add(k)
                    trouves.append(_personne(decoupe, titre, url, f"schema.org {cle} : {nom}", "schema"))
    return trouves


# ---------- Phrases : « fondé par… », « Me Claire Dupont, notaire associée » ----------

_HON = r"(?:(?:Me|Maitre|Dr\.?|Dre|Docteure?|M\.|Mme|Monsieur|Madame)\s+)?"
_MAJ = r"[A-Z][a-z]+(?:-[A-Z][a-z]+)*"
_NOM_FAMILLE = r"(?:(?:de|du|de la|le|d')\s+)?(?:[A-Z]{2,}(?:-[A-Z]{2,})*|[A-Z][a-z]+(?:-[A-Z][a-z]+)*)"
_NOM = rf"(?P<nom>{_MAJ}\s+{_NOM_FAMILLE}(?:\s+{_NOM_FAMILLE})?)"
_METIER_TITRE = (r"(?P<titre>(?i:(?:notaire|avocate?|expert-comptable|experte-comptable|pharmacien(?:ne)?|"
                 r"chirurgien(?:ne)?[- ]dentiste|medecin(?: generaliste)?|ingenieure?|docteure?)"
                 r"(?:\s+(?:associee?|titulaire|gerante?|fondat(?:eur|rice)))?|gerante?|co-?gerante?|"
                 r"presidente?|fondat(?:eur|rice)|titulaire|associee? fondat(?:eur|rice)))")
_PHRASES = (
    (re.compile(rf"(?i:\b(?:fondee?s?|creee?s?)\s+(?:en\s+\d{{4}}\s+)?par)\s+"
                rf"(?:(?i:(?:son|sa|notre)\s+(?:fondat(?:eur|rice)|gerante?|presidente?))\s*,?\s+)?{_HON}{_NOM}"),
     "Fondateur"),
    (re.compile(rf"(?i:\b(?:dirigee?s?|reprise?s?|gere(?:e|s)?)\s+(?:depuis\s+\d{{4}}\s+)?par)\s+{_HON}{_NOM}"),
     "Dirigeant"),
    (re.compile(rf"{_HON}{_NOM}\s*,\s*(?i:(?:le|la|notre)\s+)?{_METIER_TITRE}\b(?P<suite>.{{0,40}})"), None),
    (re.compile(rf"(?i:\b(?:notre|nos|votre|le|la|son|sa)\s+){_METIER_TITRE}\s*,?\s+{_HON}{_NOM}"), None),
)
_DEPART = (r"(?:est\s+decedee?|nous a quittee?s?|s['’]est eteinte?|a pris sa retraite|est parti(?:e)? a la retraite|"
           r"repose en paix)")


def _parti(personne: Personne, texte_plie: str) -> bool:
    prenom = re.escape(sans_accents(personne.prenom))
    nom = re.escape(sans_accents(personne.nom.split()[-1]))
    return bool(re.search(
        rf"(?i)(?:a la memoire de|en memoire de|\bfeue?)\s+(?:(?:me|dr|m\.|mme)\s+)?{prenom}\b"
        rf"|\b{prenom}\b(?:\s+\S+){{0,2}}?\s+{nom}\b[^.]{{0,40}}?\b{_DEPART}", texte_plie))


ANS_HISTORIQUE = 45


def _fondateur_historique(titre: str, phrase_pliee: str) -> bool:
    """« Notre étude doit sa notoriété à son fondateur, Me X, installé en 1959 » : un
    fondateur d'il y a plus de 45 ans n'est pas un décideur d'aujourd'hui (test de Lyon,
    11/12/2026). Les associés actuels sont repérés ailleurs (cartes, listes)."""
    if not re.search(r"(?i)fondat", titre):
        return False
    annees = [int(a) for a in re.findall(r"\b(1[89]\d\d|20\d\d)\b", phrase_pliee)]
    return any(a <= date.today().year - ANS_HISTORIQUE for a in annees)


def depuis_les_phrases(html: str, url: str, domaine: str = "", nom_cabinet: str = "") -> list[Personne]:
    trouves, vus = [], set()
    for phrase in phrases(retirer_citations(html)):
        plie = sans_accents(phrase)
        for motif, titre_fixe in _PHRASES:
            for m in motif.finditer(plie):
                brut = phrase[m.start("nom"):m.end("nom")]
                decoupe = decouper_nom(brut) or (decouper_nom(" ".join(brut.split()[:2])) if len(brut.split()) > 2 else None)
                if not decoupe:
                    continue
                titre = titre_fixe or phrase[m.start("titre"):m.end("titre")]
                titre = titre[:1].upper() + titre[1:]
                if _fondateur_historique(titre, plie):
                    continue
                suite = (m.groupdict().get("suite") or "").strip()
                if re.match(r"(?i)^(?:de|du|chez)\s+[A-Z]", suite) and titre_autre_structure(
                        f"{titre} {suite}".replace(" de ", " chez ", 1), domaine, nom_cabinet):
                    continue
                cle = (sans_accents(decoupe[0]).lower(), sans_accents(decoupe[1]).lower())
                if cle in vus:
                    continue
                vus.add(cle)
                trouves.append(_personne(decoupe, titre, url, phrase, "phrase"))
    return trouves


# ---------- Tout le site ----------

def trouver_personnes(pages: list[tuple[str, str]], domaine: str = "", nom_cabinet: str = "") -> list[Personne]:
    """Toutes les personnes nommées, fusionnées entre pages, les décideurs d'abord.
    Les anciens (honoraires, retraités, décédés) sont retirés."""
    fusion: dict[tuple[str, str], Personne] = {}
    ordre = []
    for url, html in pages:
        for lot in (depuis_les_lignes(html, url, domaine, nom_cabinet), depuis_schema(html, url),
                    depuis_les_phrases(html, url, domaine, nom_cabinet)):
            for p in lot:
                if p.cle not in fusion:
                    fusion[p.cle] = p
                    ordre.append(p.cle)
                    continue
                actuel = fusion[p.cle]
                if p.rang < 0 or actuel.rang < 0:   # « honoraire » quelque part : ancien
                    actuel.rang = -1
                    continue
                # Le titre d'une carte est celui que le cabinet donne ; les phrases et schema.org
                # ne le remplacent que s'il ne dit pas de métier reconnu (rang faible).
                carte_solide = actuel.origine == "carte" and actuel.rang >= 40
                if (actuel.origine != "carte" and p.origine == "carte") or (p.rang > actuel.rang and not carte_solide):
                    actuel.titre, actuel.rang, actuel.extrait, actuel.source_url, actuel.origine = (
                        p.titre, p.rang, p.extrait, p.source_url, p.origine)
    personnes = [fusion[c] for c in ordre]
    texte = sans_accents(" ".join(" ".join(phrases(h))[:200_000] for _, h in pages))
    personnes = [p for p in personnes if p.rang >= 0 and not _parti(p, texte)]
    personnes.sort(key=lambda p: (-p.rang, p.origine == "phrase"))
    return personnes


def decideurs(personnes: list[Personne]) -> list[Personne]:
    return [p for p in personnes if p.decideur][:MAX_DECIDEURS]


def confirme_par_le_registre(personne: Personne, dirigeants: list[tuple[str | None, str | None]]) -> bool:
    """Même nom de famille (et prénom compatible) qu'un dirigeant du registre."""
    nom = sans_accents(personne.nom).lower()
    prenom = sans_accents(personne.prenom).lower()
    for nom_registre, prenoms_registre in dirigeants:
        if not nom_registre:
            continue
        if sans_accents(nom_registre).lower() != nom:
            continue
        if not prenoms_registre or prenom in sans_accents(prenoms_registre).lower().replace(",", " ").split():
            return True
    return False


# ---------- Quelles pages lire ----------

_FAMILLES_LIENS = (
    ("equipe", 2, r"equipe|l-equipe|notre-equipe|nos-associes|les-associes|associes|avocats|notaires|"
                  r"praticiens|medecins|docteurs|pharmaciens|qui-sommes-nous|le-cabinet|l-etude|l-office|"
                  r"cabinet|etude|office|presentation|a-propos|apropos|l-agence|agence|la-pharmacie|"
                  r"l-officine|nous-connaitre|societe|entreprise"),
    ("mentions", 1, r"mentions-legales|mentions|informations-legales|legal|cgu"),
    ("contact", 1, r"contact|contacts|nous-contacter|contactez-nous|coordonnees|acces|plan-d-acces|nous-trouver"),
    ("plus", 1, r"recrutement|recrute|carrieres?|emplois?|nous-rejoindre|rejoignez-nous|offres?-d-emploi|"
                r"competences|expertises?|domaines?|domaines-d-intervention|specialites|activites|"
                r"nos-services|services|soins|prestations|metiers|savoir-faire"),
)
_LIEN_IGNORE = re.compile(
    r"(?i)\.(?:pdf|jpe?g|png|gif|webp|svg|zip|docx?|mp4|mp3)(?:$|\?)|/(?:blog|actualites?|news|articles?|"
    r"category|categorie|tag|author|auteur|feed|wp-json|wp-admin|panier|cart|login|connexion|compte)/|"
    r"/\d{4}/\d{2}/|[?&](?:replytocom|share|lang)=")


def _meme_site(a: str, b: str) -> bool:
    return a.lower().removeprefix("www.") == b.lower().removeprefix("www.")


def _cle_url(url: str) -> str:
    p = urlparse(url)
    return f"{p.netloc.lower().removeprefix('www.')}{p.path.rstrip('/') or '/'}"


def liens_du_menu(html: str, url_page: str, limite: int = 5, familles: tuple[str, ...] | None = None) -> list[str]:
    """Les liens du site vers ses pages utiles : équipe / le cabinet (2), mentions légales,
    contact, puis recrutement ou compétences. Même site seulement, jamais de fichiers ni d'articles.
    familles : seulement certaines familles (ex. (« mentions », « contact ») pour prouver un site)."""
    familles_liens = [f for f in _FAMILLES_LIENS if familles is None or f[0] in familles]
    base = urlparse(url_page)
    vus = {_cle_url(url_page)}
    par_famille: dict[str, list] = {f: [] for f, _, _ in familles_liens}
    for i, m in enumerate(re.finditer(r'(?is)<a\b[^>]*?href\s*=\s*["\']([^"\'#][^"\']*)["\'][^>]*>(.*?)</a>',
                                      retirer_code(html or ""))):
        href = html_lib.unescape(m.group(1)).strip()
        if href.lower().startswith(("mailto:", "tel:", "javascript:", "sms:")):
            continue
        url = urljoin(url_page, href).split("#")[0]
        p = urlparse(url)
        if p.scheme not in ("http", "https") or not _meme_site(p.netloc, base.netloc) or _LIEN_IGNORE.search(url):
            continue
        cle = _cle_url(url)
        if cle in vus or p.path.rstrip("/") in ("", "/index.html", "/index.php", "/accueil"):
            continue
        texte = sans_accents(re.sub(r"\s+", " ", html_lib.unescape(re.sub(r"(?s)<[^>]+>", " ", m.group(2)))).strip().lower())
        texte = re.sub(r"[^a-z0-9]+", "-", texte).strip("-")
        segments = [re.sub(r"\.(?:html?|php|aspx?)$", "", s)
                    for s in sans_accents(nfc(unquote(p.path))).lower().split("/") if s]
        for famille, _, motif in familles_liens:
            entier = rf"^(?:nos-|notre-|l-|la-|le-|les-)?(?:{motif})$"
            if any(re.search(entier, s) for s in segments) or (len(texte.split("-")) <= 4 and re.search(entier, texte)):
                vus.add(cle)
                par_famille[famille].append((len(p.path), i, url))
                break
    choisis = []
    for famille, quota, _ in familles_liens:
        choisis += [u for *_, u in sorted(par_famille[famille])[:quota]]
    restants = sorted(x for f, _, _ in familles_liens for x in sorted(par_famille[f]) if x[2] not in choisis)
    choisis += [u for *_, u in restants]
    return choisis[:limite]
