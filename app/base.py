"""Base de données locale (SQLite) : tout reste sur l'ordinateur du CGP.

Chaque ligne garde sa source et sa date de lecture (RGPD).
Des dirigeants, on ne garde que le nom, les prénoms et la qualité :
ni date (ni mois, ni année) de naissance, ni nationalité — en attente d'un avis juridique.
"""

import sqlite3
from pathlib import Path

DOSSIER_DONNEES = Path(__file__).resolve().parents[1] / "donnees"
CHEMIN_PAR_DEFAUT = DOSSIER_DONNEES / "prospecteur.sqlite"

SCHEMA = """
CREATE TABLE IF NOT EXISTS villes (
    requete      TEXT PRIMARY KEY,      -- la ville telle que tapée, simplifiée
    nom          TEXT NOT NULL,
    code_insee   TEXT,
    code_postal  TEXT,
    latitude     REAL NOT NULL,
    longitude    REAL NOT NULL,
    source       TEXT NOT NULL,
    lu_le        TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS recherches (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    ville         TEXT NOT NULL,
    code_insee    TEXT,
    latitude      REAL NOT NULL,
    longitude     REAL NOT NULL,
    rayon_km      INTEGER NOT NULL,
    metiers       TEXT NOT NULL,        -- liste JSON
    lancee_le     TEXT NOT NULL,
    terminee_le   TEXT,
    nb_trouves    INTEGER,
    nb_nouveaux   INTEGER,
    incomplete    INTEGER NOT NULL DEFAULT 0,
    avertissements TEXT,                -- liste JSON
    source        TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS cabinets (
    siren              TEXT PRIMARY KEY,
    nom                TEXT NOT NULL,
    sigle              TEXT,
    categorie          TEXT NOT NULL,   -- notaire, avocat, autre juridique, inconnu, expert-comptable…
    raison_categorie   TEXT NOT NULL,
    courtier_probable  INTEGER NOT NULL DEFAULT 0,
    code_naf           TEXT,
    nature_juridique   TEXT,
    date_creation      TEXT,
    tranche_effectif   TEXT,
    annee_effectif     TEXT,
    categorie_entreprise TEXT,           -- PME, ETI, GE (INSEE)
    annee_categorie_entreprise TEXT,
    nombre_etablissements INTEGER,       -- tous, y compris fermés
    nombre_etablissements_ouverts INTEGER,
    est_avocat         INTEGER,
    liste_idcc         TEXT,            -- liste JSON
    opposition_prospection INTEGER,     -- 1 refus, 0 pas de refus, NULL inconnu (absent du RNE)
    statut_diffusion   TEXT,
    premiere_recherche INTEGER REFERENCES recherches(id),
    source             TEXT NOT NULL,
    source_url         TEXT NOT NULL,
    lu_le              TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS etablissements (
    siret        TEXT PRIMARY KEY,
    siren        TEXT NOT NULL REFERENCES cabinets(siren) ON DELETE CASCADE,
    adresse      TEXT,
    code_postal  TEXT,
    commune      TEXT,
    latitude     REAL,
    longitude    REAL,
    distance_km  REAL,                  -- depuis le centre de la recherche qui l'a trouvé
    est_siege    INTEGER,
    source       TEXT NOT NULL,
    lu_le        TEXT NOT NULL
);

-- Enseignes et noms commerciaux du registre (pour mieux deviner le site), 11/12/2026
-- Métiers ajoutés par le CGP (app/metiers_perso.py) ; supprimé = supprime_le rempli, gardé pour
-- que les cabinets déjà trouvés gardent leur métier et leur groupe.
CREATE TABLE IF NOT EXISTS metiers_perso (
    cle TEXT PRIMARY KEY,
    nom TEXT NOT NULL,
    categorie TEXT NOT NULL UNIQUE,
    groupe TEXT NOT NULL,
    codes TEXT NOT NULL,
    source TEXT NOT NULL,
    cree_le TEXT NOT NULL,
    supprime_le TEXT
);

-- Spécialités ajoutées par le CGP et les cibles qu'il a cochées (app/specialites_perso.py)
CREATE TABLE IF NOT EXISTS specialites_perso (
    id INTEGER PRIMARY KEY,
    nom TEXT NOT NULL UNIQUE,
    cibles TEXT NOT NULL,
    cree_le TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS noms_commerciaux (
    siren        TEXT NOT NULL REFERENCES cabinets(siren) ON DELETE CASCADE,
    nom          TEXT NOT NULL,
    origine      TEXT NOT NULL,         -- enseigne ou nom commercial
    source       TEXT NOT NULL,
    lu_le        TEXT NOT NULL,
    PRIMARY KEY (siren, nom)
);

CREATE TABLE IF NOT EXISTS dirigeants (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    siren         TEXT NOT NULL REFERENCES cabinets(siren) ON DELETE CASCADE,
    type          TEXT NOT NULL,        -- personne ou société
    nom           TEXT,
    prenoms       TEXT,
    qualite       TEXT,
    denomination  TEXT,                 -- pour une société dirigeante
    siren_societe TEXT,
    protege       INTEGER NOT NULL DEFAULT 0,  -- 1 : le dirigeant a refusé la diffusion
    source        TEXT NOT NULL,
    lu_le         TEXT NOT NULL
);

-- Quels cabinets chaque recherche a vus (y compris ceux déjà connus)
CREATE TABLE IF NOT EXISTS recherche_cabinets (
    recherche_id INTEGER NOT NULL REFERENCES recherches(id) ON DELETE CASCADE,
    siren        TEXT NOT NULL REFERENCES cabinets(siren) ON DELETE CASCADE,
    siret        TEXT,
    distance_km  REAL,
    PRIMARY KEY (recherche_id, siren)
);

-- Cabinets retenus pour la suite (sites, lecture…), par lots de 150
CREATE TABLE IF NOT EXISTS selections (
    recherche_id   INTEGER NOT NULL REFERENCES recherches(id) ON DELETE CASCADE,
    siren          TEXT NOT NULL REFERENCES cabinets(siren) ON DELETE CASCADE,
    rang           INTEGER NOT NULL,
    raison         TEXT NOT NULL,       -- ex. « 1,2 km · créé en 1998 » (pas de score affiché)
    selectionne_le TEXT NOT NULL,
    PRIMARY KEY (recherche_id, siren)
);

-- Comptes publiés (chiffre d'affaires, résultat net), une ligne par année
CREATE TABLE IF NOT EXISTS finances (
    siren            TEXT NOT NULL REFERENCES cabinets(siren) ON DELETE CASCADE,
    annee            TEXT NOT NULL,
    chiffre_affaires INTEGER,           -- en euros ; NULL = non publié
    resultat_net     INTEGER,
    source           TEXT NOT NULL,
    lu_le            TEXT NOT NULL,
    PRIMARY KEY (siren, annee)
);

-- Site web de chaque cabinet (un seul, le meilleur trouvé)
CREATE TABLE IF NOT EXISTS sites (
    siren        TEXT PRIMARY KEY REFERENCES cabinets(siren) ON DELETE CASCADE,
    statut       TEXT NOT NULL,         -- trouvé, douteux, non trouvé
    url          TEXT,
    domaine      TEXT,
    source       TEXT,                  -- OpenStreetMap ou moteur de recherche (Serper)
    raison       TEXT,                  -- ce qui a été vérifié ou pourquoi c'est douteux
    lu_le        TEXT NOT NULL
);

-- Étape 4 : lecture du site (une ligne par cabinet lu ; relancer ne relit pas)
CREATE TABLE IF NOT EXISTS lectures (
    siren            TEXT PRIMARY KEY REFERENCES cabinets(siren) ON DELETE CASCADE,
    statut           TEXT NOT NULL,     -- lu, site protégé, robots.txt interdit, ne répond pas
    url_site         TEXT,
    pages            INTEGER NOT NULL DEFAULT 0,
    siren_confirme   INTEGER NOT NULL DEFAULT 0,   -- SIREN trouvé sur le site (mentions légales)
    presentation     TEXT,              -- extrait recopié, 300 caractères au plus
    presentation_url TEXT,
    taille_equipe    INTEGER,
    equipe_texte     TEXT,              -- la phrase ou le décompte qui donne la taille
    equipe_url       TEXT,
    categorie_site   TEXT,              -- notaire / avocat lu sur le site (69.10 « inconnu »)
    lu_le            TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS pages_lues (
    siren       TEXT NOT NULL REFERENCES cabinets(siren) ON DELETE CASCADE,
    url         TEXT NOT NULL,
    statut_http INTEGER,
    lu_le       TEXT NOT NULL,
    PRIMARY KEY (siren, url)
);

CREATE TABLE IF NOT EXISTS personnes (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    siren             TEXT NOT NULL REFERENCES cabinets(siren) ON DELETE CASCADE,
    prenom            TEXT NOT NULL,
    nom               TEXT NOT NULL,
    titre             TEXT,
    decideur          INTEGER NOT NULL DEFAULT 0,
    rang              INTEGER NOT NULL DEFAULT 0,
    confirme_registre INTEGER NOT NULL DEFAULT 0,
    source_url        TEXT NOT NULL,
    extrait           TEXT,
    lu_le             TEXT NOT NULL
);

-- Professionnels d'une structure, d'après les sources officielles (lot B) :
-- Annuaire Santé (RPPS), annuaire des avocats (CNB). Remplacés à chaque rattachement.
CREATE TABLE IF NOT EXISTS professionnels (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    siren       TEXT NOT NULL REFERENCES cabinets(siren) ON DELETE CASCADE,
    identifiant TEXT,                  -- « RPPS 10000000000 »
    civilite    TEXT,
    prenom      TEXT,
    nom         TEXT,
    profession  TEXT,
    specialite  TEXT,                  -- savoir-faire (santé) ou spécialités (avocats)
    role        TEXT,                  -- titulaire, adjoint, associé… / avocat, prête serment en…
    mode        TEXT,                  -- mode d'exercice (santé) ou barreau (avocats)
    source      TEXT NOT NULL,
    source_url  TEXT NOT NULL,
    lu_le       TEXT NOT NULL
);

-- Autres sociétés dirigées par un dirigeant du cabinet (lot B) : correspondance sûre
-- seulement (même nom, même premier prénom, même département). Jamais de date de naissance.
CREATE TABLE IF NOT EXISTS autres_societes (
    siren_cabinet   TEXT NOT NULL REFERENCES cabinets(siren) ON DELETE CASCADE,
    cle_personne    TEXT NOT NULL,       -- « nom|premier prénom » normalisés
    siren           TEXT NOT NULL,
    nom             TEXT,
    nature_juridique TEXT,
    activite        TEXT,                -- code NAF
    libelle         TEXT,                -- SCI, holding, activité…
    date_creation   TEXT,
    qualite         TEXT,
    departement     TEXT,
    source          TEXT NOT NULL,
    lu_le           TEXT NOT NULL,
    PRIMARY KEY (siren_cabinet, cle_personne, siren)
);
CREATE TABLE IF NOT EXISTS autres_societes_cherchees (
    siren_cabinet TEXT NOT NULL REFERENCES cabinets(siren) ON DELETE CASCADE,
    cle_personne  TEXT NOT NULL,
    cherche_le    TEXT NOT NULL,
    PRIMARY KEY (siren_cabinet, cle_personne)
);

-- Corrections saisies par le CGP sur la fiche (lot B) : jamais écrasées par une relance.
CREATE TABLE IF NOT EXISTS saisies (
    siren     TEXT NOT NULL REFERENCES cabinets(siren) ON DELETE CASCADE,
    champ     TEXT NOT NULL,          -- telephone, email, site
    valeur    TEXT NOT NULL,
    saisi_le  TEXT NOT NULL,
    PRIMARY KEY (siren, champ)
);

CREATE TABLE IF NOT EXISTS telephones (
    siren      TEXT NOT NULL REFERENCES cabinets(siren) ON DELETE CASCADE,
    numero     TEXT NOT NULL,           -- « 03 20 00 00 00 »
    type       TEXT NOT NULL,           -- fixe, mobile, numéro spécial
    source_url TEXT NOT NULL,           -- page du site, ou objet OpenStreetMap
    lu_le      TEXT NOT NULL,
    source     TEXT NOT NULL DEFAULT 'site',   -- site ou OpenStreetMap
    douteux    TEXT,                    -- raison (ex. autre région) : caché par défaut ; NULL = sûr
    PRIMARY KEY (siren, numero)
);

CREATE TABLE IF NOT EXISTS emails (
    siren      TEXT NOT NULL REFERENCES cabinets(siren) ON DELETE CASCADE,
    adresse    TEXT NOT NULL,
    statut     TEXT NOT NULL,           -- publiée, générale, deviné (même format)
    prenom     TEXT,                    -- à qui elle est, si on le sait
    nom        TEXT,
    raison     TEXT NOT NULL,
    source_url TEXT,                    -- vide pour une adresse devinée
    lu_le      TEXT NOT NULL,
    verification        TEXT,           -- étape 5 : vérifiée, risquée, invalide, non concluante ; NULL = pas vérifiée
    verification_detail TEXT,
    verifie_par         TEXT,           -- Reoon
    verifie_le          TEXT,
    PRIMARY KEY (siren, adresse)
);

CREATE TABLE IF NOT EXISTS signaux (
    siren      TEXT NOT NULL REFERENCES cabinets(siren) ON DELETE CASCADE,
    signal     TEXT NOT NULL,
    extrait    TEXT,
    source     TEXT NOT NULL,           -- site ou registre
    source_url TEXT,
    lu_le      TEXT NOT NULL,
    PRIMARY KEY (siren, signal)
);

CREATE TABLE IF NOT EXISTS specialites (
    siren      TEXT NOT NULL REFERENCES cabinets(siren) ON DELETE CASCADE,
    specialite TEXT NOT NULL,
    source_url TEXT NOT NULL,
    lu_le      TEXT NOT NULL,
    PRIMARY KEY (siren, specialite)
);

-- Lot A : lien vers le profil LinkedIn d'un décideur, trouvé par Serper.
-- On ne garde QUE l'adresse : la page n'est jamais ouverte ni lue.
CREATE TABLE IF NOT EXISTS liens_linkedin (
    siren      TEXT NOT NULL REFERENCES cabinets(siren) ON DELETE CASCADE,
    prenom     TEXT NOT NULL,
    nom        TEXT NOT NULL,
    url        TEXT,                    -- NULL : cherché, rien de sûr
    source     TEXT NOT NULL,
    lu_le      TEXT NOT NULL,
    PRIMARY KEY (siren, prenom, nom)
);

-- Étapes 7 et 8 : le suivi du CGP. Une relance de recherche ne touche JAMAIS ces tables.
CREATE TABLE IF NOT EXISTS suivi (
    siren       TEXT PRIMARY KEY REFERENCES cabinets(siren) ON DELETE CASCADE,
    statut      TEXT NOT NULL DEFAULT 'À contacter',   -- À contacter, Contacté, RDV pris, Pas intéressé
    date_rdv    TEXT,                   -- AAAA-MM-JJ ou AAAA-MM-JJTHH:MM
    modifie_le  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS notes (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    siren     TEXT NOT NULL REFERENCES cabinets(siren) ON DELETE CASCADE,
    texte     TEXT NOT NULL,
    cree_le   TEXT NOT NULL
);

-- Cabinets retirés par le CGP : seul le SIREN reste, pour qu'une relance ne les remette pas.
CREATE TABLE IF NOT EXISTS exclusions (
    siren       TEXT PRIMARY KEY,
    raison      TEXT NOT NULL,
    retire_le   TEXT NOT NULL
);

-- Réglages simples (ville et site du cabinet, spécialités…). Jamais de clé ici.
CREATE TABLE IF NOT EXISTS reglages (
    cle         TEXT PRIMARY KEY,
    valeur      TEXT,
    modifie_le  TEXT NOT NULL
);

-- Vérifications Reoon consommées (crédits de la clé du CGP)
CREATE TABLE IF NOT EXISTS utilisation_reoon (
    mois          TEXT PRIMARY KEY,     -- AAAA-MM
    verifications INTEGER NOT NULL DEFAULT 0
);

-- Recherches Serper consommées (quota de la clé du CGP)
CREATE TABLE IF NOT EXISTS utilisation_serper (
    mois       TEXT PRIMARY KEY,        -- AAAA-MM
    recherches INTEGER NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_etablissements_siren ON etablissements(siren);
CREATE INDEX IF NOT EXISTS idx_dirigeants_siren ON dirigeants(siren);
"""


