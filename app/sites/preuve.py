"""Preuve qu'un site est bien celui du cabinet (corrections du 2e test de Toulouse).

Avant : un seul mot du nom (ou la ville) sur la page suffisait. Résultat réel :
metropole.toulouse.fr, une page de parking, occitanie.fr… acceptés, avec leurs
e-mails et téléphones. Désormais, il faut une preuve FORTE, sur une même page :
- le SIREN ou le SIRET du cabinet ;
- OU tous les mots forts du nom + le code postal ou la rue du cabinet ;
- OU tous les mots forts du nom + le métier (seulement pour un site proposé par
  OpenStreetMap ou par le moteur de recherche : un domaine deviné par nous exige
  le SIREN ou l'adresse).
« Mots forts » : ni lieu, ni mot courant, ni nom ou prénom très répandu
(app/sites/filtres.py : mots_forts). S'il n'y en a aucun, seul le SIREN prouve.
"""

import re
import sqlite3
from dataclasses import dataclass, field

from app.registre.geocodage import simplifier
from app.sites.filtres import mots_forts

# Le métier écrit sur la page (texte simplifié : minuscules, sans accents).
METIERS = {
    "notaire": r"\bnotai(?:re|res|rial|riale|riaux)\b",
    "avocat": r"\bavocate?s?\b",
    "expert-comptable": r"\bexperts?[ -]comptables?\b|\bexpertise comptable\b",
    "agent immobilier": r"\bagences? immobilieres?\b|\bimmobilier\b|\btransactions? immobilieres?\b",
    "courtier": r"\bcourtiers?\b|\bcourtage\b",
    "médecin": r"\bmedecins?\b|\bdocteur\b|\bcabinet medical\b|\bmedecine\b",
    "dentiste": r"\bdentistes?\b|\bdentaire\b",
    "pharmacie": r"\bpharmac(?:ie|ies|ien|iens|ienne)\b|\bofficine\b",
    "ingénierie": r"\bingenierie\b|\bbureau d etudes?\b|\bingenieurs?\b",
    "autre juridique": r"\bcommissaires? de justice\b|\bhuissiers?\b|\bmandataires? judiciaires?\b"
                       r"|\badministrateurs? judiciaires?\b|\bjuridique\b",
}

TYPES_VOIE = {   # type de voie : ses écritures, en entier ou abrégées (registre : « 11 PL ESQUIROL »)
    "rue": r"rue", "avenue": r"avenue|av", "boulevard": r"boulevard|bd|bld|bvd", "place": r"place|pl",
    "allee": r"allee|allees|all", "allees": r"allees|allee|all", "impasse": r"impasse|imp",
    "chemin": r"chemin|che|ch|chem", "route": r"route|rte", "quai": r"quai|qua", "cours": r"cours|crs",
    "esplanade": r"esplanade|esp", "passage": r"passage|pas", "square": r"square|sq", "voie": r"voie",
    "rond point": r"rond point|rpt", "faubourg": r"faubourg|fbg", "promenade": r"promenade|prom",
    "grande rue": r"grande rue", "parvis": r"parvis", "residence": r"residence|res",
}
_PETITS_MOTS = {"de", "du", "des", "la", "le", "les", "d", "l", "et", "a", "au", "aux", "en", "sur", "saint", "st"}


def _normaliser(texte: str) -> str:
    """Minuscules, sans accents, tout ce qui n'est ni lettre ni chiffre devient une espace."""
    return " " + re.sub(r"[^a-z0-9]+", " ", simplifier(texte or "")).strip() + " "


@dataclass
class Identite:
    """Ce que le registre dit du cabinet, pour reconnaître son site."""
    siren: str
    nom: str
    categorie: str = ""
    sirets: tuple[str, ...] = ()
    codes_postaux: tuple[str, ...] = ()
    adresses: tuple[str, ...] = ()
    communes: tuple[str, ...] = ()
    forts: set[str] = field(default_factory=set)

    def __post_init__(self):
        self.forts = mots_forts(self.nom, self.communes)


def identite(connexion: sqlite3.Connection, siren: str) -> Identite:
    cab = connexion.execute("SELECT nom, categorie FROM cabinets WHERE siren = ?", (siren,)).fetchone()
    etabs = connexion.execute(
        "SELECT siret, adresse, code_postal, commune FROM etablissements WHERE siren = ?", (siren,)).fetchall()
    return Identite(
        siren=siren, nom=cab["nom"], categorie=cab["categorie"],
        sirets=tuple(e["siret"] for e in etabs if e["siret"]),
        codes_postaux=tuple(sorted({e["code_postal"] for e in etabs if e["code_postal"]})),
        adresses=tuple(e["adresse"] for e in etabs if e["adresse"]),
        communes=tuple(sorted({e["commune"] for e in etabs if e["commune"]})))


