"""Téléchargement et import des fichiers officiels dans officiel.sqlite.

Chaque source est trouvée par l'API de data.gouv.fr (le nom du fichier change à chaque
mise à jour), téléchargée par le programme lui-même (adresse data.gouv.fr seulement),
lue en continu et importée en une seule transaction : si quelque chose échoue, l'ancienne
version reste intacte.
"""

import json
import sqlite3
import zlib
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from app.registre.client import USER_AGENT

API_DATAGOUV = "https://www.data.gouv.fr/api/1/datasets/"
HOTES_AUTORISES = {"www.data.gouv.fr", "static.data.gouv.fr"}
JOURS_AVANT_MISE_A_JOUR = 30


@dataclass(frozen=True)
class Source:
    cle: str
    nom: str                 # affiché au CGP et utilisé comme source des informations
    jeu: str                 # identifiant du jeu de données sur data.gouv.fr
    page: str                # page publique (lien « source » des informations)
    producteur: str
    taille_annoncee: str


SANTE = Source(
    "sante", "Annuaire Santé", "69025e6c73d1f9b79ca3c365",
    "https://www.data.gouv.fr/datasets/annuaire-sante-extractions-des-donnees-en-libre-acces-des-professionnels-intervenant-dans-le-systeme-de-sante-rpps",
    "Agence du numérique en santé (RPPS)", "environ 840 Mo")
FINESS = Source(
    "finess", "FINESS", "69fb10fd3d405934d1077e01",
    "https://www.data.gouv.fr/datasets/finess-structures-1",
    "Agence du numérique en santé (FINESS)", "environ 52 Mo")
AVOCATS = Source(
    "avocats", "Annuaire des avocats (CNB)", "6357de8624b187e5486cbef3",
    "https://www.data.gouv.fr/datasets/annuaire-des-avocats-de-france",
    "Conseil national des barreaux", "environ 10 Mo")
SOURCES = {s.cle: s for s in (SANTE, FINESS, AVOCATS)}

# Métier (catégorie du cabinet) → sources utiles
SOURCES_PAR_CATEGORIE = {
    "médecin": ("sante",),
    "dentiste": ("sante",),
    "pharmacie": ("sante", "finess"),
    "avocat": ("avocats",),
}

# Annuaire Santé : professions gardées (code RPPS)
PROFESSIONS = {"10": "Médecin", "40": "Chirurgien-dentiste", "21": "Pharmacien"}
# Secteurs écartés : hôpitaux et cliniques (jamais nos cabinets, fichier plus léger)
SECTEURS_ECARTES = ("Etablissement", "Etab.")
CATEGORIE_OFFICINE = "620"

SCHEMA = """
CREATE TABLE IF NOT EXISTS fichiers (
    source        TEXT PRIMARY KEY,
    url           TEXT NOT NULL,
    date_donnees  TEXT,          -- date de mise à jour du fichier sur data.gouv.fr
    importe_le    TEXT NOT NULL,
    lignes        INTEGER NOT NULL,
    octets_lus    INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS sante (
    rpps TEXT, civilite TEXT, nom TEXT, prenom TEXT, code_profession TEXT, profession TEXT,
    savoir_faire TEXT, mode TEXT, role TEXT, secteur TEXT, siret TEXT, siren TEXT,
    raison_sociale TEXT, enseigne TEXT, adresse TEXT, code_postal TEXT, commune TEXT,
    telephone TEXT, telephone2 TEXT, finess TEXT
);
CREATE INDEX IF NOT EXISTS sante_siren ON sante(siren);
CREATE INDEX IF NOT EXISTS sante_finess ON sante(finess);
CREATE INDEX IF NOT EXISTS sante_cp ON sante(code_postal);
CREATE TABLE IF NOT EXISTS officines (
    finess TEXT, siret TEXT, siren TEXT, nom TEXT, adresse TEXT, code_postal TEXT,
    commune TEXT, telephone TEXT, ouverture TEXT
);
CREATE INDEX IF NOT EXISTS officines_siren ON officines(siren);
CREATE INDEX IF NOT EXISTS officines_cp ON officines(code_postal);
CREATE TABLE IF NOT EXISTS avocats (
    nom TEXT, prenom TEXT, barreau TEXT, structure TEXT, siren TEXT, adresse TEXT,
    code_postal TEXT, ville TEXT, specialites TEXT, date_serment TEXT
);
CREATE INDEX IF NOT EXISTS avocats_siren ON avocats(siren);
CREATE INDEX IF NOT EXISTS avocats_cp ON avocats(code_postal);
"""

