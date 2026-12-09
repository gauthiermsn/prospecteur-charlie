"""Rattacher les données officielles (Annuaire Santé, FINESS, avocats du CNB) à nos cabinets.

Le lien doit être SÛR, sinon on ne rattache rien :
1. même SIREN (ou SIRET commençant par le SIREN) ;
2. pharmacies : même numéro FINESS (un pharmacien est relié à son officine) ;
3. sinon, dans le même code postal : même nom de structure (ou enseigne), ou, pour un
   entrepreneur individuel, même nom + prénom de la personne ; et une seule structure
   (ou une seule personne) correspond.
Résultat : téléphones fixes (source « Annuaire Santé » ou « FINESS » + date du fichier) et
professionnels de la structure (table professionnels).
"""

import re
import sqlite3
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from app.lecture.coordonnees import FIXE, normaliser_numero, type_de_numero
from app.officiel.fichiers import (AVOCATS, FINESS, PROFESSION_PAR_CATEGORIE, SANTE, SOURCES, SOURCES_PAR_CATEGORIE,
                                   ouvrir_officiel)

CODE_PROFESSION = PROFESSION_PAR_CATEGORIE
MOTS_VIDES = {"de", "du", "des", "la", "le", "les", "l", "d", "et", "sarl", "selarl", "sas", "sasu", "scp",
              "sel", "selas", "selafa", "scm", "eurl", "sa", "earl", "snc", "societe", "cabinet",
              "docteur", "dr", "me", "maitre", "monsieur", "madame", "mademoiselle", "mme", "mr", "m"}


@dataclass
class BilanRattachement:
    cabinets: int = 0
    rattaches: int = 0
    telephones: int = 0
    professionnels: int = 0
    manquants: set[str] = field(default_factory=set)
    par_source: Counter = field(default_factory=Counter)


def mots(texte: str | None) -> frozenset[str]:
    sans_accents = unicodedata.normalize("NFKD", texte or "").encode("ascii", "ignore").decode()
    return frozenset(m for m in re.split(r"[^a-z0-9]+", sans_accents.lower()) if m and m not in MOTS_VIDES)


def _date(texte: str | None) -> str:
    return (texte or "")[:10]


def cabinets_concernes(connexion: sqlite3.Connection, recherche_id: int | None, sirens: list[str] | None):
    categories = tuple(SOURCES_PAR_CATEGORIE)
    sql = f"""SELECT c.siren, c.nom, c.sigle, c.categorie, c.nature_juridique,
                     GROUP_CONCAT(DISTINCT e.code_postal) AS codes_postaux
              FROM cabinets c LEFT JOIN etablissements e ON e.siren = c.siren
              WHERE c.categorie IN ({','.join('?' * len(categories))})"""
    params: list = list(categories)
    if recherche_id is not None:
        sql += " AND c.siren IN (SELECT siren FROM selections WHERE recherche_id = ?)"
        params.append(recherche_id)
    if sirens is not None:
        sql += f" AND c.siren IN ({','.join('?' * len(sirens))})"
        params += sirens
    return connexion.execute(sql + " GROUP BY c.siren", params).fetchall()


def _par_nom(lignes: list, cab, cle_structure) -> list:
    """Correspondance par nom dans le même code postal, gardée seulement si elle est unique."""
    nom_cabinet = mots(cab["nom"])
    sigle = mots(cab["sigle"])
    if not nom_cabinet:
        return []
    bons = [l for l in lignes
            if (mots(l["_nom_structure"]) in (nom_cabinet, sigle) and mots(l["_nom_structure"]))
            or (mots(l["_enseigne"]) in (nom_cabinet, sigle) and mots(l["_enseigne"]))]
    if not bons and cab["nature_juridique"] == "1000":       # entrepreneur individuel : la personne
        bons = [l for l in lignes if mots(f'{l["_nom"]} {l["_prenom"]}') == nom_cabinet]
        personnes = {(l["_nom"], l["_prenom"]) for l in bons}
        return bons if len(personnes) == 1 else []
    structures = {cle_structure(l) for l in bons}
    return bons if len(structures) == 1 else []


