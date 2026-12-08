"""Domaines refusés (annuaires, réseaux sociaux…) et rapprochement nom ↔ site.

Adapté de Sellbird (sellbird/collectors/discover.py : normalize_domain,
is_junk et JUNK_DOMAIN_PATTERNS, name_matches_domain). Modifié le 8 décembre
2026 : liste d'annuaires français, cas des sous-domaines *.notaires.fr,
mots génériques français (formes juridiques, métiers).

LA LISTE DES DOMAINES REFUSÉS EST ICI ET NULLE PART AILLEURS : pour en ajouter
un, compléter DOMAINES_REFUSES ou MOTIFS_REFUSES.
"""

import re
from urllib.parse import urlparse

from app.registre.geocodage import simplifier

# Domaines refusés, eux et tous leurs sous-domaines (ex. fr.linkedin.com).
DOMAINES_REFUSES = frozenset("""
pagesjaunes.fr pagesblanches.fr societe.com pappers.fr verif.com infogreffe.fr
annuaire-entreprises.data.gouv.fr data.gouv.fr gouv.fr service-public.fr
manageo.fr score3.fr societeinfo.com corporama.com dirigeant.societe.com
bilansgratuits.fr entreprises.lefigaro.fr lefigaro.fr kompass.com europages.fr
118712.fr 118000.fr annuaire.118712.fr hoodspot.fr justacote.com mappy.com
cylex-france.fr cylex.fr tupalo.com yelp.fr yelp.com trustpilot.com
linkedin.com facebook.com instagram.com twitter.com x.com youtube.com
tiktok.com pinterest.com viadeo.com
google.com google.fr goo.gl g.page maps.app.goo.gl bing.com
wikipedia.org
doctrine.fr
avocats.fr avocats-annuaire.fr justifit.fr alexia.fr legalstart.fr captaincontrat.com
village-justice.com annuaire-des-avocats.fr meilleurs-avocats.fr
experts-comptables.fr annuaire.experts-comptables.org experts-comptables.org
oec-paris.fr
seloger.com leboncoin.fr bienici.com logic-immo.com pap.fr meilleursagents.com
avis-verifies.com opinion-system.fr immodvisor.com
orias.fr
doctolib.fr doctolib.com ameli.fr annuairesante.ameli.fr sante.fr annuaire.sante.fr esante.gouv.fr
maiia.com keldoc.com rdvmedicaux.com mondocteur.fr qare.fr livi.fr docavenue.com medecindirect.fr
ordre.medecin.fr conseil-national.medecin.fr ordre-chirurgiens-dentistes.fr oncd.org
ordre.pharmacien.fr pharmagarde.fr 3237.fr monpharmacien-idf.fr
lemedecin.fr docteurclic.com dentiste.annuaire-sante.fr
syntec-ingenierie.fr cinov.fr geometre-expert.fr
wix.com wixsite.com wordpress.com jimdo.com jimdosite.com site123.me webnode.fr
""".split())

# Motifs de noms de domaine refusés (annuaires génériques).
MOTIFS_REFUSES = tuple(re.compile(m) for m in (
    r"(^|[.-])annuaire[s]?[.-]",
    r"(^|[.-])(directory|listings?)[.-]",
    r"(^|\.)avis-",
))

# Plateformes des ordres professionnels : le domaine nu est un annuaire, mais
# etude-xxx.notaires.fr ou dupont.avocat.fr est souvent le VRAI site du cabinet.
# On accepte les sous-domaines, sauf ceux de l'annuaire ou du service lui-même.
PLATEFORMES_ORDRES = {
    "notaires.fr": frozenset({"www", "annuaire", "immobilier", "m", "api", "conseil", "espace"}),
    "avocat.fr": frozenset({"www", "cnb", "consultation", "annuaire", "m", "encyclopedie", "boutique"}),
}


def normaliser_domaine(url_ou_domaine: str) -> str:
    """Nom d'hôte en minuscules, sans « www. » (repris de Sellbird)."""
    if not url_ou_domaine:
        return ""
    brut = url_ou_domaine.strip().lower()
    if "://" not in brut:
        brut = "http://" + brut
    try:
        hote = (urlparse(brut).hostname or "").strip(".")
    except ValueError:
        return ""
    return hote[4:] if hote.startswith("www.") else hote


def normaliser_url(url: str) -> str:
    """« etude.test » → « https://etude.test/ » ; garde http si précisé."""
    url = (url or "").strip()
    if not url:
        return ""
    if "://" not in url:
        url = "https://" + url
    morceaux = urlparse(url)
    if morceaux.scheme not in ("http", "https") or not morceaux.hostname:
        return ""
    return f"{morceaux.scheme}://{morceaux.netloc}/"


