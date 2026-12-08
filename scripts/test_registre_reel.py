"""Test réel du registre, en lecture seule, sur une ville et un rayon.

Usage (depuis le dossier du projet) :
    .venv\\Scripts\\python scripts\\test_registre_reel.py Lille 10
    .venv\\Scripts\\python scripts\\test_registre_reel.py Lille 10 --metiers notaires,avocats
    .venv\\Scripts\\python scripts\\test_registre_reel.py Lille 10 --relancer

Les résultats vont dans une base temporaire, effacée à la fin : vos données
(donnees/prospecteur.sqlite) ne sont jamais touchées.
"""

import argparse
import asyncio
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.base import ouvrir_base  # noqa: E402
from app.registre import metiers as M  # noqa: E402
from app.registre.client import ErreurRegistre  # noqa: E402
from app.registre.recherche import lancer_recherche  # noqa: E402

FAMILLE_DE = {"notaire": "juridique", "avocat": "juridique", "autre juridique": "juridique",
              "inconnu": "juridique", "expert-comptable": "comptable",
              "agent immobilier": "immobilier", "courtier": "credit",
              "médecin": "medecins", "dentiste": "dentaire", "pharmacie": "pharmacie",
              "ingénierie": "ingenierie"}
ORDRE = list(FAMILLE_DE)


def pourcent(part, total):
    return f"{100 * part / total:.0f} %" if total else "-"


def afficher(bilan, titre):
    print(f"\n=== {titre} : {bilan.lieu.nom} ({bilan.lieu.code_postal}), rayon {bilan.rayon_km} km ===")
    entete = f"{'Métier':<17}{'Cabinets':>9}{'Nouveaux':>9}{'Refus':>8}{'Absent RNE':>12}  " + \
             "  ".join(f"{t:>10}" for t in M.ORDRE_TAILLES)
    print(entete)
    print("-" * len(entete))
    for categorie in ORDRE:
        if categorie not in bilan.categories:
            continue
        c = bilan.categories[categorie]
        tailles = "  ".join(f"{c.tailles.get(t, 0):>10}" for t in M.ORDRE_TAILLES)
        print(f"{categorie:<17}{c.nombre:>9}{c.nouveaux:>9}{pourcent(c.refus, c.nombre):>8}"
              f"{pourcent(c.refus_inconnu, c.nombre):>12}  {tailles}")
        if categorie == "courtier":
            print(f"{'  dont probables':<17}{c.courtiers_probables:>9}")
    print("-" * len(entete))
    print(f"{'Total':<17}{bilan.nb_trouves:>9}{bilan.nb_nouveaux:>9}")
    print("\nRefus = opposition à la prospection commerciale (RNE). "
          "Absent RNE = refus inconnu (cabinet absent du registre national des entreprises).")

    juridique = [bilan.categories[c].nombre for c in ("notaire", "avocat", "autre juridique", "inconnu")
                 if c in bilan.categories]
    if juridique:
        total = sum(juridique)
        autres = bilan.categories["autre juridique"].nombre if "autre juridique" in bilan.categories else 0
        inconnus = bilan.categories["inconnu"].nombre if "inconnu" in bilan.categories else 0
        print(f"69.10 (juridique) : {total} cabinets, dont « autre juridique » {autres} "
              f"({pourcent(autres, total)}) et « inconnu » {inconnus} ({pourcent(inconnus, total)}).")

    print("\nTemps et requêtes par famille de codes :")
    for cle, duree in bilan.duree_famille.items():
        print(f"  {M.FAMILLES[cle].libelle:<26}{duree:>7.1f} s{bilan.requetes_famille[cle]:>6} requêtes")
    print(f"  {'Total (géocodage compris)':<26}{bilan.duree_totale:>7.1f} s{bilan.requetes_totales:>6} requêtes")
    print(f"Écartés : {bilan.ecartes} (cessés {bilan.cesses}, sans établissement actif "
          f"{bilan.sans_etablissement_actif}, hors du rayon {bilan.hors_rayon})")
    for avertissement in bilan.avertissements:
        print(f"Attention : {avertissement}")


async def principal(args):
    metiers = [m.strip() for m in args.metiers.split(",") if m.strip()]
    with tempfile.TemporaryDirectory(prefix="prospecteur-test-") as dossier:
        connexion = ouvrir_base(Path(dossier) / "test.sqlite")
        try:
            bilan = await lancer_recherche(connexion, args.ville, args.rayon, metiers)
            afficher(bilan, "Recherche")
            if args.relancer:
                bilan = await lancer_recherche(connexion, args.ville, args.rayon, metiers)
                afficher(bilan, "Même recherche relancée (doit donner 0 nouveau)")
        finally:
            connexion.close()


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass
    analyse = argparse.ArgumentParser(description="Test réel du registre (lecture seule).")
    analyse.add_argument("ville", help="ex. : Lille, ou « Lille (59000) »")
    analyse.add_argument("rayon", type=int, help="en km, de 1 à 50")
    analyse.add_argument("--metiers", default=",".join(M.METIERS),
                         help=f"liste séparée par des virgules, parmi : {', '.join(M.METIERS)}")
    analyse.add_argument("--relancer", action="store_true",
                         help="relance la même recherche pour vérifier qu'elle n'ajoute rien")
    args = analyse.parse_args()
    try:
        asyncio.run(principal(args))
    except (ErreurRegistre, ValueError) as erreur:
        print(f"Arrêt : {erreur}")
        sys.exit(1)


if __name__ == "__main__":
    main()
