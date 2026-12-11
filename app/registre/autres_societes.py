"""Les autres sociétés dirigées par les dirigeants d'un cabinet (SCI, holding, autres cabinets).

API Recherche d'entreprises, recherche par dirigeant (nom + prénoms), même limite de débit
que le reste du registre. Correspondance SÛRE seulement : même nom ET même premier prénom
d'un dirigeant « personne physique », et siège dans le même département que le cabinet.
Aucune date de naissance n'est lue ni gardée. Dirigeants protégés : jamais cherchés.
"""

import re
import sqlite3
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime

import httpx

from app.registre.client import ErreurRegistre, Rythme, nouveau_client, obtenir
from app.registre.metiers import est_role_de_controle
from app.registre.recherche import SOURCE_REGISTRE

URL_SEARCH = "https://recherche-entreprises.api.gouv.fr/search"
PAR_CABINET = 2              # décideurs cherchés par cabinet
PAR_PAGE = 25

# Libellés courts pour la phrase de contexte (le reste : code NAF affiché tel quel)
NATURES = {"6540": "SCI", "6541": "SCI", "6542": "SCI", "5499": "SARL", "5710": "SAS", "5720": "SASU",
           "6588": "société civile", "6599": "société civile", "1000": "entreprise individuelle"}
NAF_COURTS = {
    "64.20Z": "holding", "70.10Z": "holding (siège social)", "68.20A": "location de logements",
    "68.20B": "location de biens immobiliers", "68.10Z": "marchand de biens", "68.32A": "administration d'immeubles",
    "69.10Z": "activités juridiques", "69.20Z": "expertise comptable", "68.31Z": "agence immobilière",
    "66.19B": "intermédiaire financier", "86.21Z": "médecine générale", "86.22C": "médecine spécialisée",
    "86.23Z": "dentaire", "47.73Z": "pharmacie", "71.12B": "ingénierie", "70.22Z": "conseil",
    "01.21Z": "viticulture", "55.10Z": "hôtellerie",
}


def normaliser(texte: str | None) -> str:
    sans = unicodedata.normalize("NFKD", texte or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z]+", " ", sans).strip()


def premier_prenom(prenoms: str | None) -> str:
    return (normaliser(prenoms).split() or [""])[0]


def cle_personne(nom: str | None, prenoms: str | None) -> str:
    return f"{normaliser(nom)}|{premier_prenom(prenoms)}"


def departement(code_postal: str | None) -> str | None:
    cp = (code_postal or "").strip()
    if len(cp) != 5 or not cp.isdigit():
        return None
    if cp.startswith("97"):
        return cp[:3]
    if cp.startswith("20"):            # Corse : 2A ou 2B, inconnu depuis le seul code postal
        return "2A" if cp < "20200" else "2B"
    return cp[:2]


def libelle_activite(nature: str | None, naf: str | None) -> str:
    if naf in ("64.20Z", "70.10Z"):
        return NAF_COURTS[naf]
    if nature in ("6540", "6541", "6542"):
        return "SCI"
    return NAF_COURTS.get(naf or "", f"activité {naf}" if naf else "activité non publiée")


@dataclass
class BilanAutres:
    personnes: int = 0
    deja_faites: int = 0
    societes: int = 0
    requetes: int = 0
    avertissements: list[str] = field(default_factory=list)


def _a_chercher(connexion, recherche_id):
    lignes = connexion.execute(
        """SELECT d.siren, d.nom, d.prenoms, d.qualite, MIN(e.code_postal) AS code_postal
           FROM selections s JOIN dirigeants d ON d.siren = s.siren
           LEFT JOIN etablissements e ON e.siren = s.siren
           WHERE s.recherche_id = ? AND d.type = 'personne' AND d.protege = 0
             AND d.nom IS NOT NULL AND d.prenoms IS NOT NULL
           GROUP BY d.id ORDER BY s.rang, d.id""", (recherche_id,)).fetchall()
    par_cabinet: dict[str, int] = {}
    choisis = []
    for l in lignes:
        if est_role_de_controle(l["qualite"]):
            continue   # commissaire aux comptes, liquidateur… : pas un dirigeant du cabinet
        if par_cabinet.get(l["siren"], 0) >= PAR_CABINET:
            continue
        par_cabinet[l["siren"]] = par_cabinet.get(l["siren"], 0) + 1
        choisis.append(l)
    return choisis


def correspond(resultat: dict, cle: str, dep: str | None) -> dict | None:
    """Le dirigeant du résultat qui correspond sûrement à la personne, ou None."""
    siege = resultat.get("siege") or {}
    dep_siege = siege.get("departement") or departement(siege.get("code_postal"))
    if not dep or dep_siege != dep:
        return None
    for d in resultat.get("dirigeants") or []:
        if d.get("type_dirigeant") == "personne physique" and cle_personne(d.get("nom"), d.get("prenoms")) == cle:
            return d
    return None


async def chercher_autres_societes(connexion: sqlite3.Connection, recherche_id: int, *,
                                   transport: httpx.AsyncBaseTransport | None = None,
                                   rythme: Rythme | None = None) -> BilanAutres:
    bilan = BilanAutres()
    rythme = rythme or Rythme(6)
    async with nouveau_client(transport) as client:
        for p in _a_chercher(connexion, recherche_id):
            cle = cle_personne(p["nom"], p["prenoms"])
            if connexion.execute("SELECT 1 FROM autres_societes_cherchees WHERE siren_cabinet = ? AND cle_personne = ?",
                                 (p["siren"], cle)).fetchone():
                bilan.deja_faites += 1
                continue
            bilan.personnes += 1
            dep = departement(p["code_postal"])
            params = {"nom_personne": p["nom"], "prenoms_personne": p["prenoms"].split()[0],
                      "type_personne": "dirigeant", "per_page": str(PAR_PAGE), "page": "1"}
            if dep:
                params["departement"] = dep
            try:
                reponse = await obtenir(client, rythme, URL_SEARCH, params, "Le registre des entreprises")
                bilan.requetes += 1
            except ErreurRegistre as erreur:
                bilan.avertissements.append(f"{erreur} Recherche des autres sociétés arrêtée pour cette fois.")
                break
            if reponse.status_code != 200:
                bilan.avertissements.append(
                    f"Le registre refuse la recherche par dirigeant (erreur {reponse.status_code}).")
                break
            maintenant = datetime.now().isoformat(timespec="seconds")
            for r in reponse.json().get("results") or []:
                if r.get("siren") == p["siren"] or r.get("etat_administratif") != "A":
                    continue
                d = correspond(r, cle, dep)
                if not d:
                    continue
                curseur = connexion.execute(
                    """INSERT OR IGNORE INTO autres_societes
                       (siren_cabinet, cle_personne, siren, nom, nature_juridique, activite, libelle, date_creation,
                        qualite, departement, source, lu_le)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (p["siren"], cle, r.get("siren"), r.get("nom_complet") or r.get("nom_raison_sociale"),
                     r.get("nature_juridique"), r.get("activite_principale"),
                     libelle_activite(r.get("nature_juridique"), r.get("activite_principale")),
                     r.get("date_creation"), d.get("qualite"), dep, SOURCE_REGISTRE, maintenant))
                bilan.societes += curseur.rowcount
            connexion.execute("INSERT OR REPLACE INTO autres_societes_cherchees VALUES (?, ?, ?)",
                              (p["siren"], cle, maintenant))
            connexion.commit()
    return bilan
