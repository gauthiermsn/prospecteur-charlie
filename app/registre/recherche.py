"""Une recherche complète : ville → cabinets du registre → base SQLite.

Relancer une recherche n'ajoute que les SIREN nouveaux : les cabinets déjà
connus ne sont pas modifiés (le suivi et les notes du CGP restent intacts).
"""

import json
import sqlite3
import time
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime

import httpx

from app.registre import metiers as M
from app.registre.client import Rythme, nouveau_client
from app.registre.entreprises import CodeRefuse, compter_zone, etablissement_le_plus_proche, lister_zone
from app.registre.geocodage import Lieu, geocoder

SOURCE_REGISTRE = "API Recherche d'entreprises (recherche-entreprises.api.gouv.fr)"
URL_FICHE = "https://annuaire-entreprises.data.gouv.fr/entreprise/{siren}"
REQUETES_PAR_SECONDE = 6
RAYON_MAX = 50


@dataclass
class BilanCategorie:
    nombre: int = 0
    nouveaux: int = 0
    refus: int = 0             # opposition à la prospection
    refus_inconnu: int = 0     # absent du registre national des entreprises
    tailles: Counter = field(default_factory=Counter)
    courtiers_probables: int = 0


@dataclass
class Bilan:
    recherche_id: int
    lieu: Lieu
    rayon_km: int
    categories: dict[str, BilanCategorie] = field(default_factory=lambda: defaultdict(BilanCategorie))
    duree_famille: dict[str, float] = field(default_factory=dict)
    requetes_famille: dict[str, int] = field(default_factory=dict)
    cesses: int = 0              # unité légale fermée
    sans_etablissement_actif: int = 0
    hors_rayon: int = 0          # établissements actifs, mais tous hors du cercle
    incomplete: bool = False
    avertissements: list[str] = field(default_factory=list)
    duree_totale: float = 0.0
    requetes_totales: int = 0

    @property
    def nb_trouves(self) -> int:
        return sum(c.nombre for c in self.categories.values())

    @property
    def ecartes(self) -> int:
        return self.cesses + self.sans_etablissement_actif + self.hors_rayon

    @property
    def nb_nouveaux(self) -> int:
        return sum(c.nouveaux for c in self.categories.values())


