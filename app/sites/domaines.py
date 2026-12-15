"""Deviner le nom de domaine d'un cabinet à partir de son nom (gratuit, en dernier recours).

Quelques candidats seulement (12 au plus), par exemple pour « SCP DUPONT » notaire :
dupont.fr, etude-dupont.fr, dupont-notaires.fr, office-dupont.fr, puis les mêmes en .com,
dupont.notaires.fr, puis l'enseigne, le nom commercial, le sigle, et le nom des dirigeants
(notaires, avocats, experts-comptables : maitre-dupont.fr, jean-dupont-avocat.fr…).
Élargi le 11/12/2026 (mesure sur 180 cabinets de Toulouse : 13 → 19 sites trouvés, tous justes
avec la preuve par le SIREN ou la rue). Les domaines qui n'existent pas (DNS) ne sont jamais ouverts.
Un candidat n'est gardé que si la vérification le confirme de façon EXIGEANTE
(app/sites/preuve.py) : SIREN du cabinet, ou nom + code postal ou rue, sur une même
page ; une redirection vers un autre domaine est refusée.
Entrepreneur individuel (nom = « Prénom NOM », cas réel de Toulouse le 15/12/2026 : un avocat
« MICHEL DIDIER-BALESTIER » sur didier-balestier.fr) : le NOM de famille seul est essayé en premier
(didier-balestier.fr, didierbalestier.fr, maitre-…, …-avocat, dr-…), jamais un nom très répandu.
Pas de devinette si le nom n'a aucun mot fort (ville, région, mot courant, nom de
famille ou prénom très répandu : « TOULOUSE IMMOBILIER », « BA NGUYEN »…).
"""

import re

from app.registre.geocodage import simplifier
from app.sites.filtres import LIEUX, mots_distinctifs, mots_forts, raison_refus

MAX_CANDIDATS = 12
PREMIERS = 4    # les 4 essais d'origine passent toujours en premier
MAX_MOTS = 3  # au-delà, le nom est trop long pour être un domaine probable

MODELES = {
    "notaire": ("etude-{m}", "{m}-notaires", "office-{m}"),
    "avocat": ("{m}-avocats", "cabinet-{m}", "{m}-avocat"),
    "expert-comptable": ("cabinet-{m}", "{m}-expertise", "{m}-expert-comptable"),
    "agent immobilier": ("{m}-immobilier", "agence-{m}"),
    "courtier": ("{m}-courtage", "{m}-credit"),
    "médecin": ("docteur-{m}", "dr-{m}"),
    "dentiste": ("cabinet-dentaire-{m}", "dr-{m}"),
    "pharmacie": ("pharmacie-{m}",),
    "ingénierie": ("{m}-ingenierie",),
}
# Domaines des ordres où les cabinets ont souvent leur site (dupont.notaires.fr, dupont.avocat.fr)
SOUS_DOMAINES = {"notaire": ("notaires.fr",), "avocat": ("avocat.fr",)}
# Nom du dirigeant : {n} nom de famille, {p} premier prénom
MODELES_DIRIGEANT = {
    "notaire": ("maitre-{n}", "etude-{n}", "{n}-notaire", "{p}-{n}-notaire"),
    "avocat": ("maitre-{n}", "{n}-avocat", "avocat-{n}", "{p}-{n}-avocat"),
    "expert-comptable": ("cabinet-{n}", "{n}-expert-comptable"),
}
# Entrepreneur individuel : modèles autour du nom de famille seul ({n}), en plus de {n}.fr
MODELES_EI = {
    "notaire": ("maitre-{n}", "{n}-notaire", "etude-{n}"),
    "avocat": ("maitre-{n}", "{n}-avocat", "avocat-{n}", "cabinet-{n}"),
    "expert-comptable": ("cabinet-{n}", "{n}-expert-comptable"),
    "médecin": ("docteur-{n}", "dr-{n}"),
    "dentiste": ("dr-{n}", "cabinet-dentaire-{n}"),
}


def _lieux(communes) -> set[str]:
    lieux = set(LIEUX)
    for c in communes or ():
        lieux |= set(re.findall(r"[a-z0-9]+", simplifier(c or "")))
    return lieux


def mots_dans_l_ordre(nom: str, communes=()) -> list[str]:
    """Les mots distinctifs du nom, sans les lieux, dans l'ordre où ils sont écrits."""
    distinctifs = mots_distinctifs(nom) - _lieux(communes)
    vus = []
    for mot in re.findall(r"[a-z0-9]+", simplifier(nom)):
        if mot in distinctifs and mot not in vus:
            vus.append(mot)
    return vus


