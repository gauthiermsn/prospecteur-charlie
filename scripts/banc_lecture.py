"""Banc de lecture : score (informations justes / total) et temps, sur 8 sites fictifs.

Usage (depuis le dossier du projet) :
    .venv\\Scripts\\python scripts\\banc_lecture.py

Aucun appel réseau : les sites sont dans tests/sites_fictifs/banc/.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tests.banc_lecture import BANC, executer  # noqa: E402


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass
    resultats, bilan, connexion = executer()
    connexion.close()
    print(f"{'Site':<22}{'Métier':<18}{'Justes':>8}{'Total':>7}{'Score':>8}")
    print("-" * 63)
    justes = total = 0
    for cas, r in zip(BANC, resultats):
        justes, total = justes + r.justes, total + r.total
        print(f"{r.site:<22}{cas['categorie']:<18}{r.justes:>8}{r.total:>7}{100 * r.justes / r.total:>7.0f} %")
        for erreur in r.erreurs:
            print(f"    {erreur}")
    print("-" * 63)
    print(f"{'Total':<40}{justes:>8}{total:>7}{100 * justes / total:>7.0f} %")
    print(f"\nTemps : lecture complète {bilan.duree:.2f} s, dont analyse des pages {bilan.duree_analyse:.2f} s.")
    print(f"Politesse simulée (1 à 2 s entre deux pages d'un même site) : {bilan.attente_politesse:.0f} s "
          "qui seraient attendues en vrai, réparties sur 8 sites lus en parallèle.")


if __name__ == "__main__":
    main()
