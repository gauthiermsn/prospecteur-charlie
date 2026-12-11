"""Mesure de ce que l'application trouve, par métier (2e test de Toulouse, tests des 5 villes).

Taux sur les cabinets AFFICHÉS (sélectionnés, ni retirés, ni cachés par les règles) :
téléphone (hors « douteux »), e-mail (hors invalide), site sûr, décideur, rattachement aux
annuaires officiels. Et un échantillon au hasard pour le contrôle des faux à la main.
"""

import random
import sqlite3
from collections import Counter, defaultdict
from dataclasses import dataclass, field

from app.personnes import personnes_du_cabinet
from app.selection import motif_d_ecart

ORDRE = ["notaire", "avocat", "autre juridique", "inconnu", "expert-comptable", "agent immobilier", "courtier",
         "médecin", "dentiste", "pharmacie", "ingénierie"]
AVEC_ANNUAIRE = {"avocat", "médecin", "dentiste", "pharmacie"}


@dataclass
class Ligne:
    cabinets: int = 0
    telephone: int = 0
    email: int = 0
    site: int = 0
    decideur: int = 0
    rattache: int = 0
    telephone_par_source: Counter = field(default_factory=Counter)
    email_par_origine: Counter = field(default_factory=Counter)
    site_par_source: Counter = field(default_factory=Counter)


def cabinets_affiches(connexion: sqlite3.Connection, recherche_id: int | None = None) -> list[sqlite3.Row]:
    sql = """SELECT DISTINCT c.* FROM selections s JOIN cabinets c ON c.siren = s.siren
             WHERE c.siren NOT IN (SELECT siren FROM exclusions)"""
    params = ()
    if recherche_id is not None:
        sql += " AND s.recherche_id = ?"
        params = (recherche_id,)
    return [c for c in connexion.execute(sql, params) if not motif_d_ecart(c)]


def taux(connexion: sqlite3.Connection, recherche_id: int | None = None) -> dict[str, Ligne]:
    lignes: dict[str, Ligne] = defaultdict(Ligne)
    for c in cabinets_affiches(connexion, recherche_id):
        s = c["siren"]
        l = lignes[c["categorie"]]
        l.cabinets += 1
        tels = connexion.execute("SELECT source FROM telephones WHERE siren = ? AND douteux IS NULL", (s,)).fetchall()
        if tels:
            l.telephone += 1
            for src in {t[0] for t in tels}:
                l.telephone_par_source[src] += 1
        emails = connexion.execute(
            "SELECT statut FROM emails WHERE siren = ? AND (verification IS NULL OR verification != 'invalide')",
            (s,)).fetchall()
        if emails:
            l.email += 1
            for statut in {e[0] for e in emails}:
                l.email_par_origine[statut] += 1
        site = connexion.execute("SELECT source FROM sites WHERE siren = ? AND statut = 'trouvé'", (s,)).fetchone()
        if site:
            l.site += 1
            l.site_par_source[site[0]] += 1
        if any(p.decideur for p in personnes_du_cabinet(connexion, s)):
            l.decideur += 1
        if connexion.execute("SELECT 1 FROM professionnels WHERE siren = ? LIMIT 1", (s,)).fetchone():
            l.rattache += 1
    return dict(lignes)


def pourcent(part: int, total: int) -> str:
    return f"{round(100 * part / total)} %" if total else "-"


def tableau(lignes: dict[str, Ligne]) -> str:
    """Tableau markdown : une ligne par métier, puis le total."""
    entete = ("| Métier | Cabinets | Téléphone | E-mail | Site sûr | Décideur | Annuaire officiel |\n"
              "|---|---:|---:|---:|---:|---:|---:|")
    rangs = []
    total = Ligne()
    for cat in sorted(lignes, key=lambda c: ORDRE.index(c) if c in ORDRE else 99):
        l = lignes[cat]
        for nom in ("cabinets", "telephone", "email", "site", "decideur", "rattache"):
            setattr(total, nom, getattr(total, nom) + getattr(l, nom))
        annuaire = f"{l.rattache} ({pourcent(l.rattache, l.cabinets)})" if cat in AVEC_ANNUAIRE else "-"
        rangs.append(f"| {cat} | {l.cabinets} | {l.telephone} ({pourcent(l.telephone, l.cabinets)}) | "
                     f"{l.email} ({pourcent(l.email, l.cabinets)}) | {l.site} ({pourcent(l.site, l.cabinets)}) | "
                     f"{l.decideur} ({pourcent(l.decideur, l.cabinets)}) | {annuaire} |")
    rangs.append(f"| **Total** | {total.cabinets} | {total.telephone} ({pourcent(total.telephone, total.cabinets)}) | "
                 f"{total.email} ({pourcent(total.email, total.cabinets)}) | "
                 f"{total.site} ({pourcent(total.site, total.cabinets)}) | "
                 f"{total.decideur} ({pourcent(total.decideur, total.cabinets)}) | {total.rattache} |")
    return "\n".join([entete, *rangs])


def sources(lignes: dict[str, Ligne]) -> str:
    tel, mail, site = Counter(), Counter(), Counter()
    for l in lignes.values():
        tel.update(l.telephone_par_source)
        mail.update(l.email_par_origine)
        site.update(l.site_par_source)
    fmt = lambda c: ", ".join(f"{k} {v}" for k, v in c.most_common()) or "aucun"  # noqa: E731
    return (f"- Téléphones (cabinets, par source) : {fmt(tel)}\n- E-mails (cabinets, par origine) : {fmt(mail)}\n"
            f"- Sites sûrs (par source) : {fmt(site)}")


def echantillon(connexion: sqlite3.Connection, recherche_id: int | None = None, n: int = 20,
                graine: int = 2026) -> list[dict]:
    """n cabinets au hasard parmi ceux qui ont un site, un e-mail ou un téléphone : chaque
    information avec sa source, pour la relire à la main."""
    avec = []
    for c in cabinets_affiches(connexion, recherche_id):
        s = c["siren"]
        infos = []
        site = connexion.execute("SELECT url, source, raison FROM sites WHERE siren = ? AND statut = 'trouvé'",
                                 (s,)).fetchone()
        if site:
            infos.append({"type": "site", "valeur": site["url"], "source": site["source"], "preuve": site["raison"]})
        for t in connexion.execute("SELECT numero, source, source_url FROM telephones WHERE siren = ? "
                                   "AND douteux IS NULL", (s,)):
            infos.append({"type": "téléphone", "valeur": t["numero"], "source": t["source"], "page": t["source_url"]})
        for e in connexion.execute("SELECT adresse, statut, source_url, raison FROM emails WHERE siren = ? "
                                   "AND (verification IS NULL OR verification != 'invalide')", (s,)):
            infos.append({"type": "e-mail", "valeur": e["adresse"], "source": e["statut"], "page": e["source_url"],
                          "preuve": e["raison"]})
        for p in connexion.execute("SELECT prenom, nom, titre, source_url, extrait FROM personnes "
                                   "WHERE siren = ? AND decideur = 1", (s,)):
            infos.append({"type": "décideur (site)", "valeur": f"{p['prenom']} {p['nom']} · {p['titre']}",
                          "source": "site", "page": p["source_url"], "preuve": p["extrait"]})
        if infos:
            etab = connexion.execute("SELECT adresse FROM etablissements WHERE siren = ? LIMIT 1", (s,)).fetchone()
            avec.append({"siren": s, "nom": c["nom"], "categorie": c["categorie"],
                         "adresse": etab["adresse"] if etab else "", "infos": infos})
    random.Random(graine).shuffle(avec)
    return avec[:n]
