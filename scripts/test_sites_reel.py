"""Test réel de l'étape 3 : registre → sélection → sites web, sur une ville et un rayon.

Usage (depuis le dossier du projet) :
    .venv\\Scripts\\python scripts\\test_sites_reel.py Lille 10
    .venv\\Scripts\\python scripts\\test_sites_reel.py Lille 10 --metiers notaires,avocats --max 50

Lecture seule : base temporaire effacée à la fin, vos données ne sont pas touchées.
Serper n'est utilisé que si une clé existe (coffre Windows ou SERPER_API_KEY).
"""

import argparse
import asyncio
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.base import ouvrir_base  # noqa: E402
from app.registre import metiers as M  # noqa: E402
from app.registre.client import ErreurRegistre  # noqa: E402
from app.registre.recherche import lancer_recherche  # noqa: E402
from app.selection import selectionner, trier  # noqa: E402
from app.sites import serper  # noqa: E402
from app.sites.recherche_sites import chercher_sites  # noqa: E402

ORDRE = ["notaire", "avocat", "expert-comptable", "agent immobilier", "courtier",
         "médecin", "dentiste", "pharmacie", "ingénierie"]


def pourcent(part, total):
    return f"{100 * part / total:.0f} %" if total else "-"


async def principal(args):
    metiers = [m.strip() for m in args.metiers.split(",") if m.strip()]
    cle = serper.lire_cle()
    print(f"Moteur de recherche (Serper) : {'clé trouvée, utilisé' if cle else 'pas de clé, non utilisé'}")
    with tempfile.TemporaryDirectory(prefix="prospecteur-test-") as dossier:
        connexion = ouvrir_base(Path(dossier) / "test.sqlite")
        try:
            debut = time.monotonic()
            registre = await lancer_recherche(connexion, args.ville, args.rayon, metiers)
            t_registre = time.monotonic() - debut

            debut = time.monotonic()
            lot = selectionner(connexion, registre.recherche_id, metiers, taille_lot=args.max)
            t_selection = time.monotonic() - debut
            print(f"\nRegistre : {registre.nb_trouves} cabinets en {t_registre:.0f} s. "
                  f"Sélectionnés : {len(lot)} (au plus {args.max}), par distance puis ancienneté.")
            for raison, nombre in trier(connexion, registre.recherche_id, metiers).ecartes.most_common():
                print(f"  Écartés avant sélection : {nombre} · {raison}")

            sites = await chercher_sites(connexion, registre.recherche_id, cle_serper=cle)
        finally:
            exemples = connexion.execute(
                """SELECT c.nom, c.categorie, s.statut, s.url, s.raison FROM sites s
                   JOIN cabinets c ON c.siren = s.siren ORDER BY s.statut, c.categorie LIMIT 400"""
            ).fetchall()
            connexion.close()

    print(f"\n=== Sites web : {registre.lieu.nom}, rayon {args.rayon} km ===")
    entete = (f"{'Métier':<18}{'Sélect.':>8}{'OSM':>6}{'Serper':>8}{'Deviné':>8}{'Douteux':>9}"
              f"{'Non trouvés':>13}{'TAUX':>7}")
    print(entete)
    print("-" * len(entete))
    total = [0] * 6
    for categorie in ORDRE:
        if categorie not in sites.categories:
            continue
        c = sites.categories[categorie]
        valeurs = (c.selectionnes, c.osm, c.serper, c.devines, c.douteux, c.non_trouves)
        total = [a + b for a, b in zip(total, valeurs)]
        print(f"{categorie:<18}{c.selectionnes:>8}{c.osm:>6}{c.serper:>8}{c.devines:>8}{c.douteux:>9}"
              f"{c.non_trouves:>13}{pourcent(c.osm + c.serper + c.devines, c.selectionnes):>7}")
    print("-" * len(entete))
    print(f"{'Total':<18}{total[0]:>8}{total[1]:>6}{total[2]:>8}{total[3]:>8}{total[4]:>9}{total[5]:>13}"
          f"{pourcent(total[1] + total[2] + total[3], total[0]):>7}")
    print("\nTAUX = sites trouvés et vérifiés (nom ou ville sur la page) / cabinets sélectionnés.")
    print(f"Lieux OpenStreetMap (site ou téléphone) dans la zone : {sites.lieux_osm}")
    print(f"Téléphones fixes repris d'OpenStreetMap : {sites.telephones_osm}")
    print(f"Recherches Serper utilisées : {sites.recherches_serper}")
    print(f"Temps : registre {t_registre:.0f} s · sélection {t_selection:.1f} s · sites {sites.duree:.0f} s")
    for avertissement in registre.avertissements + sites.avertissements:
        print(f"Attention : {avertissement}")

    if args.details:
        print("\nDétail (statut · métier · cabinet · site · raison) :")
        for e in exemples:
            print(f"  {e['statut']:<11}{e['categorie']:<18}{e['nom'][:40]:<41}{e['url'] or '-':<45}{e['raison']}")


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass
    analyse = argparse.ArgumentParser(description="Test réel de la recherche des sites (lecture seule).")
    analyse.add_argument("ville")
    analyse.add_argument("rayon", type=int, help="en km, de 1 à 50")
    analyse.add_argument("--metiers", default=",".join(M.METIERS),
                         help=f"parmi : {', '.join(M.METIERS)}")
    analyse.add_argument("--max", type=int, default=150, help="cabinets sélectionnés (150 par défaut)")
    analyse.add_argument("--details", action="store_true", help="affiche le résultat de chaque cabinet")
    args = analyse.parse_args()
    try:
        asyncio.run(principal(args))
    except (ErreurRegistre, ValueError) as erreur:
        print(f"Arrêt : {erreur}")
        sys.exit(1)


if __name__ == "__main__":
    main()
