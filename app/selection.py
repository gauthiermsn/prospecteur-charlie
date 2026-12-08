"""Sélection des cabinets à approfondir (sites, lecture) après une recherche.

Décisions du 8 décembre 2026 (voir CLAUDE.md) :
- seulement les métiers cochés par le CGP ;
- pas les entrepreneurs individuels sans salarié ;
- pas les cabinets qui refusent la prospection (option prévue pour l'étape 7) ;
- pas les 69.10 « inconnu » ni « autre juridique » ;
- puis les 150 plus pertinents, avec un score simple et expliqué.
"""

import sqlite3
from dataclasses import dataclass
from datetime import datetime

from app.registre import metiers as M

TAILLE_LOT = 150
SANS_SALARIE = ("NN", "00", "")

# Points de taille selon la tranche d'effectif INSEE (40 au plus)
POINTS_TAILLE = {"01": 10, "02": 16, "03": 22, "11": 28, "12": 34}
POINTS_DISTANCE = 40
POINTS_DIRIGEANT = 20


@dataclass
class Choix:
    siren: str
    nom: str
    categorie: str
    score: int
    explication: str
    distance_km: float


def _points_taille(tranche: str | None) -> tuple[int, str]:
    if not tranche or tranche in SANS_SALARIE:
        return 0, "pas de salarié connu"
    points = POINTS_TAILLE.get(tranche, 40 if tranche.isdigit() and int(tranche) >= 21 else 0)
    return points, f"{M.taille(tranche)} salariés"


def noter(tranche: str | None, distance: float, rayon: float, dirigeant_nomme: bool) -> tuple[int, str]:
    """Score sur 100 et son explication : taille (40), proximité (40), dirigeant nommé (20)."""
    p_taille, texte_taille = _points_taille(tranche)
    p_distance = round(POINTS_DISTANCE * max(0.0, 1 - distance / rayon)) if rayon else 0
    p_dirigeant = POINTS_DIRIGEANT if dirigeant_nomme else 0
    morceaux = [
        f"{texte_taille} (+{p_taille})",
        f"{distance:.1f} km (+{p_distance})".replace(".", ","),
        f"dirigeant nommé (+{p_dirigeant})" if dirigeant_nomme else "pas de dirigeant nommé (+0)",
    ]
    return p_taille + p_distance + p_dirigeant, " · ".join(morceaux)


def candidats(connexion: sqlite3.Connection, recherche_id: int, metiers: list[str],
              afficher_refus: bool = False) -> list[Choix]:
    """Tous les cabinets éligibles de la recherche, du plus au moins pertinent."""
    categories = sorted({M.METIERS[m][1] for m in metiers})
    rayon = connexion.execute("SELECT rayon_km FROM recherches WHERE id = ?",
                              (recherche_id,)).fetchone()["rayon_km"]
    lignes = connexion.execute(
        f"""SELECT c.siren, c.nom, c.categorie, c.nature_juridique, c.tranche_effectif,
                   c.opposition_prospection, rc.distance_km,
                   EXISTS (SELECT 1 FROM dirigeants d WHERE d.siren = c.siren
                           AND d.type = 'personne' AND d.protege = 0 AND d.nom IS NOT NULL) AS nomme
            FROM recherche_cabinets rc JOIN cabinets c ON c.siren = rc.siren
            WHERE rc.recherche_id = ? AND c.categorie IN ({','.join('?' * len(categories))})""",
        (recherche_id, *categories),
    ).fetchall()

    choix = []
    for l in lignes:
        if l["nature_juridique"] == "1000" and (l["tranche_effectif"] or "") in SANS_SALARIE:
            continue  # entrepreneur individuel sans salarié
        if l["opposition_prospection"] == 1 and not afficher_refus:
            continue  # refus de prospection : caché par défaut
        score, explication = noter(l["tranche_effectif"], l["distance_km"], rayon, bool(l["nomme"]))
        choix.append(Choix(l["siren"], l["nom"], l["categorie"], score, explication, l["distance_km"]))
    choix.sort(key=lambda c: (-c.score, c.distance_km, c.siren))
    return choix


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
        connexion.execute("INSERT INTO selections VALUES (?, ?, ?, ?, ?, ?)",
                          (recherche_id, c.siren, rang, c.score, c.explication, maintenant))
    connexion.commit()
    return lot
