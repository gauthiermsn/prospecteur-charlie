"""Sources officielles ouvertes : description, format des lignes, base de travail en mémoire.

Depuis le 9 décembre 2026 (consigne « en ligne »), plus aucun fichier complet n'est
téléchargé : les lignes utiles sont demandées en ligne (app/officiel/en_ligne.py), pour
les seuls codes postaux de la recherche, puis rangées ici dans une base SQLite EN MÉMOIRE
le temps du rattachement. Seules les informations rattachées à un cabinet sont gardées.
"""

import sqlite3
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

API_DATAGOUV = "https://www.data.gouv.fr/api/1/datasets/"
API_TABULAIRE = "https://tabular-api.data.gouv.fr/api/resources/"
HOTES_AUTORISES = {"www.data.gouv.fr", "tabular-api.data.gouv.fr"}


@dataclass(frozen=True)
class Source:
    cle: str
    nom: str                 # affiché au CGP et utilisé comme source des informations
    jeu: str                 # identifiant du jeu de données sur data.gouv.fr
    page: str                # page publique (lien « source » des informations)
    producteur: str
    licence: str


SANTE = Source(
    "sante", "Annuaire Santé", "69025e6c73d1f9b79ca3c365",
    "https://www.data.gouv.fr/datasets/annuaire-sante-extractions-des-donnees-en-libre-acces-des-professionnels-intervenant-dans-le-systeme-de-sante-rpps",
    "Agence du numérique en santé (RPPS)", "Licence Ouverte 2.0")
# FINESS de l'ANS (JSON compressé) : pas interrogeable en ligne. On prend le FINESS publié
# par Atlasanté (portail des ARS), interrogeable, pour relier une pharmacie à son SIRET
# (choix de Gauthier du 9/12/2026). Fichier du 19 mai 2026, sans mise à jour prévue.
FINESS = Source(
    "finess", "FINESS", "5dad52986f44413aca65df95",
    "https://www.data.gouv.fr/datasets/referentiel-finess-t-finess",
    "Atlasanté (agences régionales de santé), données FINESS", "Licence Ouverte 1.0")
AVOCATS = Source(
    "avocats", "Annuaire des avocats (CNB)", "6357de8624b187e5486cbef3",
    "https://www.data.gouv.fr/datasets/annuaire-des-avocats-de-france",
    "Conseil national des barreaux", "Licence Ouverte 2.0")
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
PROFESSION_PAR_CATEGORIE = {"médecin": "10", "dentiste": "40", "pharmacie": "21"}
# Secteurs écartés : hôpitaux et cliniques (jamais nos cabinets)
SECTEURS_ECARTES = ("Etablissement", "Etab.")
CATEGORIE_OFFICINE = "620"

SCHEMA = """
CREATE TABLE IF NOT EXISTS fichiers (
    source        TEXT PRIMARY KEY,
    url           TEXT NOT NULL,
    date_donnees  TEXT,          -- date de mise à jour du fichier sur data.gouv.fr
    importe_le    TEXT NOT NULL, -- date de l'interrogation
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


class SourceIndisponible(RuntimeError):
    """La source officielle ne répond pas ou a changé de format (message commençant par son nom)."""


def ouvrir_officiel(chemin: Path | str = ":memory:") -> sqlite3.Connection:
    """Base de travail (en mémoire par défaut)."""
    if str(chemin) != ":memory:":
        Path(chemin).parent.mkdir(parents=True, exist_ok=True)
    connexion = sqlite3.connect(chemin)
    connexion.row_factory = sqlite3.Row
    connexion.executescript(SCHEMA)
    return connexion


def verifier_adresse(url: str) -> str:
    morceaux = urlsplit(url)
    if morceaux.scheme != "https" or morceaux.hostname not in HOTES_AUTORISES:
        raise SourceIndisponible("Adresse inattendue : requête refusée.")
    return url


def choisir_ressource(source: Source, ressources: list[dict]) -> dict:
    """Le bon fichier du jeu de données (le plus récent pour les avocats)."""
    def titre(r):
        return (r.get("title") or "").lower()
    if source is SANTE:
        bons = [r for r in ressources if "personne-activite" in titre(r)]
    elif source is FINESS:
        # « t-finess.csv » = le référentiel courant ; les autres sont des archives datées
        bons = [r for r in ressources if titre(r) == "t-finess.csv"]
    else:
        bons = [r for r in ressources if "annuaire-avocats" in titre(r) and (r.get("format") or "").lower() == "csv"]
    if not bons:
        raise SourceIndisponible(f"{source.nom} : fichier introuvable sur data.gouv.fr.")
    return max(bons, key=lambda r: r.get("last_modified") or "")


# ---------- Lignes reçues → colonnes gardées ----------

def texte(v) -> str:
    """Valeur reçue (texte, nombre ou vide) → texte."""
    if v is None:
        return ""
    return str(v).strip()


def ligne_sante(v: list[str], I: dict[str, int]) -> tuple | None:
    """Une ligne de l'Annuaire Santé → les 20 colonnes gardées, ou None si inutile."""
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


def ligne_sante_api(d: dict) -> tuple | None:
    """Ligne de l'API tabulaire (dictionnaire) → colonnes gardées."""
    noms = [k for k in d if k != "__id"]
    return ligne_sante([texte(d[k]) for k in noms], {k: i for i, k in enumerate(noms)})


def ligne_officine_api(d: dict) -> tuple | None:
    """Ligne du FINESS d'Atlasanté → officine ouverte, ou None."""
    if texte(d.get("categ_code")) != CATEGORIE_OFFICINE or texte(d.get("etat")).upper() != "ACTUEL":
        return None
    siret = texte(d.get("siret"))
    adresse = " ".join(x for x in (texte(d.get("adresse_num_voie")), texte(d.get("adresse_comp_voie")),
                                   texte(d.get("adresse_type_voie")), texte(d.get("adresse_nom_voie"))) if x)
    return (texte(d.get("finess")), siret, texte(d.get("siren")) or siret[:9], texte(d.get("rs")), adresse,
            texte(d.get("adresse_code_postal")), texte(d.get("adresse_lib_routage")), texte(d.get("telephone")),
            texte(d.get("date_ouverture"))[:10])


def ligne_avocat(champs: list[str]) -> tuple | None:
    """Les 14 colonnes du CNB → les 10 gardées (date de serment AAAAMMJJ)."""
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


COLONNES_AVOCATS = ("NomBarreau", "avNom", "avPrenom", "cbRaisonSociale", "cbSiretSiren", "cbAdresse1", "cbAdresse2",
                    "cbCp", "cbVille", "spLibelle1", "spLibelle2", "spLibelle3", "acDateSerment", "avLang")


def ligne_avocat_api(d: dict) -> tuple | None:
    """Ligne de l'API tabulaire (date de serment déjà au format AAAA-MM-JJ) → colonnes gardées."""
    champs = [texte(d.get(k)) for k in COLONNES_AVOCATS]
    champs[12] = champs[12][:10].replace("-", "")
    return ligne_avocat(champs)
