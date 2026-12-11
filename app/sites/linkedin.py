"""Lien vers le profil LinkedIn d'un décideur, par le moteur de recherche (Serper).

Seulement si le CGP a une clé Serper. Pour chaque décideur : une recherche
« "Prénom Nom" métier ville site:linkedin.com/in ». On garde le premier lien
linkedin.com/in/… dont le titre contient le prénom ET le nom.

On stocke UNIQUEMENT l'adresse du profil (source Serper, date). La page
LinkedIn n'est JAMAIS ouverte ni lue (ni profil, ni message) : c'est le CGP qui
clique s'il le souhaite. Chaque recherche est comptée dans utilisation_serper.
Relancer ne refait pas les personnes déjà cherchées.
"""

import asyncio
import re
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime
from urllib.parse import urlsplit

import httpx

from app.registre.client import ErreurRegistre, Rythme, nouveau_client
from app.registre.geocodage import simplifier
from app.registre.metiers import est_role_de_controle
from app.sites import serper

SOURCE = "moteur de recherche (Serper)"
MAX_PAR_CABINET = 2

# Le métier tel qu'on l'écrit dans la recherche
METIER_RECHERCHE = {
    "notaire": "notaire", "avocat": "avocat", "expert-comptable": "expert-comptable",
    "agent immobilier": "immobilier", "courtier": "courtier", "médecin": "médecin",
    "dentiste": "dentiste", "pharmacie": "pharmacien", "ingénierie": "ingénieur",
}


@dataclass
class BilanLinkedin:
    personnes: int = 0
    trouves: int = 0
    recherches: int = 0
    deja_cherches: int = 0
    avertissements: list[str] = field(default_factory=list)


def requete(prenom: str, nom: str, categorie: str, ville: str) -> str:
    metier = METIER_RECHERCHE.get(categorie, "")
    morceaux = [f'"{prenom} {nom}"', metier, ville, "site:linkedin.com/in"]
    return " ".join(m for m in morceaux if m)


def _mots(texte: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", simplifier(texte or "")))


def est_un_profil(url: str) -> bool:
    try:
        morceaux = urlsplit(url)
    except ValueError:
        return False
    hote = (morceaux.hostname or "").lower()
    return (morceaux.scheme == "https" and (hote == "linkedin.com" or hote.endswith(".linkedin.com"))
            and re.fullmatch(r"/in/[^/]+/?", morceaux.path or "") is not None)


def choisir(prenom: str, nom: str, resultats: list[tuple[str, str]]) -> str | None:
    """Premier profil linkedin.com/in/ dont le titre contient le prénom et le nom."""
    attendus = _mots(prenom) | _mots(nom)
    for lien, titre in resultats:
        if est_un_profil(lien) and attendus and attendus <= _mots(titre):
            morceaux = urlsplit(lien)
            return f"https://{morceaux.hostname}{morceaux.path}"  # sans paramètres de suivi
    return None


def personnes_a_chercher(connexion: sqlite3.Connection, recherche_id: int) -> list[dict]:
    """Décideurs du site (2 au plus) ; à défaut, dirigeants personnes du registre non protégés."""
    cabinets = connexion.execute(
        """SELECT c.siren, c.categorie, COALESCE(e.commune, r.ville) AS ville
           FROM selections s JOIN cabinets c ON c.siren = s.siren
           JOIN recherches r ON r.id = s.recherche_id
           LEFT JOIN etablissements e ON e.siren = c.siren
           WHERE s.recherche_id = ? GROUP BY c.siren ORDER BY s.rang""", (recherche_id,)).fetchall()
    a_chercher = []
    for cab in cabinets:
        gens = [(p["prenom"], p["nom"]) for p in connexion.execute(
            "SELECT prenom, nom FROM personnes WHERE siren = ? AND decideur = 1 ORDER BY rang DESC",
            (cab["siren"],))]
        if not gens:
            for d in connexion.execute(
                    """SELECT prenoms, nom, qualite FROM dirigeants WHERE siren = ? AND type = 'personne'
                       AND protege = 0 AND nom IS NOT NULL AND prenoms IS NOT NULL ORDER BY id""",
                    (cab["siren"],)):
                if est_role_de_controle(d["qualite"]):
                    continue
                prenom = d["prenoms"].split()[0].split(",")[0].title()
                gens.append((prenom, d["nom"].title()))
        for prenom, nom in gens[:MAX_PAR_CABINET]:
            a_chercher.append({"siren": cab["siren"], "categorie": cab["categorie"],
                               "ville": (cab["ville"] or "").title(), "prenom": prenom, "nom": nom})
    return a_chercher


async def chercher_linkedin(connexion: sqlite3.Connection, recherche_id: int, cle: str | None, *,
                            transport_api: httpx.AsyncBaseTransport | None = None,
                            rythme: Rythme | None = None, sommeil=asyncio.sleep) -> BilanLinkedin:
    """Cherche le lien LinkedIn des décideurs des cabinets sélectionnés. Sans clé : rien."""
    bilan = BilanLinkedin()
    if not cle:
        return bilan
    rythme = rythme or Rythme(5, sommeil=sommeil)
    async with nouveau_client(transport_api) as client:
        for p in personnes_a_chercher(connexion, recherche_id):
            bilan.personnes += 1
            deja = connexion.execute(
                "SELECT 1 FROM liens_linkedin WHERE siren = ? AND prenom = ? AND nom = ?",
                (p["siren"], p["prenom"], p["nom"])).fetchone()
            if deja:
                bilan.deja_cherches += 1
                continue
            try:
                resultats = await serper.rechercher(
                    client, rythme, cle, requete(p["prenom"], p["nom"], p["categorie"], p["ville"]))
            except ErreurRegistre as erreur:
                bilan.avertissements.append(f"{erreur} Recherche LinkedIn arrêtée pour cette fois.")
                break
            bilan.recherches += 1
            serper.compter_recherche(connexion)
            url = choisir(p["prenom"], p["nom"], resultats)
            bilan.trouves += url is not None
            connexion.execute(
                "INSERT OR IGNORE INTO liens_linkedin VALUES (?, ?, ?, ?, ?, ?)",
                (p["siren"], p["prenom"], p["nom"], url, SOURCE, datetime.now().isoformat(timespec="seconds")))
            connexion.commit()
    return bilan