def _enregistrer_telephone(connexion, siren, numero, source, page, date) -> bool:
    numero = normaliser_numero(numero) if numero else None
    if not numero or type_de_numero(numero) != FIXE:          # fixes seulement (décision du 9/12)
        return False
    curseur = connexion.execute(
        "INSERT OR IGNORE INTO telephones (siren, numero, type, source_url, lu_le, source) VALUES (?, ?, ?, ?, ?, ?)",
        (siren, numero, FIXE, page, date, source))
    return curseur.rowcount > 0


def _enregistrer_pro(connexion, siren, p: dict) -> None:
    connexion.execute(
        """INSERT INTO professionnels (siren, identifiant, civilite, prenom, nom, profession, specialite,
                                       role, mode, source, source_url, lu_le)
           VALUES (:siren, :identifiant, :civilite, :prenom, :nom, :profession, :specialite,
                   :role, :mode, :source, :source_url, :lu_le)""", {"siren": siren, **p})


def rattacher(connexion: sqlite3.Connection, officiel: sqlite3.Connection | Path | str,
              recherche_id: int | None = None, sirens: list[str] | None = None) -> BilanRattachement:
    """Rattache les données officielles aux cabinets (d'une recherche, ou d'une liste de SIREN).

    `officiel` : la base de travail (en mémoire, remplie en ligne) ou un chemin."""
    bilan = BilanRattachement()
    cabinets = cabinets_concernes(connexion, recherche_id, sirens)
    if not cabinets:
        return bilan
    a_fermer = not isinstance(officiel, sqlite3.Connection)
    if a_fermer:
        officiel = ouvrir_officiel(officiel)
    fichiers = {r["source"]: r for r in officiel.execute("SELECT * FROM fichiers")}
    try:
        for cab in cabinets:
            bilan.cabinets += 1
            utiles = SOURCES_PAR_CATEGORIE[cab["categorie"]]
            bilan.manquants |= {s for s in utiles if s not in fichiers}
            # On ne remplace que ce que les sources reçues cette fois-ci savent redonner
            noms = [SOURCES[s].nom for s in utiles if s in fichiers]
            if noms:
                connexion.execute(f"DELETE FROM professionnels WHERE siren = ? AND source IN ({','.join('?' * len(noms))})",
                                  (cab["siren"], *noms))
            trouve = False
            if "sante" in fichiers and "sante" in utiles:
                trouve |= _sante(connexion, officiel, cab, fichiers, bilan)
            if "finess" in fichiers and "finess" in utiles:
                trouve |= _finess(connexion, officiel, cab, fichiers["finess"], bilan)
            if "avocats" in fichiers and "avocats" in utiles:
                trouve |= _avocats(connexion, officiel, cab, fichiers["avocats"], bilan)
            bilan.rattaches += int(trouve)
        connexion.commit()
    finally:
        if a_fermer:
            officiel.close()
    return bilan


def _officines_du_cabinet(officiel, cab) -> list:
    return officiel.execute("SELECT * FROM officines WHERE siren = ?", (cab["siren"],)).fetchall()


