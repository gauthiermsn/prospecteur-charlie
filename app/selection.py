"""Sélection des cabinets à approfondir (sites, lecture) après une recherche.

Décisions (voir CLAUDE.md) :
- seulement les métiers cochés par le CGP ;
- écartés, mais comptés avec la raison : associations et fondations (nature 9xxx),
  grandes entreprises (GE), entrepreneurs individuels sans salarié (pour les
  prescripteurs seulement : un médecin seul reste un client direct possible),
  refus de prospection (option « afficher quand même » prévue à l'étape 7),
  activités juridiques non identifiées (« inconnu ») ;
- pas de score : tri par tranches de 1 km, puis le plus ancien d'abord ;
- lots de 150 RÉPARTIS À PARTS ÉGALES entre les métiers cochés (lot B, test de Toulouse :
  80 médecins pour 1 notaire) ; un métier qui n'a pas assez de cabinets laisse ses places
  aux autres ; dans chaque métier, tranches de 1 km puis le plus ancien ;
- faux courtiers (66.19B : bourse, change, or, numismatique…) écartés par le nom ;
- lots de 150 ; redemander = « 150 de plus ».
"""

import re
import sqlite3
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime

from app.contexte import annee_creation, date_creation_publiee
from app.registre import metiers as M

TAILLE_LOT = 150
SANS_SALARIE = ("NN", "00", "")

ECART_ASSOCIATION = "association ou fondation"
ECART_GRANDE = "grande entreprise"
ECART_EI = "entrepreneur individuel sans salarié"
ECART_REFUS = "refus de prospection"
ECART_INCONNU = "activité juridique non identifiée"
ECART_PAS_COURTIER = "pas un courtier en crédit (nom : bourse, change, or…)"

# Le code 66.19B (« autres activités auxiliaires de services financiers ») mélange les
# courtiers en crédit et des métiers sans rapport : bureaux de change, négoce d'or…
MOTS_PAS_COURTIER = re.compile(
    r"\b(bourse|change|changes|or|numismatiques?|monnaies?|metaux precieux|"
    r"transferts? d argent|lingots?|devises)\b")


def _normaliser(texte: str) -> str:
    sans_accents = unicodedata.normalize("NFKD", texte or "").encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", " ", sans_accents.lower())


def pas_un_courtier(nom: str) -> bool:
    return bool(MOTS_PAS_COURTIER.search(_normaliser(nom)))


@dataclass
class Choix:
    siren: str
    nom: str
    categorie: str
    distance_km: float
    date_creation: str | None
    raison: str


@dataclass
class Tri:
    choix: list[Choix] = field(default_factory=list)
    ecartes: Counter = field(default_factory=Counter)   # raison → nombre


def raison_du_rang(distance_km: float, date_creation: str | None) -> str:
    annee = annee_creation(date_creation)
    creation = f"créé en {annee}" if annee else "date de création non publiée"
    return f"{distance_km:.1f} km".replace(".", ",") + f" · {creation}"


def cle_de_tri(distance_km: float, date_creation: str | None, siren: str):
    """Tranche de 1 km, puis le plus ancien d'abord (date absente : en fin de tranche)."""
    date = date_creation_publiee(date_creation)
    return (int(distance_km), date is None, date or "", distance_km, siren)


def _motif_d_ecart(ligne) -> str | None:
    if ligne["categorie"] == M.INCONNU:
        return ECART_INCONNU
    if ligne["categorie"] == "courtier" and pas_un_courtier(ligne["nom"]):
        return ECART_PAS_COURTIER
    if (ligne["nature_juridique"] or "").startswith("9"):
        return ECART_ASSOCIATION
    if ligne["categorie_entreprise"] == "GE":
        return ECART_GRANDE
    if (M.type_cible(ligne["categorie"]) == M.PRESCRIPTEUR and ligne["nature_juridique"] == "1000"
            and (ligne["tranche_effectif"] or "") in SANS_SALARIE):
        return ECART_EI
    return None


motif_d_ecart = _motif_d_ecart   # aussi appliqué à l'affichage des anciennes sélections


