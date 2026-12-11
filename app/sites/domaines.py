"""Deviner le nom de domaine d'un cabinet à partir de son nom (gratuit, en dernier recours).

Quelques candidats seulement (4 au plus), par exemple pour « SCP DUPONT » notaire :
dupont.fr, etude-dupont.fr, dupont-notaires.fr, office-dupont.fr.
Un candidat n'est gardé que si la vérification le confirme de façon EXIGEANTE
(app/sites/preuve.py) : SIREN du cabinet, ou nom + code postal ou rue, sur une même
page ; une redirection vers un autre domaine est refusée.
Pas de devinette si le nom n'a aucun mot fort (ville, région, mot courant, nom de
famille ou prénom très répandu : « TOULOUSE IMMOBILIER », « BA NGUYEN »…).
"""

import re

from app.registre.geocodage import simplifier
from app.sites.filtres import LIEUX, mots_distinctifs, mots_forts

MAX_CANDIDATS = 4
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


def candidats(nom: str, categorie: str, communes=()) -> list[str]:
    """Adresses https:// à essayer, 4 au plus, dans l'ordre. Aucune sans mot fort."""
    if not mots_forts(nom, communes):
        return []
    mots = mots_dans_l_ordre(nom, communes)
    if not mots or len(mots) > MAX_MOTS or sum(len(m) for m in mots) < 4:
        return []
    racine = "-".join(mots)
    noms = [racine]
    noms += [modele.format(m=racine) for modele in MODELES.get(categorie, ())]
    domaines = [f"{n}.fr" for n in noms] + [f"{racine}.com"]
    if len(mots) > 1:
        domaines.insert(1, "".join(mots) + ".fr")
    resultat = []
    for d in domaines:
        if d not in resultat and len(d.split(".")[0]) <= 63:
            resultat.append(d)
    return [f"https://{d}/" for d in resultat[:MAX_CANDIDATS]]