COLONNES_GARDEES = {"sante": 20, "officines": 9, "avocats": 10}


class SourceIndisponible(RuntimeError):
    """Le fichier officiel n'a pas pu être trouvé ou téléchargé."""


def chemin_officiel(chemin_base: Path | str) -> Path:
    return Path(chemin_base).parent / "officiel.sqlite"


def ouvrir_officiel(chemin: Path | str) -> sqlite3.Connection:
    chemin = Path(chemin)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    connexion = sqlite3.connect(chemin)
    connexion.row_factory = sqlite3.Row
    connexion.executescript(SCHEMA)
    return connexion


def etat_des_sources(chemin: Path | str, aujourdhui: date | None = None) -> list[dict]:
    """Pour Réglages : chaque source, sa date, son nombre de lignes, s'il faut la mettre à jour."""
    aujourdhui = aujourdhui or date.today()
    lignes = {}
    if Path(chemin).exists():
        connexion = ouvrir_officiel(chemin)
        lignes = {r["source"]: dict(r) for r in connexion.execute("SELECT * FROM fichiers")}
        connexion.close()
    etat = []
    for s in SOURCES.values():
        f = lignes.get(s.cle)
        age = (aujourdhui - date.fromisoformat(f["importe_le"][:10])).days if f else None
        etat.append({
            "cle": s.cle, "nom": s.nom, "producteur": s.producteur, "page": s.page,
            "taille": s.taille_annoncee, "present": bool(f),
            "importe_le": f["importe_le"][:10] if f else None,
            "date_donnees": (f["date_donnees"] or "")[:10] if f else None,
            "lignes": f["lignes"] if f else 0,
            "a_mettre_a_jour": bool(f) and age > JOURS_AVANT_MISE_A_JOUR,
        })
    return etat


def sources_presentes(chemin: Path | str) -> set[str]:
    return {e["cle"] for e in etat_des_sources(chemin) if e["present"]}


# ---------- Trouver le fichier sur data.gouv.fr ----------

def _verifier_adresse(url: str) -> str:
    morceaux = urlsplit(url)
    if morceaux.scheme != "https" or morceaux.hostname not in HOTES_AUTORISES:
        raise SourceIndisponible("Adresse de fichier inattendue : téléchargement refusé.")
    return url


def choisir_ressource(source: Source, ressources: list[dict]) -> dict:
    """Le bon fichier du jeu de données (le plus récent pour FINESS et les avocats)."""
    if source is SANTE:
        bons = [r for r in ressources if "personne-activite" in (r.get("title") or "").lower()]
    elif source is FINESS:
        bons = [r for r in ressources if (r.get("title") or "").lower().startswith("finess-structures")
                and (r.get("title") or "").lower().endswith(".json.gz")]
    else:
        bons = [r for r in ressources if "annuaire-avocats" in (r.get("title") or "").lower()
                and (r.get("format") or "").lower() == "csv"]
    if not bons:
        raise SourceIndisponible(f"{source.nom} : fichier introuvable sur data.gouv.fr.")
    return max(bons, key=lambda r: r.get("last_modified") or "")


async def trouver_fichier(client: httpx.AsyncClient, source: Source) -> dict:
    try:
        reponse = await client.get(API_DATAGOUV + source.jeu + "/")
    except httpx.HTTPError as erreur:
        raise SourceIndisponible(f"{source.nom} : data.gouv.fr ne répond pas ({erreur.__class__.__name__}).") from None
    if reponse.status_code != 200:
        raise SourceIndisponible(f"{source.nom} : data.gouv.fr a répondu par une erreur {reponse.status_code}.")
    ressource = choisir_ressource(source, reponse.json().get("resources") or [])
    _verifier_adresse(ressource["url"])
    return ressource


# ---------- Lecture en continu ----------

def _texte(v) -> str:
    return (v or "").strip() if isinstance(v, str) else ""


