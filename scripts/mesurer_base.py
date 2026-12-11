"""Mesure sur une base existante (2e test de Toulouse), sur une COPIE en mémoire.

Usage (depuis le dossier du projet) :
    .venv\\Scripts\\python scripts\\mesurer_base.py                     (base telle quelle)
    .venv\\Scripts\\python scripts\\mesurer_base.py --apres-nettoyage   (comme si le nettoyage était appliqué)
    .venv\\Scripts\\python scripts\\mesurer_base.py --sante             (rattachement à l'Annuaire Santé refait)

La base n'est jamais modifiée. --sante interroge l'Annuaire Santé en ligne (lecture seule).
"""

import argparse
import asyncio
import sqlite3
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import reglages  # noqa: E402
from app.base import _mettre_a_niveau  # noqa: E402
from app.mesure import pourcent, sources, tableau, taux  # noqa: E402
from app.nettoyage import appliquer, preparer  # noqa: E402
from app.officiel.en_ligne import charger, charger_departements  # noqa: E402
from app.officiel.rattachement import a_chercher_dans_le_departement, cabinets_concernes, rattacher  # noqa: E402


def copie(chemin: Path) -> sqlite3.Connection:
    connexion = sqlite3.connect(":memory:")
    source = sqlite3.connect(f"file:{chemin.as_posix()}?mode=ro", uri=True)
    source.backup(connexion)
    source.close()
    connexion.row_factory = sqlite3.Row
    _mettre_a_niveau(connexion)
    return connexion


async def sante(connexion) -> None:
    sirens = [r[0] for r in connexion.execute(
        "SELECT DISTINCT c.siren FROM cabinets c JOIN selections s ON s.siren = c.siren "
        "WHERE c.categorie IN ('médecin', 'dentiste')")]
    cabinets = cabinets_concernes(connexion, None, sirens)
    connexion.execute(f"DELETE FROM professionnels WHERE siren IN ({','.join('?' * len(sirens))})", sirens)
    chargement = await charger(cabinets)
    for a in chargement.avertissements:
        print("  avertissement :", a)
    bilan = rattacher(connexion, chargement.connexion, sirens=sirens)
    demandes, a_revoir = a_chercher_dans_le_departement(connexion, bilan)
    if demandes:
        await charger_departements(chargement, demandes)
        second = rattacher(connexion, chargement.connexion, sirens=a_revoir)
        bilan.rattaches += second.rattaches
        bilan.par_methode.update(second.par_methode)
        bilan.echecs = {s: r for s, r in {**bilan.echecs, **second.echecs}.items()
                        if s in second.echecs or s not in a_revoir}
    print(f"\nAnnuaire Santé : {bilan.rattaches} rattachés sur {len(sirens)} médecins et dentistes "
          f"({pourcent(bilan.rattaches, len(sirens))}), {chargement.requetes} requêtes")
    for methode, n in bilan.par_methode.most_common():
        print(f"  rattachés par {methode} : {n}")
    for raison, n in Counter(bilan.echecs.values()).most_common():
        print(f"  pas rattachés, {raison} : {n}")


def principal() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--apres-nettoyage", action="store_true")
    parser.add_argument("--sante", action="store_true")
    parser.add_argument("--base")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    chemin = Path(args.base) if args.base else reglages.chemin_base()
    connexion = copie(chemin)
    if args.apres_nettoyage:
        plan = asyncio.run(preparer(connexion))
        print("Nettoyage simulé :", appliquer(connexion, plan))
    if args.sante:
        asyncio.run(sante(connexion))
    lignes = taux(connexion)
    print()
    print(tableau(lignes))
    print()
    print(sources(lignes))


if __name__ == "__main__":
    principal()
