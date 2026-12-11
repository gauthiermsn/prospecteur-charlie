"""Revérifier les sites déjà acceptés avec les règles du 11 décembre 2026 (2e test de Toulouse).

Usage (depuis le dossier du projet) :
    .venv\\Scripts\\python scripts\\reverifier_sites.py              (simulation : montre, ne change rien)
    .venv\\Scripts\\python scripts\\reverifier_sites.py --appliquer  (sauvegarde datée, puis applique)

Les sites sont relus poliment (robots.txt, 1 à 2 s entre deux pages d'un même site).
Suivi, notes et saisies à la main ne sont jamais touchés ; aucun fichier n'est supprimé.
"""

import argparse
import asyncio
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import reglages  # noqa: E402
from app.base import _mettre_a_niveau, ouvrir_base  # noqa: E402
from app.nettoyage import appliquer, preparer  # noqa: E402


def afficher(plan) -> None:
    print(f"\nSites « trouvés » revérifiés : {len(plan.revisions)}")
    print(f"  gardés  : {sum(r.garde for r in plan.revisions)}")
    print(f"  retirés : {len(plan.retires)}\n")
    for r in sorted(plan.revisions, key=lambda r: (r.garde, r.nom)):
        etat = "GARDÉ " if r.garde else "RETIRÉ"
        print(f"[{etat}] {r.nom} — {r.url}")
        print(f"         avant : {r.ancienne_raison}")
        print(f"         maintenant : {r.statut} — {r.raison}")
        if r.a_retirer:
            detail = ", ".join(f"{n} {t}" for t, n in r.a_retirer.items() if n)
            print(f"         à retirer : {detail or 'rien'}")
    print(f"\nE-mails retirés sur les sites gardés : {len(plan.emails_hors_domaine)}")
    for siren, adresse, raison in plan.emails_hors_domaine:
        print(f"  {siren} {adresse} ({raison})")
    print(f"\nTéléphones marqués « douteux » (autre région) : {len(plan.telephones_douteux)}")
    for siren, numero, raison in plan.telephones_douteux:
        print(f"  {siren} {numero} ({raison})")


def principal() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--appliquer", action="store_true", help="appliquer (après une sauvegarde datée)")
    parser.add_argument("--base", help="chemin de la base (par défaut : celle de l'application)")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    chemin = Path(args.base) if args.base else reglages.chemin_base()
    print(f"Base : {chemin}")
    if not args.appliquer:
        # Simulation sur une COPIE en mémoire : la base n'est même pas ouverte en écriture.
        connexion = sqlite3.connect(":memory:")
        source = sqlite3.connect(f"file:{chemin.as_posix()}?mode=ro", uri=True)
        source.backup(connexion)
        source.close()
        connexion.row_factory = sqlite3.Row
        _mettre_a_niveau(connexion)
    else:
        connexion = ouvrir_base(chemin)
    try:
        plan = asyncio.run(preparer(connexion))
        afficher(plan)
        if not args.appliquer:
            print("\nSIMULATION : rien n'a été modifié. Relancer avec --appliquer pour appliquer.")
            return
        sauvegarde = reglages.sauvegarder(chemin)["fichier"]
        print(f"\nSauvegarde faite : {sauvegarde}")
        for libelle, n in appliquer(connexion, plan).items():
            print(f"  {libelle} : {n}")
        print("Appliqué.")
    finally:
        connexion.close()


if __name__ == "__main__":
    principal()
