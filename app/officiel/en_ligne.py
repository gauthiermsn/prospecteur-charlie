"""Annuaires officiels interrogés EN LIGNE, seulement pour la zone de la recherche.

Service : API tabulaire de data.gouv.fr (gratuite, sans clé ni inscription ; 100 requêtes
par seconde annoncées, 200 lignes par page au plus). Vérifié le 9 décembre 2026 :
- Annuaire Santé (RPPS) : filtre par code postal et code profession ; ou par plage de codes
  postaux (« __greater » / « __strictly_less », vérifié le 11/12/2026) pour tout un département ;
- FINESS d'Atlasanté : filtre par code postal et catégorie 620 (pharmacie d'officine) ;
- Annuaire des avocats (CNB) : filtre par code postal.
On ne demande que les codes postaux des cabinets choisis. Les lignes reçues vont dans une
base en mémoire, le temps du rattachement : rien n'est écrit sur le disque.
"""

import asyncio
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime

import httpx

from app.officiel.fichiers import (API_DATAGOUV, API_TABULAIRE, AVOCATS, FINESS, PROFESSION_PAR_CATEGORIE, SANTE,
                                   SOURCES, SOURCES_PAR_CATEGORIE, SourceIndisponible, choisir_ressource,
                                   ligne_avocat_api, ligne_officine_api, ligne_sante_api, ouvrir_officiel,
                                   verifier_adresse)
from app.registre.client import ErreurRegistre, Rythme, nouveau_client, obtenir

PAR_SECONDE = 8          # bien en dessous des 100 par seconde annoncés
EN_PARALLELE = 4
TAILLE_PAGE = 200        # maximum accepté par le service
PAGES_MAX = 50           # 10 000 lignes par paquet de codes postaux : au-delà, on renonce (lien pas sûr)
CODES_PAR_REQUETE = 5

# Source → (table, colonne du code postal, filtres fixes, conversion d'une ligne)
TABLES = {
    "sante": ("sante", "Code postal (coord. structure)", ligne_sante_api),
    "finess": ("officines", "adresse_code_postal", ligne_officine_api),
    "avocats": ("avocats", "cbCp", ligne_avocat_api),
}
COLONNES = {"sante": 20, "officines": 9, "avocats": 10}


@dataclass
class Chargement:
    """Résultat : base en mémoire + ce qui s'est passé (pour le journal)."""
    connexion: object = None
    lignes: Counter = field(default_factory=Counter)
    requetes: int = 0
    avertissements: list[str] = field(default_factory=list)


def besoins(cabinets) -> dict[str, dict]:
    """Pour chaque source utile : codes postaux et codes profession à demander."""
    resultat: dict[str, dict] = {}
    for cab in cabinets:
        codes_postaux = {cp for cp in (cab["codes_postaux"] or "").split(",") if cp}
        for cle in SOURCES_PAR_CATEGORIE.get(cab["categorie"], ()):
            b = resultat.setdefault(cle, {"cp": set(), "professions": set()})
            b["cp"] |= codes_postaux
            if cle == "sante":
                b["professions"].add(PROFESSION_PAR_CATEGORIE[cab["categorie"]])
    return resultat


def _filtres(cle: str, codes: list[str], professions: set[str]) -> dict:
    table, colonne_cp, _ = TABLES[cle]
    filtres = {f"{colonne_cp}__in": ",".join(codes)}
    if cle == "sante":
        filtres["Code profession__in"] = ",".join(sorted(professions))
    elif cle == "finess":
        filtres["categ_code__exact"] = "620"
    return filtres


async def _ressource(client, rythme, source) -> dict:
    try:
        reponse = await obtenir(client, rythme, verifier_adresse(API_DATAGOUV + source.jeu + "/"), {}, "data.gouv.fr")
    except ErreurRegistre as erreur:
        raise SourceIndisponible(f"{source.nom} : {erreur}") from None
    if reponse.status_code != 200:
        raise SourceIndisponible(f"{source.nom} : data.gouv.fr a répondu par une erreur {reponse.status_code}.")
    return choisir_ressource(source, reponse.json().get("resources") or [])


async def _page(client, rythme, limite, source, url, filtres, page, chargement) -> tuple[list[dict], int]:
    async with limite:
        try:
            reponse = await obtenir(client, rythme, url, {**filtres, "page": page, "page_size": TAILLE_PAGE},
                                    source.nom)
        except ErreurRegistre as erreur:
            raise SourceIndisponible(f"{source.nom} : {erreur}") from None
    chargement.requetes += 1
    if reponse.status_code != 200:
        raise SourceIndisponible(f"{source.nom} : le service a répondu par une erreur {reponse.status_code} "
                                 f"({reponse.text[:120]}).")
    try:
        donnees = reponse.json()
        return list(donnees["data"]), int((donnees.get("meta") or {}).get("total") or 0)
    except (ValueError, KeyError, TypeError):
        raise SourceIndisponible(f"{source.nom} : réponse au format inattendu.") from None