# Colonnes ajoutées après coup : une base déjà créée les reçoit à l'ouverture.
COLONNES_AJOUTEES = (
    ("telephones", "source", "TEXT NOT NULL DEFAULT 'site'"),
    ("emails", "verification", "TEXT"),
    ("emails", "verification_detail", "TEXT"),
    ("emails", "verifie_par", "TEXT"),
    ("emails", "verifie_le", "TEXT"),
    ("telephones", "douteux", "TEXT"),
    ("sites", "regles", "TEXT"),    # version des règles (recherche_sites.REGLES_SITES)
)


def _mettre_a_niveau(connexion: sqlite3.Connection) -> None:
    for table, colonne, definition in COLONNES_AJOUTEES:
        existantes = {r[1] for r in connexion.execute(f"PRAGMA table_info({table})")}
        if colonne not in existantes:
            connexion.execute(f"ALTER TABLE {table} ADD COLUMN {colonne} {definition}")
    connexion.commit()


def ouvrir_base(chemin: Path | str | None = None) -> sqlite3.Connection:
    """Ouvre (ou crée) la base. Par défaut : donnees/prospecteur.sqlite."""
    chemin = Path(chemin) if chemin else CHEMIN_PAR_DEFAUT
    chemin.parent.mkdir(parents=True, exist_ok=True)
    connexion = sqlite3.connect(chemin)
    connexion.row_factory = sqlite3.Row
    connexion.execute("PRAGMA foreign_keys = ON")
    connexion.executescript(SCHEMA)
    _mettre_a_niveau(connexion)
    return connexion
