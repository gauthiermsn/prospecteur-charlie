"""Nettoyage d'une base existante avec les règles du 11 décembre 2026 (2e test de Toulouse).

1. Chaque site « trouvé » est revérifié (preuve forte, app/sites/preuve.py). S'il échoue,
   il passe en « douteux » et tout ce qui venait de lui est retiré : e-mails, téléphones
   du site, personnes, signaux, spécialités, présentation (lecture), liens LinkedIn de
   ces personnes, et la catégorie « confirmée par son site ».
2. Sur les sites gardés : les e-mails d'un autre domaine (ou d'exemple) sont retirés.
3. Les téléphones d'une autre région que le cabinet sont marqués « douteux ».
Rien d'autre n'est touché : suivi, notes, saisies à la main, registre, annuaires officiels.
preparer() ne modifie rien (simulation) ; appliquer() écrit le plan préparé.
"""

import asyncio
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime

import httpx

from app.lecture.coordonnees import _nettoyer, email_du_cabinet, telephone_douteux
from app.registre.client import USER_AGENT
from app.sites.filtres import normaliser_domaine
from app.sites.preuve import identite
from app.sites.recherche_sites import SOURCE_DEVINE
from app.sites.reseau import client_sites
from app.sites.verification import TROUVE, Politesse, verifier

PARALLELES = 8


@dataclass
class Revision:
    siren: str
    nom: str
    url: str
    source: str
    ancienne_raison: str
    statut: str            # trouvé (gardé), douteux ou refusé (retiré)
    raison: str
    a_retirer: dict = field(default_factory=dict)    # table → nombre de lignes venues du site

    @property
    def garde(self) -> bool:
        return self.statut == TROUVE


@dataclass
class Plan:
    revisions: list[Revision] = field(default_factory=list)
    emails_hors_domaine: list[tuple[str, str, str]] = field(default_factory=list)   # siren, adresse, raison
    telephones_douteux: list[tuple[str, str, str]] = field(default_factory=list)    # siren, numéro, raison

    @property
    def retires(self) -> list[Revision]:
        return [r for r in self.revisions if not r.garde]


def _compter_du_site(connexion, siren) -> dict:
    un = lambda sql: connexion.execute(sql, (siren,)).fetchone()[0]  # noqa: E731
    return {
        "e-mails": un("SELECT COUNT(*) FROM emails WHERE siren = ?"),
        "téléphones": un("SELECT COUNT(*) FROM telephones WHERE siren = ? AND source = 'site'"),
        "personnes": un("SELECT COUNT(*) FROM personnes WHERE siren = ?"),
        "signaux": un("SELECT COUNT(*) FROM signaux WHERE siren = ? AND source = 'site'"),
        "spécialités": un("SELECT COUNT(*) FROM specialites WHERE siren = ?"),
    }