def ligne_sante(v: list[str], I: dict[str, int]) -> tuple | None:
    """Une ligne du fichier RPPS → les 20 colonnes gardées, ou None si inutile."""
    def c(nom):
        i = I.get(nom)
        return v[i].strip() if i is not None and i < len(v) else ""
    code = c("Code profession")
    if code not in PROFESSIONS:
        return None
    secteur = c("Libellé secteur d'activité")
    if secteur.startswith(SECTEURS_ECARTES):
        return None
    siret, siren, cp = c("Numéro SIRET site"), c("Numéro SIREN site"), c("Code postal (coord. structure)")
    if not (siret or siren or cp or c("Numéro FINESS site")):
        return None
    adresse = " ".join(x for x in (c("Numéro Voie (coord. structure)"), c("Indice répétition voie (coord. structure)"),
                                   c("Libellé type de voie (coord. structure)"), c("Libellé Voie (coord. structure)")) if x)
    return (c("Identifiant PP"), c("Libellé civilité d'exercice"), c("Nom d'exercice"), c("Prénom d'exercice"),
            code, c("Libellé profession") or PROFESSIONS[code], c("Libellé savoir-faire"), c("Libellé mode exercice"),
            c("Libellé rôle"), secteur, siret, siren or siret[:9], c("Raison sociale site"),
            c("Enseigne commerciale site"), adresse, cp, c("Libellé commune (coord. structure)"),
            c("Téléphone (coord. structure)"), c("Téléphone 2 (coord. structure)"), c("Numéro FINESS site"))


def officine(pmej: dict) -> list[tuple]:
    """Les pharmacies d'officine ouvertes d'une entité juridique FINESS."""
    lignes = []
    siren_pm = _texte((pmej.get("informationsGeneralesPMEJ") or {}).get("siren"))
    for e in pmej.get("ege") or []:
        if e.get("categorieentiteGeographiqueExercice") != CATEGORIE_OFFICINE:
            continue
        ig = e.get("informationsGeneralesEGE") or {}
        if ig.get("dateFermeture") or e.get("etatObjet") == "I":
            continue
        adresse = next(iter(e.get("adresse") or []), {}) or {}
        telephone = next((_texte((ct.get("telecom") or {}).get("telephone"))
                          for ct in e.get("contact") or [] if _texte((ct.get("telecom") or {}).get("telephone"))), "")
        siret = _texte(ig.get("siret"))
        lignes.append((_texte(ig.get("numFinessEge")), siret, siret[:9] or siren_pm,
                       _texte(ig.get("nomEgeLong")) or _texte(ig.get("nomEgeCourt")),
                       _texte(adresse.get("ligneQuatre")), _texte(adresse.get("codePostal")),
                       _texte(adresse.get("ligneAcheminement")), telephone, _texte(ig.get("dateOuverture"))))
    return lignes


def ligne_avocat(champs: list[str]) -> tuple | None:
    if len(champs) < 14:
        return None
    c = [x.strip() for x in champs]
    if not (c[1] and c[2]):
        return None
    specialites = " ; ".join(x for x in c[9:12] if x)
    adresse = " ".join(x for x in c[5:7] if x)
    serment = f"{c[12][:4]}-{c[12][4:6]}-{c[12][6:8]}" if len(c[12]) == 8 and c[12].isdigit() else ""
    siren = c[4] if len(c[4]) == 9 and c[4].isdigit() else (c[4][:9] if len(c[4]) == 14 and c[4].isdigit() else "")
    return (c[1], c[2], c[0], c[3], siren, adresse, c[7], c[8], specialites, serment)


class LecteurJSON:
    """Lit un à un les objets du tableau « pmej » d'un gros JSON, sans tout charger."""

    def __init__(self, cle: str = "pmej"):
        self.marque = f'"{cle}"'
        self.tampon = ""
        self.dans_tableau = False
        self.fini = False
        self.decodeur = json.JSONDecoder()

    def ajouter(self, texte: str) -> list[dict]:
        if self.fini:
            return []
        self.tampon += texte
        objets = []
        if not self.dans_tableau:
            i = self.tampon.find(self.marque)
            if i < 0:
                self.tampon = self.tampon[-len(self.marque):]
                return objets
            j = self.tampon.find("[", i)
            if j < 0:
                self.tampon = self.tampon[i:]
                return objets
            self.tampon = self.tampon[j + 1:]
            self.dans_tableau = True
        position = 0
        while True:
            while position < len(self.tampon) and self.tampon[position] in " \t\r\n,":
                position += 1
            if position >= len(self.tampon):
                break
            if self.tampon[position] == "]":
                self.fini = True
                break
            try:
                objet, fin = self.decodeur.raw_decode(self.tampon, position)
            except json.JSONDecodeError:
                break      # objet incomplet : attendre la suite
            objets.append(objet)
            position = fin
        self.tampon = self.tampon[position:]
        return objets


# ---------- Import ----------

@dataclass
class BilanImport:
    source: str
    lignes: int = 0
    octets: int = 0
    date_donnees: str | None = None


