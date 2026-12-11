"""Test réel complet sur une ville (partie 6 du plan corrections-toulouse-2) : la vraie recherche
de l'application (registre, sites, lecture, fiches, annuaires officiels), sur une base TEMPORAIRE.

Usage (depuis le dossier du projet) :
    .venv\\Scripts\\python scripts\\test_ville_reel.py Bordeaux 10
    .venv\\Scripts\\python scripts\\test_ville_reel.py Vannes 20 --garder C:\\temp\\vannes

Lecture seule : vos données ne sont pas touchées. Sans --garder, la base temporaire est
effacée à la fin. L'échantillon de contrôle (vraies données) n'est écrit qu'avec --garder,
dans ce dossier, jamais dans le dépôt.
Les clés Reoon et Serper ne sont PAS utilisées (aucun crédit consommé).
"""

import argparse
import json
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.base import ouvrir_base  # noqa: E402
from app.mesure import echantillon, sources, tableau, taux  # noqa: E402
from app.moteur import Dependances, Moteur  # noqa: E402
from app.registre import metiers as M  # noqa: E402
from app.sites.reseau import TransportPublic  # noqa: E402


class Compteur(httpx.AsyncBaseTransport):
    """Compte les requêtes par service (nom d'hôte), sans rien changer d'autre."""

    def __init__(self, nom: str, compte: Counter, interne: httpx.AsyncBaseTransport | None = None,
                 par_hote: bool = True):
        self.nom, self.compte, self.par_hote = nom, compte, par_hote
        self.interne = interne or httpx.AsyncHTTPTransport()

    async def handle_async_request(self, requete):
        self.compte[requete.url.host if self.par_hote else self.nom] += 1
        return await self.interne.handle_async_request(requete)

    async def aclose(self):
        await self.interne.aclose()


def principal() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("ville")
    parser.add_argument("rayon", type=int)
    parser.add_argument("--metiers", default=",".join(M.METIERS), help="clés de métiers, séparées par des virgules")
    parser.add_argument("--garder", help="dossier où garder la base et l'échantillon (hors du dépôt)")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    metiers = [m.strip() for m in args.metiers.split(",") if m.strip()]

    dossier = Path(args.garder) if args.garder else Path(tempfile.mkdtemp(prefix="prospecteur-ville-"))
    dossier.mkdir(parents=True, exist_ok=True)
    chemin = dossier / "test.sqlite"
    if chemin.exists():
        chemin.unlink()
    compte, sites = Counter(), Counter()
    dep = Dependances(cle_serper=None, cle_reoon=None,
                      transport_api=Compteur("api", compte), transport_officiel=Compteur("officiel", compte),
                      transport_sites=Compteur("sites", sites, TransportPublic(), par_hote=True))
    debut = time.monotonic()
    travail = Moteur().lancer(chemin, args.ville, args.rayon, metiers, dependances=dep)
    dernier = ""
    while travail._fil.is_alive():
        travail.attendre(30)
        etat = " | ".join(f"{e.cle}:{e.etat}{(' ' + e.message) if e.message else ''}" for e in travail.etapes)
        if etat != dernier:
            print(f"[{time.monotonic() - debut:5.0f} s] {etat}", flush=True)
            dernier = etat
    duree = time.monotonic() - debut
    print(f"\n{args.ville} {args.rayon} km : {travail.etat} en {duree / 60:.1f} min"
          + (f" ({travail.erreur})" if travail.erreur else ""))
    for a in travail.avertissements:
        print("  avertissement :", a.splitlines()[0][:200])
    print("\nRequêtes par service :")
    for hote, n in compte.most_common():
        print(f"  {hote} : {n}")
    print(f"  sites des cabinets : {sum(sites.values())} requêtes sur {len(sites)} sites")

    connexion = ouvrir_base(chemin)
    try:
        recherche = connexion.execute("SELECT id, nb_trouves FROM recherches ORDER BY id DESC LIMIT 1").fetchone()
        print(f"\nCabinets listés au registre : {recherche['nb_trouves']}")
        lignes = taux(connexion, recherche["id"])
        print()
        print(tableau(lignes))
        print()
        print(sources(lignes))
        douteux = connexion.execute("SELECT COUNT(*) FROM telephones WHERE douteux IS NOT NULL").fetchone()[0]
        statuts = dict(connexion.execute("SELECT statut, COUNT(*) FROM sites GROUP BY statut").fetchall())
        print(f"- Sites : {statuts} ; téléphones « douteux » (autre région) : {douteux}")
        if args.garder:
            ech = echantillon(connexion, recherche["id"])
            (dossier / "echantillon.json").write_text(json.dumps(ech, ensure_ascii=False, indent=1), encoding="utf-8")
            print(f"\nÉchantillon de contrôle : {len(ech)} cabinets → {dossier / 'echantillon.json'}")
    finally:
        connexion.close()


if __name__ == "__main__":
    principal()