def _rues(adresse: str) -> list[str]:
    """« 73 RUE DE LA POMME 31000 TOULOUSE » → motifs de recherche de la rue sur une page.
    Le nom seul (« alfonse jourdain ») suffit s'il a au moins deux mots significatifs ;
    sinon il faut le type de voie devant (« rue carmin », « av. parmentier »)."""
    texte = _normaliser(adresse).strip()
    texte = re.sub(r"\b\d{5}\b(?!.*\b\d{5}\b).*$", "", texte).strip()   # sans code postal ni commune
    motifs = []
    for type_, variantes in TYPES_VOIE.items():
        # Le type écrit en entier ou abrégé (corrigé le 15/12/2026 : « PL ESQUIROL » n'était pas reconnu)
        m = re.search(rf"\b(?:{variantes})\b ([a-z0-9 ]+)$", texte)
        if not m:
            continue
        nom_voie = m.group(1).strip()
        significatifs = [w for w in nom_voie.split() if w not in _PETITS_MOTS and len(w) >= 3 and not w.isdigit()]
        if not significatifs or not any(len(w) >= 4 for w in significatifs):
            continue
        motifs.append(rf"\b(?:{variantes}) {re.escape(nom_voie)}\b")
        if len(significatifs) >= 2:
            motifs.append(rf"\b{re.escape(nom_voie)}\b")
        break
    return motifs


def _siren_present(identite: Identite, texte: str) -> bool:
    # « 900 000 101 » accepté, sans coller deux numéros voisins (« SIRET … 00035 – SIREN … »,
    # vu le 11/12/2026 : les chiffres collés ne formaient plus aucun SIREN).
    if not identite.siren:
        return False
    motif = " ?".join(identite.siren)
    return bool(re.search(rf"(?<!\d)(?<!\d ){motif}(?!\d)", texte))


_SIREN_ETIQUETTE = re.compile(r"\b(?:siren|siret|rcs|r\.c\.s\.?|immatricul\w*)\b[^0-9]{0,40}((?:\d ?){9}(?:(?:\d ?){5})?)")


def autre_societe(identite: Identite, texte: str) -> str | None:
    """Le SIREN d'une AUTRE société présenté comme celui du site (test de Vannes, 11/12/2026 :
    « Sarzeau Immobilier » n'est pas « Agence Sarzeau Immobilier »). Les numéros de l'hébergeur ou
    de l'agence web ne comptent pas. None si le SIREN du cabinet est aussi sur la page."""
    from app.lecture.coordonnees import chez_un_prestataire
    t = _normaliser(texte)
    if _siren_present(identite, t):
        return None
    for m in _SIREN_ETIQUETTE.finditer(t):
        numero = re.sub(r"\D", "", m.group(1))
        if len(numero) not in (9, 14) or chez_un_prestataire(t[max(0, m.start() - 400):m.start()]):
            continue
        if numero[:9] != identite.siren:
            return numero[:9]
    return None


def chercher_preuve(identite: Identite, pages: list[tuple[str, str]], *, exigeant: bool = False) -> str | None:
    """pages : [(url, texte de la page)]. La raison de la preuve, ou None s'il n'y en a pas."""
    rues = [m for a in identite.adresses for m in _rues(a)]
    metier = METIERS.get(identite.categorie)
    for url, texte in pages:
        t = _normaliser(texte)
        if _siren_present(identite, t):
            return f"SIREN du cabinet sur le site ({url})"
        if autre_societe(identite, texte):
            return None
        if not identite.forts or not all(f" {m} " in t for m in identite.forts):
            continue
        nom = ", ".join(sorted(identite.forts))
        # Domaine deviné (exigeant) : le code postal seul ne suffit pas, il faut la rue (mesure du
        # 11/12/2026 : le domaine d'une ancienne société appartenait à son repreneur, même commune).
        if not exigeant and any(re.search(rf"(?<!\d){cp}(?!\d)", t) for cp in identite.codes_postaux):
            return f"nom ({nom}) et code postal du cabinet sur la même page ({url})"
        if any(re.search(r, t) for r in rues):
            return f"nom ({nom}) et rue du cabinet sur la même page ({url})"
        if not exigeant and metier and re.search(metier, t):
            return f"nom ({nom}) et métier du cabinet sur la même page ({url})"
    return None


# Pages de parking ou de revente de domaine : jamais le site d'un cabinet.
_PARKING = re.compile(
    r"(?:ce |le )?(?:nom de )?domaine (?:est |peut etre )?(?:a vendre|en vente|parque|reserve|disponible a l achat)"
    r"|this domain (?:is|may be) for sale|domain (?:is )?for sale|buy this domain|domain has been registered"
    r"|this domain is parked|parked (?:free|domain)|sedoparking|domaine en attente|site en cours de reservation"
    r"|ce nom de domaine a ete reserve|vosdomaines")


def page_de_parking(texte: str) -> bool:
    return bool(_PARKING.search(_normaliser(texte)))
