"""Sélection des cabinets à approfondir (sites, lecture) après une recherche.

Décisions (voir CLAUDE.md) :
- seulement les métiers cochés par le CGP ;
- écartés, mais comptés avec la raison : associations et fondations (nature 9xxx),
  grandes entreprises (GE), entrepreneurs individuels sans salarié (pour les
  prescripteurs seulement : un médecin seul reste un client direct possible),
  refus de prospection (option « afficher quand même » prévue à l'étape 7),
  activités juridiques non identifiées (« inconnu ») ;
- pas de score : tri par tranches de 1 km, puis le plus ancien d'abord ;
- lots de 150 ; redemander = « 150 de plus ».
"""

import sqlite3
from collections import Counter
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
    if (ligne["nature_juridique"] or "").startswith("9"):
        return ECART_ASSOCIATION
    if ligne["categorie_entreprise"] == "GE":
        return ECART_GRANDE
    if (M.type_cible(ligne["categorie"]) == M.PRESCRIPTEUR and ligne["nature_juridique"] == "1000"
            and (ligne["tranche_effectif"] or "") in SANS_SALARIE):
        return ECART_EI
    return None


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


def selectionner(connexion: sqlite3.Connection, recherche_id: int, metiers: list[str],
                 taille_lot: int = TAILLE_LOT, afficher_refus: bool = False) -> list[Choix]:
    """Ajoute le lot suivant (150 par défaut) à la sélection et le renvoie.

    Appeler une deuxième fois = « 150 de plus » : les déjà sélectionnés sont sautés.
    """
    deja = {r[0] for r in connexion.execute(
        "SELECT siren FROM selections WHERE recherche_id = ?", (recherche_id,))}
    rang = len(deja)
    lot = [c for c in candidats(connexion, recherche_id, metiers, afficher_refus)
           if c.siren not in deja][:taille_lot]
    maintenant = datetime.now().isoformat(timespec="seconds")
    for c in lot:
        rang += 1
        connexion.execute("INSERT INTO selections VALUES (?, ?, ?, ?, ?)",
                          (recherche_id, c.siren, rang, c.raison, maintenant))
    connexion.commit()
    return lot