def trier(connexion: sqlite3.Connection, recherche_id: int, metiers: list[str],
          afficher_refus: bool = False) -> Tri:
    """Les cabinets éligibles de la recherche, dans l'ordre, et le compte des écartés."""
    categories = {M.METIERS[m][1] for m in metiers}
    if any(M.METIERS[m][0] == "juridique" for m in metiers):
        categories.add(M.INCONNU)  # pour les compter comme écartés
    categories = sorted(categories)
    lignes = connexion.execute(
        f"""SELECT c.siren, c.nom, c.categorie, c.nature_juridique, c.tranche_effectif,
                   c.categorie_entreprise, c.opposition_prospection, c.date_creation, rc.distance_km
            FROM recherche_cabinets rc JOIN cabinets c ON c.siren = rc.siren
            WHERE rc.recherche_id = ? AND c.categorie IN ({','.join('?' * len(categories))})
              AND c.siren NOT IN (SELECT siren FROM exclusions)""",
        (recherche_id, *categories),
    ).fetchall()

    tri = Tri()
    for l in lignes:
        motif = _motif_d_ecart(l)
        if motif is None and l["opposition_prospection"] == 1 and not afficher_refus:
            motif = ECART_REFUS
        if motif:
            tri.ecartes[motif] += 1
            continue
        tri.choix.append(Choix(l["siren"], l["nom"], l["categorie"], l["distance_km"],
                               l["date_creation"], raison_du_rang(l["distance_km"], l["date_creation"])))
    tri.choix.sort(key=lambda c: cle_de_tri(c.distance_km, c.date_creation, c.siren))
    return tri


def candidats(connexion: sqlite3.Connection, recherche_id: int, metiers: list[str],
              afficher_refus: bool = False) -> list[Choix]:
    return trier(connexion, recherche_id, metiers, afficher_refus).choix


def repartir(choix: list[Choix], places: int, ordre: list[str] | None = None) -> list[Choix]:
    """Parts égales entre catégories (métiers) ; les places qu'un métier ne peut pas
    remplir vont aux autres. Chaque liste est déjà triée (distance puis ancienneté)."""
    groupes: dict[str, list[Choix]] = defaultdict(list)
    for c in choix:
        groupes[c.categorie].append(c)
    rangs = {cat: i for i, cat in enumerate(ordre or [])}
    restants = sorted(groupes, key=lambda cat: (rangs.get(cat, len(rangs)), cat))
    parts = {cat: 0 for cat in restants}
    libres = places
    while libres > 0 and restants:
        part, reste = divmod(libres, len(restants))
        pleins = []
        for i, cat in enumerate(restants):
            voulu = part + (1 if i < reste else 0)
            pris = min(voulu, len(groupes[cat]) - parts[cat])
            parts[cat] += pris
            libres -= pris
            if parts[cat] >= len(groupes[cat]):
                pleins.append(cat)
        if not pleins:
            break
        restants = [cat for cat in restants if cat not in pleins]
    garde = [c for cat, n in parts.items() for c in groupes[cat][:n]]
    return sorted(garde, key=lambda c: cle_de_tri(c.distance_km, c.date_creation, c.siren))


def selectionner(connexion: sqlite3.Connection, recherche_id: int, metiers: list[str],
                 taille_lot: int = TAILLE_LOT, afficher_refus: bool = False) -> list[Choix]:
    """Ajoute le lot suivant (150 par défaut) à la sélection et le renvoie.

    Appeler une deuxième fois = « 150 de plus » : les déjà sélectionnés sont sautés.
    """
    deja = {r[0] for r in connexion.execute(
        "SELECT siren FROM selections WHERE recherche_id = ?", (recherche_id,))}
    rang = len(deja)
    restants = [c for c in candidats(connexion, recherche_id, metiers, afficher_refus)
                if c.siren not in deja]
    lot = repartir(restants, taille_lot, [M.METIERS[m][1] for m in metiers])
    maintenant = datetime.now().isoformat(timespec="seconds")
    for c in lot:
        rang += 1
        connexion.execute("INSERT INTO selections VALUES (?, ?, ?, ?, ?)",
                          (recherche_id, c.siren, rang, c.raison, maintenant))
    connexion.commit()
    return lot
