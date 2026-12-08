"""Test réel de l'étape 4 : registre → sélection → sites → lecture, sur une ville et un rayon.

Usage (depuis le dossier du projet), UNIQUEMENT quand Gauthier le demande :
    .venv\\Scripts\\python scripts\\test_lecture_reel.py Lille 10
    .venv\\Scripts\\python scripts\\test_lecture_reel.py Lille 10 --metiers notaires,dentistes --max 50 --details

Lecture seule : base temporaire effacée à la fin. Rien n'est envoyé à personne.
"""

import argparse
import asyncio
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.base import ouvrir_base  # noqa: E402
from app.lecture.lecture_sites import lire_sites  # noqa: E402
from app.registre import metiers as M  # noqa: E402
from app.registre.client import ErreurRegistre  # noqa: E402
from app.registre.recherche import lancer_recherche  # noqa: E402
from app.selection import selectionner  # noqa: E402
from app.sites import serper  # noqa: E402
from app.sites.recherche_sites import chercher_sites  # noqa: E402

ORDRE = ["notaire", "avocat", "expert-comptable", "agent immobilier", "courtier",
         "médecin", "dentiste", "pharmacie", "ingénierie", "inconnu"]
COLONNES = (("Lus", "lus"), ("Protégés", "proteges"), ("Décideur", "avec_decideur"), ("Tél.", "avec_telephone"),
            ("E-mail", "avec_email"), ("Nominatif", "avec_email_nominatif"), ("Présent.", "avec_presentation"),
            ("Spécial.", "avec_specialites"), ("Équipe", "avec_equipe"), ("SIREN", "siren_confirme"))


def pourcent(part, total):
    return f"{100 * part / total:.0f}%" if total else "-"


async def principal(args):
    metiers = [m.strip() for m in args.metiers.split(",") if m.strip()]
    cle = serper.lire_cle()
    print(f"Moteur de recherche (Serper) : {'clé trouvée' if cle else 'pas de clé'}")
    with tempfile.TemporaryDirectory(prefix="prospecteur-test-") as dossier:
        connexion = ouvrir_base(Path(dossier) / "test.sqlite")
        try:
            t0 = time.monotonic()
            registre = await lancer_recherche(connexion, args.ville, args.rayon, metiers)
            t1 = time.monotonic()
            lot = selectionner(connexion, registre.recherche_id, metiers, taille_lot=args.max)
            sites = await chercher_sites(connexion, registre.recherche_id, cle_serper=cle)
            t2 = time.monotonic()
            lecture = await lire_sites(connexion, registre.recherche_id)
            t3 = time.monotonic()
            details = connexion.execute(
                """SELECT c.nom, c.categorie, l.statut, l.pages,
                          (SELECT GROUP_CONCAT(prenom || ' ' || nom || ' (' || titre || ')', ' ; ')
                           FROM personnes p WHERE p.siren = c.siren) AS decideurs,
                          (SELECT GROUP_CONCAT(adresse || ' [' || statut || ']', ' ; ')
                           FROM emails e WHERE e.siren = c.siren) AS emails,
                          (SELECT GROUP_CONCAT(signal, ', ') FROM signaux s WHERE s.siren = c.siren) AS signaux
                   FROM lectures l JOIN cabinets c ON c.siren = l.siren ORDER BY c.categorie, c.nom"""
            ).fetchall() if args.details else []
        finally:
            connexion.close()

    print(f"\n{registre.nb_trouves} cabinets au registre, {len(lot)} sélectionnés, "
          f"{sum(c.osm + c.serper + c.devines for c in sites.categories.values())} sites trouvés.")
    print(f"\n=== Lecture des sites : {registre.lieu.nom}, rayon {args.rayon} km ===")
    entete = f"{'Métier':<18}{'À lire':>7}" + "".join(f"{t:>10}" for t, _ in COLONNES)
    print(entete)
    print("-" * len(entete))
    for categorie in ORDRE:
        if categorie not in lecture.categories:
            continue
        c = lecture.categories[categorie]
        cellules = [f"{getattr(c, a)} {pourcent(getattr(c, a), c.lus)}" if a not in ("lus", "proteges")
                    else str(getattr(c, a)) for _, a in COLONNES]
        print(f"{categorie:<18}{c.a_lire:>7}" + "".join(f"{x:>10}" for x in cellules))
    print("\nPourcentages : sur les sites réellement lus. Protégés : sites anti-robots, jamais contournés.")
    total_pages = sum(c.pages for c in lecture.categories.values())
    print(f"Pages lues : {total_pages} · déjà lus avant : {lecture.deja_lus}")
    print(f"Temps : registre {t1 - t0:.0f} s · sites {t2 - t1:.0f} s · lecture {t3 - t2:.0f} s "
          f"(dont analyse {lecture.duree_analyse:.1f} s)")
    for avertissement in registre.avertissements + sites.avertissements:
        print(f"Attention : {avertissement}")
    for d in details:
        print(f"\n· {d['nom']} ({d['categorie']}) — {d['statut']}, {d['pages']} pages")
        print(f"    décideurs : {d['decideurs'] or '-'}\n    e-mails : {d['emails'] or '-'}\n    signaux : {d['signaux'] or '-'}")


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass
    analyse = argparse.ArgumentParser(description="Test réel de la lecture des sites (lecture seule).")
    analyse.add_argument("ville")
    analyse.add_argument("rayon", type=int, help="en km, de 1 à 50")
    analyse.add_argument("--metiers", default="notaires,avocats,experts-comptables",
                         help=f"parmi : {', '.join(M.METIERS)}")
    analyse.add_argument("--max", type=int, default=150, help="cabinets sélectionnés (150 par défaut)")
    analyse.add_argument("--details", action="store_true", help="affiche ce qui a été lu pour chaque cabinet")
    args = analyse.parse_args()
    try:
        asyncio.run(principal(args))
    except (ErreurRegistre, ValueError) as erreur:
        print(f"Arrêt : {erreur}")
        sys.exit(1)


if __name__ == "__main__":
    main()