def _racine(nom: str, communes) -> str | None:
    if not mots_forts(nom, communes):
        return None
    mots = mots_dans_l_ordre(nom, communes)
    if not mots or len(mots) > MAX_MOTS or sum(len(m) for m in mots) < 4:
        return None
    return "-".join(mots)


def _premiers(nom: str, categorie: str, communes) -> list[str]:
    """Les 4 essais d'origine (racine.fr, racinecollée.fr, modèles du métier en .fr, racine.com)."""
    racine = _racine(nom, communes)
    if not racine:
        return []
    noms = [racine] + [modele.format(m=racine) for modele in MODELES.get(categorie, ())]
    domaines = [f"{n}.fr" for n in noms] + [f"{racine}.com"]
    if "-" in racine:
        domaines.insert(1, racine.replace("-", "") + ".fr")
    return domaines


def _elargis(nom: str, categorie: str, communes) -> list[str]:
    """Tous les modèles du métier, en .fr et .com, et les sous-domaines des ordres."""
    racine = _racine(nom, communes)
    if not racine:
        return []
    noms = [racine] + [modele.format(m=racine) for modele in MODELES.get(categorie, ())]
    domaines = []
    for n in noms:
        domaines += [f"{n}.fr", f"{n}.com"]
    domaines += [f"{racine}.{sd}" for sd in SOUS_DOMAINES.get(categorie, ())]
    return domaines


def _des_dirigeants(categorie: str, dirigeants, communes) -> list[str]:
    domaines = []
    for nom_famille, prenoms in dirigeants or ():
        n = "-".join(re.findall(r"[a-z0-9]+", simplifier(nom_famille or "")))
        p = "-".join(re.findall(r"[a-z0-9]+", simplifier((prenoms or "").split(" ")[0] if prenoms else "")))
        if len(n) < 3 or not mots_forts(nom_famille, communes):
            continue   # nom trop répandu : le domaine serait celui d'un homonyme
        for modele in MODELES_DIRIGEANT.get(categorie, ()):
            if "{p}" in modele and not p:
                continue
            domaines.append(modele.format(n=n, p=p) + ".fr")
        domaines += [f"{n}.{sd}" for sd in SOUS_DOMAINES.get(categorie, ())]
    return domaines


def _nom_de_famille(nom_famille: str, communes) -> str | None:
    """« DIDIER-BALESTIER » → « didier-balestier » ; None si trop court ou très répandu."""
    n = "-".join(re.findall(r"[a-z0-9]+", simplifier(nom_famille or "")))
    if len(n.replace("-", "")) < 4 or not mots_forts(nom_famille, communes):
        return None
    return n


def _de_l_entrepreneur(categorie: str, dirigeants, communes) -> list[str]:
    """Entrepreneur individuel : le nom de famille seul (le registre donne la personne)."""
    domaines = []
    for nom_famille, _prenoms in dirigeants or ():
        n = _nom_de_famille(nom_famille, communes)
        if not n:
            continue
        domaines.append(f"{n}.fr")
        if "-" in n:
            domaines.append(n.replace("-", "") + ".fr")
        domaines += [modele.format(n=n) + ".fr" for modele in MODELES_EI.get(categorie, ())]
        domaines += [f"{n}.{sd}" for sd in SOUS_DOMAINES.get(categorie, ())]
    return domaines


def candidats(nom: str, categorie: str, communes=(), autres_noms=(), dirigeants=(),
              entrepreneur_individuel: bool = False) -> list[str]:
    """Adresses https:// à essayer, 12 au plus, dans l'ordre. Aucune sans mot fort.

    autres_noms : enseignes, nom commercial, sigle (registre). dirigeants : [(nom, prénoms)] des
    dirigeants personnes physiques (utilisés pour les notaires, avocats et experts-comptables).
    entrepreneur_individuel : le dirigeant est le cabinet lui-même ; son nom de famille passe en premier."""
    domaines = _de_l_entrepreneur(categorie, dirigeants, communes) if entrepreneur_individuel else []
    domaines += _premiers(nom, categorie, communes)[:PREMIERS]
    for autre in autres_noms or ():
        domaines += _premiers(autre, categorie, communes)[:2]
    domaines += _elargis(nom, categorie, communes)
    for autre in autres_noms or ():
        domaines += _elargis(autre, categorie, communes)
    domaines += _des_dirigeants(categorie, dirigeants, communes)
    resultat = []
    for d in domaines:
        if d not in resultat and len(d.split(".")[0]) <= 63 and not raison_refus(d):
            resultat.append(d)
    return [f"https://{d}/" for d in resultat[:MAX_CANDIDATS]]
