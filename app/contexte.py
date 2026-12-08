"""Fiche de contexte d'un cabinet : ce qu'il fait, où, depuis quand, combien ils sont, ses comptes.

Construite sans IA, uniquement avec ce qui est publié. Règle : ne jamais
inventer. Une information absente s'affiche « non publiée ».
L'étape 4 y ajoutera ce que dit le site (présentation, spécialités, équipe).
"""

import sqlite3
from dataclasses import dataclass, field
from datetime import date

from app.registre import metiers as M

NON_PUBLIE = "non publiée"
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
        "septembre", "octobre", "novembre", "décembre"]
# L'INSEE met 1900-01-01 quand la vraie date de création n'est pas connue
DATES_FICTIVES = {"1900-01-01"}


def date_creation_publiee(valeur: str | None) -> str | None:
    """La date AAAA-MM-JJ si elle est publiée et valable, sinon None."""
    if not valeur or valeur in DATES_FICTIVES:
        return None
    try:
        date.fromisoformat(valeur)
    except ValueError:
        return None
    return valeur


def annee_creation(valeur: str | None) -> int | None:
    publiee = date_creation_publiee(valeur)
    return int(publiee[:4]) if publiee else None


def anciennete(valeur: str | None, aujourdhui: date | None = None) -> str:
    publiee = date_creation_publiee(valeur)
    if not publiee:
        return NON_PUBLIE
    jour, aujourdhui = date.fromisoformat(publiee), aujourdhui or date.today()
    ans = aujourdhui.year - jour.year - ((aujourdhui.month, aujourdhui.day) < (jour.month, jour.day))
    duree = "moins d'un an" if ans < 1 else f"{ans} an{'s' if ans > 1 else ''}"
    premier = "1er" if jour.day == 1 else str(jour.day)
    return f"créé le {premier} {MOIS[jour.month - 1]} {jour.year} ({duree})"


def effectif(tranche: str | None, annee: str | None) -> str:
    libelle = M.TRANCHES.get(tranche or "")
    if not libelle:
        return NON_PUBLIE  # NN ou absent : l'INSEE ne publie pas d'effectif
    return f"{libelle} ({annee})" if annee else libelle


def montant(euros: int | None) -> str:
    if euros is None:
        return NON_PUBLIE
    signe, valeur = ("-" if euros < 0 else ""), abs(euros)
    if valeur >= 1_000_000:
        texte = f"{valeur / 1_000_000:.1f} M€".replace(".", ",")
    elif valeur >= 10_000:
        texte = f"{int(valeur / 1000 + 0.5)} k€"  # arrondi usuel (12,5 → 13)
    else:
        texte = f"{valeur:,} €".replace(",", " ")
    return signe + texte


def etablissements(total: int | None, ouverts: int | None) -> str:
    if ouverts is None and total is None:
        return NON_PUBLIE
    if ouverts is None:
        return f"{total} au total"
    texte = f"{ouverts} ouvert{'s' if ouverts > 1 else ''}"
    return texte + (f" ({total} au total)" if total and total != ouverts else "")


@dataclass
class Fiche:
    siren: str
    nom: str
    type_cible: str
    lignes: list[tuple[str, str]] = field(default_factory=list)   # (libellé, valeur)
    source: str = ""
    lu_le: str = ""
    sources_site: list[tuple[str, str]] = field(default_factory=list)   # (ce qui vient du site, page)

    def valeur(self, libelle: str) -> str:
        return dict(self.lignes)[libelle]


def fiche(connexion: sqlite3.Connection, siren: str, recherche_id: int | None = None,
          aujourdhui: date | None = None) -> Fiche:
    """La fiche de contexte d'un cabinet : registre, puis ce que dit son site (étape 4)."""
    c = connexion.execute("SELECT * FROM cabinets WHERE siren = ?", (siren,)).fetchone()
    if c is None:
        raise KeyError(siren)
    etab = connexion.execute(
        """SELECT e.adresse, e.commune, COALESCE(rc.distance_km, e.distance_km) AS distance_km
           FROM etablissements e LEFT JOIN recherche_cabinets rc
                ON rc.siret = e.siret AND rc.recherche_id = ?
           WHERE e.siren = ? ORDER BY rc.recherche_id IS NULL LIMIT 1""",
        (recherche_id, siren)).fetchone()
    compte = connexion.execute(
        "SELECT annee, chiffre_affaires, resultat_net FROM finances WHERE siren = ? "
        "ORDER BY annee DESC LIMIT 1", (siren,)).fetchone()

    libelle_naf = M.LIBELLES_NAF.get(c["code_naf"] or "")
    activite = c["categorie"] + (f" · {libelle_naf}" if libelle_naf else "")
    if etab:
        distance = f" · à {etab['distance_km']:.1f} km".replace(".", ",") if etab["distance_km"] is not None else ""
        lieu = ", ".join(v for v in (etab["adresse"], etab["commune"]) if v) or NON_PUBLIE
        lieu += distance if lieu != NON_PUBLIE else ""
    else:
        lieu = NON_PUBLIE

    def du_compte(colonne):
        if not compte or compte[colonne] is None:
            return NON_PUBLIE
        return f"{montant(compte[colonne])} ({compte['annee']})"

    lecture = connexion.execute("SELECT * FROM lectures WHERE siren = ?", (siren,)).fetchone()
    specialites = connexion.execute(
        "SELECT specialite, source_url FROM specialites WHERE siren = ? ORDER BY rowid", (siren,)).fetchall()
    sources_site = []
    presentation = equipe = NON_PUBLIE
    if lecture and lecture["presentation"]:
        presentation = f"« {lecture['presentation']} »"
        sources_site.append(("Présentation", lecture["presentation_url"]))
    if lecture and lecture["taille_equipe"] is not None:
        equipe = f"{lecture['taille_equipe']} (« {lecture['equipe_texte']} »)"
        sources_site.append(("Équipe", lecture["equipe_url"]))
    if specialites:
        sources_site += [(f"Spécialité : {s['specialite']}", s["source_url"]) for s in specialites]

    return Fiche(
        siren=siren, nom=c["nom"], type_cible=M.type_cible(c["categorie"]), sources_site=sources_site,
        lignes=[
            ("Activité", activite),
            ("Où", lieu),
            ("Depuis", anciennete(c["date_creation"], aujourdhui)),
            ("Effectif", effectif(c["tranche_effectif"], c["annee_effectif"])),
            ("Établissements", etablissements(c["nombre_etablissements"], c["nombre_etablissements_ouverts"])),
            ("Chiffre d'affaires", du_compte("chiffre_affaires")),
            ("Résultat net", du_compte("resultat_net")),
            ("Présentation (site)", presentation),
            ("Spécialités (site)", ", ".join(s["specialite"] for s in specialites) or NON_PUBLIE),
            ("Équipe (site)", equipe),
        ],
        source=c["source"], lu_le=c["lu_le"],
    )