def _sante(connexion, officiel, cab, fichiers, bilan) -> bool:
    code = CODE_PROFESSION[cab["categorie"]]
    lignes = officiel.execute("SELECT * FROM sante WHERE siren = ? AND code_profession = ?",
                              (cab["siren"], code)).fetchall()
    if not lignes and cab["categorie"] == "pharmacie" and "finess" in fichiers:
        numeros = [o["finess"] for o in _officines_du_cabinet(officiel, cab) if o["finess"]]
        if numeros:
            lignes = officiel.execute(
                f"SELECT * FROM sante WHERE code_profession = ? AND finess IN ({','.join('?' * len(numeros))})",
                (code, *numeros)).fetchall()
    if not lignes:
        candidats = []
        for cp in (cab["codes_postaux"] or "").split(","):
            if cp:
                candidats += officiel.execute("SELECT * FROM sante WHERE code_postal = ? AND code_profession = ?",
                                              (cp, code)).fetchall()
        lignes = _par_nom([_vue_sante(l) for l in candidats], cab,
                          lambda l: (l["siret"], mots(l["_nom_structure"]), l["adresse"]))
    if not lignes:
        return False
    date = _date(fichiers["sante"]["date_donnees"] or fichiers["sante"]["importe_le"])
    vus = set()
    for l in lignes:
        for numero in (l["telephone"], l["telephone2"]):
            if _enregistrer_telephone(connexion, cab["siren"], numero, SANTE.nom, SANTE.page, date):
                bilan.telephones += 1
                bilan.par_source[SANTE.nom] += 1
        if l["rpps"] in vus:
            continue
        vus.add(l["rpps"])
        _enregistrer_pro(connexion, cab["siren"], {
            "identifiant": f"RPPS {l['rpps']}", "civilite": l["civilite"], "prenom": l["prenom"],
            "nom": l["nom"], "profession": l["profession"], "specialite": l["savoir_faire"],
            "role": l["role"], "mode": l["mode"], "source": SANTE.nom, "source_url": SANTE.page, "lu_le": date})
        bilan.professionnels += 1
    return True


def _vue_sante(l) -> dict:
    d = dict(l)
    d.update(_nom_structure=l["raison_sociale"], _enseigne=l["enseigne"], _nom=l["nom"], _prenom=l["prenom"])
    return d


def _finess(connexion, officiel, cab, fichier, bilan) -> bool:
    lignes = _officines_du_cabinet(officiel, cab)
    if not lignes:
        candidats = []
        for cp in (cab["codes_postaux"] or "").split(","):
            if cp:
                candidats += [dict(o, _nom_structure=o["nom"], _enseigne="", _nom="", _prenom="")
                              for o in officiel.execute("SELECT * FROM officines WHERE code_postal = ?", (cp,))]
        lignes = _par_nom(candidats, cab, lambda o: o["finess"])
    if not lignes:
        return False
    date = _date(fichier["date_donnees"] or fichier["importe_le"])
    for o in lignes:
        if _enregistrer_telephone(connexion, cab["siren"], o["telephone"], FINESS.nom, FINESS.page, date):
            bilan.telephones += 1
            bilan.par_source[FINESS.nom] += 1
    return True


def _avocats(connexion, officiel, cab, fichier, bilan) -> bool:
    lignes = officiel.execute("SELECT * FROM avocats WHERE siren = ?", (cab["siren"],)).fetchall()
    if not lignes:
        candidats = []
        for cp in (cab["codes_postaux"] or "").split(","):
            if cp:
                candidats += [dict(a, _nom_structure=a["structure"], _enseigne="", _nom=a["nom"], _prenom=a["prenom"])
                              for a in officiel.execute("SELECT * FROM avocats WHERE code_postal = ?", (cp,))]
        lignes = _par_nom(candidats, cab, lambda a: (mots(a["structure"]), a["adresse"]))
    if not lignes:
        return False
    date = _date(fichier["date_donnees"] or fichier["importe_le"])
    for a in lignes:
        role = "Avocat" + (f", prête serment en {a['date_serment'][:4]}" if a["date_serment"] else "")
        _enregistrer_pro(connexion, cab["siren"], {
            "identifiant": None, "civilite": "Me", "prenom": a["prenom"], "nom": a["nom"],
            "profession": "Avocat", "specialite": a["specialites"], "role": role, "mode": a["barreau"],
            "source": AVOCATS.nom, "source_url": AVOCATS.page, "lu_le": date})
        bilan.professionnels += 1
    return True