async def _lignes(client, rythme, limite, source, ressource_id: str, filtres: dict,
                  chargement: Chargement) -> list[dict]:
    """Toutes les pages d'une requête filtrée : la première, puis les autres en parallèle."""
    url = verifier_adresse(f"{API_TABULAIRE}{ressource_id}/data/")
    lignes, total = await _page(client, rythme, limite, source, url, filtres, 1, chargement)
    pages = -(-total // TAILLE_PAGE)
    if pages > PAGES_MAX:
        raise SourceIndisponible(f"{source.nom} : plus de {PAGES_MAX * TAILLE_PAGE} lignes pour {filtres} ; "
                                 "rien n'est rattaché (lien pas sûr sans toutes les lignes).")
    suites = await asyncio.gather(*(_page(client, rythme, limite, source, url, filtres, n, chargement)
                                    for n in range(2, pages + 1)))
    for recues, _ in suites:
        lignes += recues
    return lignes


async def _charger_source(client, rythme, cle: str, besoin: dict, chargement: Chargement) -> None:
    source = SOURCES[cle]
    ressource = await _ressource(client, rythme, source)
    codes = sorted(besoin["cp"])
    paquets = [codes[i:i + CODES_PAR_REQUETE] for i in range(0, len(codes), CODES_PAR_REQUETE)]
    limite = asyncio.Semaphore(EN_PARALLELE)      # requêtes en cours au même moment, toutes pages comprises
    resultats = await asyncio.gather(*(
        _lignes(client, rythme, limite, source, ressource["id"], _filtres(cle, p, besoin["professions"]), chargement)
        for p in paquets))
    table, _, convertir = TABLES[cle]
    vues, gardees = set(), []
    for lignes in resultats:
        for d in lignes:
            if d.get("__id") in vues:
                continue
            vues.add(d.get("__id"))
            t = convertir(d)
            if t:
                gardees.append(t)
    # Tout ou rien : la source n'entre dans la base que si toutes ses requêtes ont abouti
    base = chargement.connexion
    base.executemany(f"INSERT INTO {table} VALUES ({', '.join('?' * COLONNES[table])})", gardees)
    base.execute("INSERT OR REPLACE INTO fichiers VALUES (?, ?, ?, ?, ?, 0)",
                 (cle, source.page, (ressource.get("last_modified") or "")[:10] or None,
                  datetime.now().isoformat(timespec="seconds"), len(gardees)))
    chargement.lignes[cle] = len(gardees)


def plage_du_departement(dep: str) -> tuple[str, str]:
    """Codes postaux d'un département : « 31 » → de 31000 à 31999 (« 20 » : Corse ; « 971 »…)."""
    if len(dep) == 3:
        return f"{dep}00", f"{int(dep) + 1}00"
    return f"{dep}000", f"{int(dep) + 1:02d}000"


async def charger_departements(chargement: Chargement, demandes: set[tuple[str, str]], *,
                               transport: httpx.AsyncBaseTransport | None = None,
                               rythme: Rythme | None = None) -> None:
    """Annuaire Santé : toutes les lignes d'un département pour une profession (filtre sur une
    plage de codes postaux). Sert à rattacher un entrepreneur individuel absent de son code
    postal, avec la garantie de voir tous ses homonymes du département. Un département trop
    grand (plus de 10 000 lignes) est abandonné : on ne rattache rien plutôt que mal."""
    if not demandes:
        return
    source = SOURCES["sante"]
    rythme = rythme or Rythme(PAR_SECONDE)
    base = chargement.connexion
    base.execute("CREATE TABLE IF NOT EXISTS departements_lus (departement TEXT, code_profession TEXT, "
                 "PRIMARY KEY (departement, code_profession))")
    deja = {(r[0], r[1]) for r in base.execute("SELECT departement, code_profession FROM departements_lus")}
    async with nouveau_client(transport) as client:
        try:
            ressource = await _ressource(client, rythme, source)
        except SourceIndisponible as erreur:
            chargement.avertissements.append(str(erreur))
            return
        limite = asyncio.Semaphore(EN_PARALLELE)
        colonne = TABLES["sante"][1]
        for dep, profession in sorted(demandes - deja):
            debut, fin = plage_du_departement(dep)
            filtres = {f"{colonne}__greater": debut, f"{colonne}__strictly_less": fin,
                       "Code profession__exact": profession}
            try:
                lignes = await _lignes(client, rythme, limite, source, ressource["id"], filtres, chargement)
            except SourceIndisponible as erreur:
                chargement.avertissements.append(str(erreur))
                continue
            gardees = [t for t in (ligne_sante_api(d) for d in lignes) if t]
            base.executemany(f"INSERT INTO sante VALUES ({', '.join('?' * COLONNES['sante'])})", gardees)
            base.execute("INSERT OR IGNORE INTO departements_lus VALUES (?, ?)", (dep, profession))
            chargement.lignes["sante (département)"] += len(gardees)


async def charger(cabinets, *, transport: httpx.AsyncBaseTransport | None = None,
                  rythme: Rythme | None = None) -> Chargement:
    """Interroge en ligne les sources utiles aux cabinets donnés (catégorie + codes postaux).

    Une source indisponible est notée dans les avertissements (« <Source> : détail ») ;
    les autres sont chargées quand même."""
    chargement = Chargement(connexion=ouvrir_officiel(":memory:"))
    a_faire = {cle: b for cle, b in besoins(cabinets).items() if b["cp"]}
    if not a_faire:
        return chargement
    rythme = rythme or Rythme(PAR_SECONDE)
    async with nouveau_client(transport) as client:
        for cle, besoin in a_faire.items():
            try:
                await _charger_source(client, rythme, cle, besoin, chargement)
            except SourceIndisponible as erreur:
                chargement.avertissements.append(str(erreur))
    return chargement


__all__ = ["Chargement", "besoins", "charger", "charger_departements", "SANTE", "FINESS", "AVOCATS"]
