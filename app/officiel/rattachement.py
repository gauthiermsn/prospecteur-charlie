"""Rattacher les données officielles (Annuaire Santé, FINESS, avocats du CNB) à nos cabinets.

Le lien doit être SÛR, sinon on ne rattache rien :
1. même SIREN (ou SIRET commençant par le SIREN) ;
2. pharmacies : même numéro FINESS (un pharmacien est relié à son officine) ;
3. sinon, dans le même code postal : même nom de structure (ou enseigne), ou, pour un
   entrepreneur individuel, même nom (de naissance OU d'usage, le registre écrit
   « DUMAS (FONTAN) ») + même premier prénom ; et une seule structure (ou une seule
   personne) correspond ;
4. entrepreneur individuel absent de son code postal (Annuaire Santé seulement) : même
   nom + même prénom + même profession dans TOUT le département, si une seule personne
   correspond. Possible seulement si toutes les lignes du département ont été lues
   (en_ligne.charger_departements), sinon un homonyme pourrait manquer.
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
    par_methode: Counter = field(default_factory=Counter)      # SIREN, nom dans le code postal, département…
    echecs: dict[str, str] = field(default_factory=dict)        # siren → pourquoi (Annuaire Santé)


# Pourquoi un cabinet de santé n'est pas rattaché (mesure du 2e test de Toulouse)
ECHEC_HOMONYMES = "plusieurs personnes ou structures correspondent"
ECHEC_ABSENT = "personne à ce nom dans son code postal ni dans le département"
ECHEC_ABSENT_CP = "personne à ce nom dans son code postal (département non consulté)"
ECHEC_SOCIETE = "société : ni son SIREN ni son nom dans son code postal"


def identites_ei(connexion: sqlite3.Connection, cab) -> list[tuple[list[frozenset], list[str]]]:
    """Entrepreneur individuel → [(noms possibles, prénoms dans l'ordre)].
    Le registre écrit « DUMAS (FONTAN) » (deux noms) et plusieurs prénoms (« MARIE JOSE ») ;
    l'Annuaire Santé donne le nom d'exercice et le prénom d'usage (« Marie-José »)."""
    lignes = connexion.execute("SELECT nom, prenoms FROM dirigeants WHERE siren = ? AND type = 'personne'",
                               (cab["siren"],)).fetchall()
    sources = [(l["nom"] or "", l["prenoms"] or "") for l in lignes if l["nom"]]
    if not sources:                                   # « ELISABETH DUMAS (FONTAN) » : prénom puis noms
        m = re.fullmatch(r"\s*(\S+)\s+(.+?)\s*", re.sub(r"\(.*?\)", lambda x: " " + x.group(0), cab["nom"] or ""))
        if m:
            sources = [(m.group(2), m.group(1))]
    resultat = []
    for nom, prenoms in sources:
        dedans = re.findall(r"\(([^)]*)\)", nom)
        dehors = re.sub(r"\([^)]*\)", " ", nom)
        noms = [mots(n) for n in [dehors, *dedans, f"{dehors} {' '.join(dedans)}"] if mots(n)]
        resultat.append((list(dict.fromkeys(noms)), prenoms.split()))
    return resultat


def liberal(ligne) -> bool:
    """Une personne salariée (centre de santé, hôpital, adjoint…) n'est jamais reliée à un
    entrepreneur individuel par son nom : le téléphone serait celui de son employeur
    (test de Bordeaux, 11/12/2026 : dentiste salarié d'un centre mutualiste)."""
    mode = (ligne["mode"] if "mode" in ligne.keys() else "") if not isinstance(ligne, dict) else ligne.get("mode")
    return not str(mode or "").lower().startswith("salari")


def meme_personne(nom: str, prenom: str, identites) -> bool:
    """Nom d'exercice = un des noms du registre ; prénom d'exercice = le premier prénom
    (ou les premiers, accolés : « Marie-José » = « MARIE JOSE »)."""
    nom_l, prenom_l = mots(nom), mots(prenom)
    if not nom_l or not prenom_l:
        return False
    for noms, prenoms in identites:
        if nom_l in noms and any(prenom_l == mots(" ".join(prenoms[:k])) for k in range(1, len(prenoms) + 1)):
            return True
    return False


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


def _par_nom(lignes: list, cab, cle_structure, identites=None, echec: list | None = None) -> list:
    """Correspondance par nom dans le même code postal, gardée seulement si elle est unique.
    echec (liste) reçoit ECHEC_HOMONYMES si plusieurs correspondent."""
    nom_cabinet = mots(cab["nom"])
    sigle = mots(cab["sigle"])
    if not nom_cabinet:
        return []
    bons = [l for l in lignes
            if (mots(l["_nom_structure"]) in (nom_cabinet, sigle) and mots(l["_nom_structure"]))
            or (mots(l["_enseigne"]) in (nom_cabinet, sigle) and mots(l["_enseigne"]))]
    if not bons and cab["nature_juridique"] == "1000":       # entrepreneur individuel : la personne
        bons = [l for l in lignes if liberal(l) and (mots(f'{l["_nom"]} {l["_prenom"]}') == nom_cabinet
                or (identites and meme_personne(l["_nom"], l["_prenom"], identites)))]
        personnes = {(mots(l["_nom"]), mots(l["_prenom"]), l.get("rpps")) for l in bons}
        if len(personnes) > 1 and echec is not None:
            echec.append(ECHEC_HOMONYMES)
        return bons if len(personnes) == 1 else []
    structures = {cle_structure(l) for l in bons}
    if len(structures) > 1 and echec is not None:
        echec.append(ECHEC_HOMONYMES)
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
            utiles = SOURCES_PAR_CATEGORIE.get(cab["categorie"], ())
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


def departement(code_postal: str | None) -> str | None:
    cp = (code_postal or "").strip()
    if not re.fullmatch(r"\d{5}", cp):
        return None
    if cp.startswith("97"):
        return cp[:3]
    if cp.startswith("20"):
        return "20"                       # Corse : 2A et 2B partagent les codes postaux 20xxx
    return cp[:2]


def departements_lus(officiel) -> set[tuple[str, str]]:
    """(département, code profession) dont toutes les lignes de l'Annuaire Santé ont été lues."""
    try:
        return {(r[0], r[1]) for r in officiel.execute("SELECT departement, code_profession FROM departements_lus")}
    except sqlite3.OperationalError:
        return set()


def _sante(connexion, officiel, cab, fichiers, bilan) -> bool:
    code = CODE_PROFESSION[cab["categorie"]]
    lignes = officiel.execute("SELECT * FROM sante WHERE siren = ? AND code_profession = ?",
                              (cab["siren"], code)).fetchall()
    methode = "SIREN ou SIRET"
    echec: list[str] = []
    identites = identites_ei(connexion, cab) if cab["nature_juridique"] == "1000" else None
    if not lignes and cab["categorie"] == "pharmacie" and "finess" in fichiers:
        numeros = [o["finess"] for o in _officines_du_cabinet(officiel, cab) if o["finess"]]
        if numeros:
            methode = "numéro FINESS"
            lignes = officiel.execute(
                f"SELECT * FROM sante WHERE code_profession = ? AND finess IN ({','.join('?' * len(numeros))})",
                (code, *numeros)).fetchall()
    if not lignes:
        candidats = []
        for cp in (cab["codes_postaux"] or "").split(","):
            if cp:
                candidats += officiel.execute("SELECT * FROM sante WHERE code_postal = ? AND code_profession = ?",
                                              (cp, code)).fetchall()
        methode = "nom dans le même code postal"
        lignes = _par_nom([_vue_sante(l) for l in candidats], cab,
                          lambda l: (l["siret"], mots(l["_nom_structure"]), l["adresse"]), identites, echec)
    if not lignes and identites and not echec:
        lignes = _sante_departement(officiel, cab, code, identites, echec)
        methode = "nom et prénom uniques dans le département"
    if not lignes:
        bilan.echecs[cab["siren"]] = echec[0] if echec else (
            ECHEC_SOCIETE if not identites else ECHEC_ABSENT_CP)
        return False
    bilan.par_methode[methode] += 1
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


def _sante_departement(officiel, cab, code, identites, echec: list) -> list:
    """Entrepreneur individuel absent de son code postal : la même personne (nom, prénom,
    profession) ailleurs dans son département, si elle est la seule. Seulement si toutes
    les lignes du département ont été lues (sinon un homonyme pourrait manquer)."""
    deps = {departement(cp) for cp in (cab["codes_postaux"] or "").split(",") if departement(cp)}
    if not deps or not all((d, code) in departements_lus(officiel) for d in deps):
        return []
    bons = [l for l in officiel.execute("SELECT * FROM sante WHERE code_profession = ?", (code,))
            if departement(l["code_postal"]) in deps and meme_personne(l["nom"], l["prenom"], identites)
            and liberal(l)]
    personnes = {l["rpps"] for l in bons}
    if len(personnes) > 1:
        echec.append(ECHEC_HOMONYMES)
        return []
    if not bons:
        echec.append(ECHEC_ABSENT)
    return bons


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


def a_chercher_dans_le_departement(connexion: sqlite3.Connection, bilan: BilanRattachement):
    """Après un premier rattachement : (département, code profession) à lire, et les SIREN
    concernés (entrepreneurs individuels de santé absents de leur code postal, sans homonyme)."""
    demandes, sirens = set(), []
    for siren, raison in bilan.echecs.items():
        if raison != ECHEC_ABSENT_CP:
            continue
        cab = connexion.execute(
            """SELECT c.categorie, GROUP_CONCAT(DISTINCT e.code_postal) AS codes_postaux FROM cabinets c
               LEFT JOIN etablissements e ON e.siren = c.siren WHERE c.siren = ? GROUP BY c.siren""",
            (siren,)).fetchone()
        code = CODE_PROFESSION.get(cab["categorie"]) if cab else None
        deps = {departement(cp) for cp in (cab["codes_postaux"] or "").split(",") if departement(cp)} if cab else set()
        if code and deps:
            demandes |= {(d, code) for d in deps}
            sirens.append(siren)
    return demandes, sirens