def _maintenant() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _enregistrer_cabinet(connexion, entreprise, categorie, raison, courtier, etab, distance,
                         recherche_id) -> bool:
    """Ajoute le cabinet s'il est nouveau. Renvoie True s'il a été ajouté."""
    siren = entreprise["siren"]
    lu_le = _maintenant()
    complements = entreprise.get("complements") or {}
    opposition = entreprise.get("opposition_diffusion_commerciale")
    curseur = connexion.execute(
        """INSERT OR IGNORE INTO cabinets (siren, nom, sigle, categorie, raison_categorie,
           courtier_probable, code_naf, nature_juridique, date_creation, tranche_effectif,
           annee_effectif, categorie_entreprise, annee_categorie_entreprise, nombre_etablissements,
           nombre_etablissements_ouverts, est_avocat, liste_idcc, opposition_prospection,
           statut_diffusion, premiere_recherche, source, source_url, lu_le)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            siren, entreprise.get("nom_complet") or entreprise.get("nom_raison_sociale") or siren,
            entreprise.get("sigle"), categorie, raison, int(courtier),
            entreprise.get("activite_principale"), entreprise.get("nature_juridique"),
            entreprise.get("date_creation"), entreprise.get("tranche_effectif_salarie"),
            entreprise.get("annee_tranche_effectif_salarie"), entreprise.get("categorie_entreprise"),
            entreprise.get("annee_categorie_entreprise"), _entier(entreprise.get("nombre_etablissements")),
            _entier(entreprise.get("nombre_etablissements_ouverts")),
            None if complements.get("est_avocat") is None else int(bool(complements.get("est_avocat"))),
            json.dumps(M._idcc_du_cabinet(entreprise)),
            None if opposition is None else int(bool(opposition)),
            entreprise.get("statut_diffusion"), recherche_id,
            SOURCE_REGISTRE, URL_FICHE.format(siren=siren), lu_le,
        ),
    )
    nouveau = curseur.rowcount == 1
    if nouveau:
        connexion.execute(
            "INSERT OR IGNORE INTO etablissements VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                etab.get("siret"), siren, etab.get("adresse"), etab.get("code_postal"),
                etab.get("libelle_commune"), float(etab["latitude"]), float(etab["longitude"]),
                round(distance, 2), int(bool(etab.get("est_siege"))), SOURCE_REGISTRE, lu_le,
            ),
        )
        for origine, nom in _noms_commerciaux(etab, entreprise.get("siege")):
            connexion.execute("INSERT OR IGNORE INTO noms_commerciaux VALUES (?, ?, ?, ?, ?)",
                              (siren, nom, origine, SOURCE_REGISTRE, lu_le))
        for dirigeant in entreprise.get("dirigeants") or []:
            _enregistrer_dirigeant(connexion, siren, dirigeant, lu_le)
        _enregistrer_finances(connexion, siren, entreprise.get("finances"), lu_le)
    connexion.execute(
        "INSERT OR IGNORE INTO recherche_cabinets VALUES (?, ?, ?, ?)",
        (recherche_id, siren, etab.get("siret"), round(distance, 2)),
    )
    return nouveau


def _entier(valeur):
    try:
        return int(valeur)
    except (TypeError, ValueError):
        return None


def _enregistrer_finances(connexion, siren, finances, lu_le):
    """Chiffre d'affaires et résultat net par année, tels que publiés (rien n'est estimé)."""
    if not isinstance(finances, dict):
        return
    for annee, valeurs in finances.items():
        if not isinstance(valeurs, dict):
            continue
        ca, resultat = _entier(valeurs.get("ca")), _entier(valeurs.get("resultat_net"))
        if ca is None and resultat is None:
            continue
        connexion.execute("INSERT OR IGNORE INTO finances VALUES (?, ?, ?, ?, ?, ?)",
                          (siren, str(annee), ca, resultat, SOURCE_REGISTRE, lu_le))


def _enregistrer_dirigeant(connexion, siren, dirigeant, lu_le):
    """Nom, prénoms et qualité seulement : la date de naissance et la nationalité sont ignorées."""
    if dirigeant.get("type_dirigeant") == "personne morale":
        connexion.execute(
            """INSERT INTO dirigeants (siren, type, qualite, denomination, siren_societe, source, lu_le)
               VALUES (?, 'société', ?, ?, ?, ?, ?)""",
            (siren, dirigeant.get("qualite"), dirigeant.get("denomination"),
             dirigeant.get("siren"), SOURCE_REGISTRE, lu_le),
        )
        return
    nom, prenoms = dirigeant.get("nom"), dirigeant.get("prenoms")
    protege = any("PROTÉGÉ" in (v or "").upper() or "PROTEGE" in (v or "").upper() for v in (nom, prenoms))
    connexion.execute(
        """INSERT INTO dirigeants (siren, type, nom, prenoms, qualite, protege, source, lu_le)
           VALUES (?, 'personne', ?, ?, ?, ?, ?, ?)""",
        (siren, None if protege else nom, None if protege else prenoms,
         dirigeant.get("qualite"), int(protege), SOURCE_REGISTRE, lu_le),
    )


async def lancer_recherche(connexion: sqlite3.Connection, ville: str, rayon_km: int,
                           metiers: list[str], transport: httpx.AsyncBaseTransport | None = None,
                           rythme: Rythme | None = None, progres=None) -> Bilan:
    """Cherche les cabinets des métiers choisis autour de la ville et les enregistre.

    progres(trouves, codes_faits, codes_total), si donné, est appelé après chaque code NAF
    (affichage en direct de l'écran 2)."""
    if not 1 <= rayon_km <= RAYON_MAX:
        raise ValueError(f"Le rayon doit être entre 1 et {RAYON_MAX} km.")
    inconnus = [m for m in metiers if m not in M.METIERS]
    if inconnus or not metiers:
        raise ValueError(f"Métiers possibles : {', '.join(M.METIERS)}.")

    debut = time.monotonic()
    rythme = rythme or Rythme(REQUETES_PAR_SECONDE)
    familles = list(dict.fromkeys(M.METIERS[m][0] for m in metiers))

    async with nouveau_client(transport) as client:
        lieu = await geocoder(connexion, client, rythme, ville)
        curseur = connexion.execute(
            """INSERT INTO recherches (ville, code_insee, latitude, longitude, rayon_km, metiers,
               lancee_le, source) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (lieu.nom, lieu.code_insee, lieu.latitude, lieu.longitude, rayon_km,
             json.dumps(metiers), _maintenant(), SOURCE_REGISTRE),
        )
        bilan = Bilan(recherche_id=curseur.lastrowid, lieu=lieu, rayon_km=rayon_km)

        codes_total = sum(len(M.FAMILLES[c].codes) for c in familles)
        codes_faits = deja_listes = 0
        for cle in familles:
            famille = M.FAMILLES[cle]
            debut_famille, requetes_avant = time.monotonic(), rythme.requetes
            trouvees: dict[str, dict] = {}
            for code in famille.codes:  # un code par requête
                codes_faits += 1
                try:
                    zone = await lister_zone(client, rythme, lieu.latitude, lieu.longitude, rayon_km, code)
                except CodeRefuse as refus:
                    bilan.avertissements.append(f"{refus}. Code ignoré.")
                    if progres:
                        progres(deja_listes + len(trouvees), codes_faits, codes_total)
                    continue
                if zone.incomplete:
                    bilan.incomplete = True
                    bilan.avertissements.append(
                        f"Zone très dense pour le code {code} : la liste est incomplète. "
                        "Essayez un rayon plus petit."
                    )
                for siren, entreprise in zone.entreprises.items():
                    trouvees.setdefault(siren, entreprise)
                if progres:
                    progres(deja_listes + len(trouvees), codes_faits, codes_total)

            for entreprise in trouvees.values():
                if entreprise.get("etat_administratif") != "A":
                    bilan.cesses += 1
                    continue
                proche = etablissement_le_plus_proche(entreprise, lieu.latitude, lieu.longitude, rayon_km)
                if proche is None:
                    if etablissement_le_plus_proche(entreprise, lieu.latitude, lieu.longitude, 1e9):
                        bilan.hors_rayon += 1
                    else:
                        bilan.sans_etablissement_actif += 1
                    continue
                etab, distance = proche
                if cle == "juridique":
                    categorie, raison = M.classer_juridique(entreprise)
                else:
                    categorie, raison = M.CATEGORIE_DIRECTE[cle], f"code NAF {entreprise.get('activite_principale')}"
                courtier = cle == "credit" and M.courtier_probable(entreprise)
                nouveau = _enregistrer_cabinet(connexion, entreprise, categorie, raison, courtier,
                                               etab, distance, bilan.recherche_id)

                ligne = bilan.categories[categorie]
                ligne.nombre += 1
                ligne.nouveaux += int(nouveau)
                opposition = entreprise.get("opposition_diffusion_commerciale")
                ligne.refus += int(opposition is True)
                ligne.refus_inconnu += int(opposition is None)
                ligne.tailles[M.taille(entreprise.get("tranche_effectif_salarie"))] += 1
                ligne.courtiers_probables += int(courtier)

            connexion.commit()
            deja_listes += len(trouvees)
            bilan.duree_famille[cle] = time.monotonic() - debut_famille
            bilan.requetes_famille[cle] = rythme.requetes - requetes_avant

    bilan.duree_totale = time.monotonic() - debut
    bilan.requetes_totales = rythme.requetes
    connexion.execute(
        """UPDATE recherches SET terminee_le = ?, nb_trouves = ?, nb_nouveaux = ?, incomplete = ?,
           avertissements = ? WHERE id = ?""",
        (_maintenant(), bilan.nb_trouves, bilan.nb_nouveaux, int(bilan.incomplete),
         json.dumps(bilan.avertissements, ensure_ascii=False), bilan.recherche_id),
    )
    connexion.commit()
    return bilan


@dataclass
class Estimation:
    ville: str
    nombre: int
    par_metier: dict[str, int] = field(default_factory=dict)


async def estimer(connexion: sqlite3.Connection, ville: str, rayon_km: int, metiers: list[str],
                  transport: httpx.AsyncBaseTransport | None = None, rythme: Rythme | None = None) -> Estimation:
    """Ordre de grandeur pour l'écran 1 : entreprises inscrites au registre pour ces activités
    dans le cercle (une requête par code, 1 résultat demandé : seul le total compte).
    Avant tri : unités fermées, associations, refus… y sont encore."""
    if not 1 <= rayon_km <= RAYON_MAX:
        raise ValueError(f"Le rayon doit être entre 1 et {RAYON_MAX} km.")
    inconnus = [m for m in metiers if m not in M.METIERS]
    if inconnus:
        raise ValueError(f"Métiers possibles : {', '.join(M.METIERS)}.")
    rythme = rythme or Rythme(REQUETES_PAR_SECONDE)
    familles = list(dict.fromkeys(M.METIERS[m][0] for m in metiers))
    estimation = None
    async with nouveau_client(transport) as client:
        lieu = await geocoder(connexion, client, rythme, ville)
        estimation = Estimation(lieu.nom, 0)
        for cle in familles:
            total = 0
            for code in M.FAMILLES[cle].codes:
                try:
                    total += await compter_zone(client, rythme, lieu.latitude, lieu.longitude, rayon_km, code)
                except CodeRefuse:
                    continue
            estimation.par_metier[M.FAMILLES[cle].libelle] = total
            estimation.nombre += total
    return estimation


def _noms_commerciaux(*etablissements) -> list[tuple[str, str]]:
    """[(« enseigne » ou « nom commercial », nom)] de l'établissement retenu et du siège, sans doublon."""
    vus, noms = set(), []
    for etab in etablissements:
        if not etab:
            continue
        for origine, valeurs in (("enseigne", etab.get("liste_enseignes") or []),
                                 ("nom commercial", [etab.get("nom_commercial")])):
            for nom in valeurs:
                nom = (nom or "").strip()
                if nom and nom.upper() not in vus:
                    vus.add(nom.upper())
                    noms.append((origine, nom))
    return noms