async def preparer(connexion: sqlite3.Connection, *, transport_sites: httpx.AsyncBaseTransport | None = None,
                   politesse: Politesse | None = None, paralleles: int = PARALLELES) -> Plan:
    """Revérifie les sites trouvés et prépare la liste des retraits. N'écrit RIEN."""
    plan = Plan()
    politesse = politesse or Politesse()
    sites = connexion.execute(
        """SELECT s.siren, s.url, s.source, s.raison, c.nom FROM sites s JOIN cabinets c ON c.siren = s.siren
           WHERE s.statut = ? ORDER BY c.nom""", (TROUVE,)).fetchall()
    limite = asyncio.Semaphore(paralleles)
    async with client_sites(USER_AGENT, transport_sites) as client:
        async def un(site):
            async with limite:
                verdict = await verifier(client, politesse, site["url"], identite(connexion, site["siren"]),
                                         exigeant=site["source"] == SOURCE_DEVINE)
            r = Revision(site["siren"], site["nom"], site["url"], site["source"] or "", site["raison"] or "",
                         verdict.statut, verdict.raison)
            if not r.garde:
                r.a_retirer = _compter_du_site(connexion, site["siren"])
            return r
        plan.revisions = list(await asyncio.gather(*(un(s) for s in sites)))

    retires = {r.siren for r in plan.retires}
    domaines = {r.siren: r.url for r in plan.revisions if r.garde}
    for e in connexion.execute("SELECT siren, adresse FROM emails ORDER BY siren, adresse"):
        if e["siren"] in retires:
            continue
        if not _nettoyer(e["adresse"]):
            plan.emails_hors_domaine.append((e["siren"], e["adresse"], "adresse d'exemple"))
        elif e["siren"] in domaines and not email_du_cabinet(e["adresse"], normaliser_domaine(domaines[e["siren"]])):
            plan.emails_hors_domaine.append((e["siren"], e["adresse"], "pas sur le domaine du site"))
    for t in connexion.execute(
            """SELECT t.siren, t.numero, GROUP_CONCAT(e.code_postal) AS cps FROM telephones t
               LEFT JOIN etablissements e ON e.siren = t.siren
               WHERE t.douteux IS NULL AND t.source IN ('site', 'OpenStreetMap')
               GROUP BY t.siren, t.numero"""):
        if t["siren"] in retires:
            continue
        raison = telephone_douteux(t["numero"], (t["cps"] or "").split(","))
        if raison:
            plan.telephones_douteux.append((t["siren"], t["numero"], raison))
    return plan


def appliquer(connexion: sqlite3.Connection, plan: Plan) -> dict:
    """Écrit le plan (préparé juste avant, après accord). Une seule transaction."""
    maintenant = datetime.now().isoformat(timespec="seconds")
    compte = {"sites passés en douteux": 0, "e-mails retirés": 0, "téléphones retirés": 0,
              "téléphones marqués douteux": 0, "personnes retirées": 0}
    with connexion:
        for r in plan.retires:
            s = r.siren
            connexion.execute("UPDATE sites SET statut = 'douteux', raison = ?, lu_le = ? WHERE siren = ?",
                              (f"revérifié le {maintenant[:10]} : {r.raison}", maintenant, s))
            compte["sites passés en douteux"] += 1
            noms = connexion.execute("SELECT prenom, nom FROM personnes WHERE siren = ?", (s,)).fetchall()
            for p in noms:
                connexion.execute("DELETE FROM liens_linkedin WHERE siren = ? AND prenom = ? AND nom = ?",
                                  (s, p["prenom"], p["nom"]))
            compte["e-mails retirés"] += connexion.execute("DELETE FROM emails WHERE siren = ?", (s,)).rowcount
            compte["téléphones retirés"] += connexion.execute(
                "DELETE FROM telephones WHERE siren = ? AND source = 'site'", (s,)).rowcount
            compte["personnes retirées"] += connexion.execute("DELETE FROM personnes WHERE siren = ?", (s,)).rowcount
            connexion.execute("DELETE FROM signaux WHERE siren = ? AND source = 'site'", (s,))
            connexion.execute("DELETE FROM specialites WHERE siren = ?", (s,))
            connexion.execute("DELETE FROM lectures WHERE siren = ?", (s,))
            connexion.execute("DELETE FROM pages_lues WHERE siren = ?", (s,))
            connexion.execute(
                "UPDATE cabinets SET categorie = 'inconnu', raison_categorie = 'site du cabinet non confirmé' "
                "WHERE siren = ? AND raison_categorie LIKE 'confirmé par son site%'", (s,))
        for siren, adresse, _ in plan.emails_hors_domaine:
            compte["e-mails retirés"] += connexion.execute(
                "DELETE FROM emails WHERE siren = ? AND adresse = ?", (siren, adresse)).rowcount
        for siren, numero, raison in plan.telephones_douteux:
            compte["téléphones marqués douteux"] += connexion.execute(
                "UPDATE telephones SET douteux = ? WHERE siren = ? AND numero = ?", (raison, siren, numero)).rowcount
    return compte