async def importer(source_cle: str, chemin: Path | str, *,
                   transport: httpx.AsyncBaseTransport | None = None, progres=None) -> BilanImport:
    """Télécharge la source et remplace son contenu dans officiel.sqlite.

    progres(octets_lus), si donné, est appelé régulièrement (affichage dans Réglages)."""
    source = SOURCES[source_cle]
    bilan = BilanImport(source_cle)
    connexion = ouvrir_officiel(chemin)
    try:
        async with httpx.AsyncClient(transport=transport, headers={"User-Agent": USER_AGENT},
                                     timeout=httpx.Timeout(60.0, connect=15.0), follow_redirects=False) as client:
            ressource = await trouver_fichier(client, source)
            bilan.date_donnees = ressource.get("last_modified")
            table = {"sante": "sante", "finess": "officines", "avocats": "avocats"}[source_cle]
            connexion.execute("BEGIN")
            connexion.execute(f"DELETE FROM {table}")
            marques = "?, " * (COLONNES_GARDEES[table] - 1) + "?"
            requete = f"INSERT INTO {table} VALUES ({marques})"
            try:
                async with client.stream("GET", ressource["url"]) as reponse:
                    if reponse.status_code != 200:
                        raise SourceIndisponible(
                            f"{source.nom} : téléchargement refusé (erreur {reponse.status_code}).")
                    if source_cle == "sante":
                        await _importer_sante(reponse, connexion, requete, bilan, progres)
                    elif source_cle == "finess":
                        await _importer_finess(reponse, connexion, requete, bilan, progres)
                    else:
                        await _importer_avocats(reponse, connexion, requete, bilan, progres)
            except httpx.HTTPError as erreur:
                raise SourceIndisponible(
                    f"{source.nom} : téléchargement interrompu ({erreur.__class__.__name__}).") from None
            if bilan.lignes == 0:
                raise SourceIndisponible(f"{source.nom} : fichier vide ou format inattendu.")
            connexion.execute("INSERT OR REPLACE INTO fichiers VALUES (?, ?, ?, ?, ?, ?)",
                              (source_cle, ressource["url"], bilan.date_donnees,
                               datetime.now().isoformat(timespec="seconds"), bilan.lignes, bilan.octets))
            connexion.commit()
    except BaseException:
        if connexion.in_transaction:
            connexion.rollback()
        raise
    finally:
        connexion.close()
    return bilan


async def _importer_sante(reponse, connexion, requete, bilan, progres):
    I = None
    paquet = []
    async for ligne in reponse.aiter_lines():
        bilan.octets += len(ligne) + 1
        v = ligne.rstrip("\r\n").split("|")
        if I is None:
            I = {nom.strip(): i for i, nom in enumerate(v)}
            if "Code profession" not in I:
                raise SourceIndisponible("Annuaire Santé : format inattendu (colonnes inconnues).")
            continue
        t = ligne_sante(v, I)
        if t:
            paquet.append(t)
        if len(paquet) >= 5000:
            connexion.executemany(requete, paquet)
            bilan.lignes += len(paquet)
            paquet.clear()
            if progres:
                progres(bilan.octets)
    connexion.executemany(requete, paquet)
    bilan.lignes += len(paquet)


async def _importer_finess(reponse, connexion, requete, bilan, progres):
    gz = zlib.decompressobj(16 + zlib.MAX_WBITS)
    lecteur = LecteurJSON("pmej")
    import codecs
    decodeur = codecs.getincrementaldecoder("utf-8")()
    async for morceau in reponse.aiter_bytes():
        bilan.octets += len(morceau)
        texte = decodeur.decode(gz.decompress(morceau))
        for pmej in lecteur.ajouter(texte):
            lignes = officine(pmej)
            connexion.executemany(requete, lignes)
            bilan.lignes += len(lignes)
        if progres:
            progres(bilan.octets)
    for pmej in lecteur.ajouter(decodeur.decode(gz.flush(), final=True)):
        lignes = officine(pmej)
        connexion.executemany(requete, lignes)
        bilan.lignes += len(lignes)


async def _importer_avocats(reponse, connexion, requete, bilan, progres):
    brut = await reponse.aread()
    bilan.octets = len(brut)
    try:
        texte = brut.decode("utf-8")
    except UnicodeDecodeError:
        texte = brut.decode("cp1252", errors="replace")      # « ASCII étendu ANSI » selon le CNB
    lignes = texte.splitlines()
    if not lignes or "avNom" not in lignes[0]:
        raise SourceIndisponible("Annuaire des avocats : format inattendu (colonnes inconnues).")
    paquet = [t for t in (ligne_avocat(l.split(";")) for l in lignes[1:]) if t]
    connexion.executemany(requete, paquet)
    bilan.lignes = len(paquet)
    if progres:
        progres(bilan.octets)