def raison_refus(url_ou_domaine: str) -> str | None:
    """Pourquoi ce site n'est pas celui d'un cabinet, ou None s'il est acceptable."""
    domaine = normaliser_domaine(url_ou_domaine)
    if not domaine or "." not in domaine or re.fullmatch(r"[\d.]+", domaine):
        return "adresse invalide"
    for plateforme, annuaires in PLATEFORMES_ORDRES.items():
        if domaine == plateforme or domaine.endswith("." + plateforme):
            sous = domaine[: -len(plateforme) - 1]
            if not sous or sous.split(".")[-1] in annuaires:
                return "annuaire d'un ordre professionnel"
            return None  # site du cabinet hébergé par la plateforme de son ordre
    morceaux = domaine.split(".")
    for i in range(len(morceaux) - 1):
        if ".".join(morceaux[i:]) in DOMAINES_REFUSES:
            return "annuaire, réseau social ou plateforme"
    if any(m.search(domaine) for m in MOTIFS_REFUSES):
        return "annuaire"
    return None


# ---------- Noms de cabinets ----------

FORMES_JURIDIQUES = r"""
scp|selarl|selas|selasu|selafa|selca|sel|sas|sasu|sarl|eurl|sa|sci|snc|aarpi|scm|spfpl|sca|sc
"""
_FORMES = re.compile(r"\b(?:" + FORMES_JURIDIQUES.strip() + r")\b")
_ASSOCIES = re.compile(r"(?:&|\bet\b)?\s*\bassocie[es]*s?\b")

# Mots qui ne distinguent pas un cabinet d'un autre.
MOTS_GENERIQUES = frozenset("""
cabinet office etude etudes notarial notariale notaires notaire avocat avocats associe associes
associees conseil conseils expertise expert experts comptable comptables comptabilite audit
immobilier immobiliere immo agence agences groupe group france societe juridique droit finance
finances financement courtage courtier courtiers credit credits pret prets gestion patrimoine
patrimonial services service partenaires partners consulting transaction transactions maitre
de du des la le les et en au aux sur pour par d l a the and of
nord lille paris lyon marseille region regional international
monsieur madame mademoiselle docteur pharmacie pharmacies officine dentaire dentaires
medical medicale medicaux sante ingenierie bureau
""".split())


def mots_distinctifs(nom: str) -> set[str]:
    """« SCP Dupont & Associés, notaires » → {« dupont »}."""
    texte = simplifier(nom)
    texte = _ASSOCIES.sub(" ", texte)
    texte = _FORMES.sub(" ", texte)
    mots = re.findall(r"[a-z0-9]+", texte)
    return {m for m in mots if len(m) >= 3 and m not in MOTS_GENERIQUES}


def similarite_noms(nom_a: str, nom_b: str) -> float:
    """Part des mots distinctifs partagés (0 à 1), sur le plus court des deux noms."""
    a, b = mots_distinctifs(nom_a), mots_distinctifs(nom_b)
    if not a or not b:
        return 0.0
    communs = a & b
    if not any(len(m) >= 4 for m in communs) and a != b:
        return 0.0  # un seul mot court en commun (« eta ») ne suffit pas, sauf noms identiques
    return len(communs) / min(len(a), len(b))


def nom_correspond_domaine(nom: str, url_ou_domaine: str) -> bool:
    """Vrai si un mot distinctif du nom apparaît dans le domaine.

    Repris de Sellbird (name_matches_domain), avec aussi les initiales :
    « Cabinet Alpha Beta Gamma » ↔ abg-avocats.fr.
    """
    domaine = normaliser_domaine(url_ou_domaine)
    for plateforme in PLATEFORMES_ORDRES:
        if domaine.endswith("." + plateforme):
            domaine = domaine[: -len(plateforme) - 1]
    racine = re.sub(r"[^a-z0-9]", "", domaine.rsplit(".", 1)[0]) if domaine else ""
    if not racine:
        return False
    mots = mots_distinctifs(nom)
    if any(len(m) >= 4 and m in racine for m in mots):
        return True
    tous = [m for m in re.findall(r"[a-z0-9]+", _FORMES.sub(" ", simplifier(nom)))
            if m not in ("de", "du", "des", "la", "le", "les", "et", "d", "l")]
    initiales = "".join(m[0] for m in tous)
    return len(initiales) >= 3 and racine.startswith(initiales)
