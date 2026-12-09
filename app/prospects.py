"""Écran « Mes prospects » et suivi du CGP, à partir de la base.

Le suivi (statut, date de RDV, notes) est dans ses propres tables : une relance
de recherche ne le touche jamais. Supprimer un cabinet efface toutes ses
données ; seul son SIREN est gardé (table exclusions) pour qu'une relance ne
le remette pas dans la liste.
"""

import sqlite3
from datetime import date, datetime, timedelta

from app.cgp import LIBELLES_CIBLES
from app.contexte import NON_PUBLIE, anciennete, effectif
from app.emails import reoon
from app.emails.verification import fiabilite
from app.lecture.coordonnees import DEVINEE, GENERALE, PUBLIEE
from app.registre import metiers as M
from app.selection import cle_de_tri

STATUTS = ["À contacter", "Contacté", "RDV pris", "Pas intéressé"]
STATUT_PAR_DEFAUT = STATUTS[0]
MOIS_SANS_SUITE = 6

# Catégorie du registre → libellé du métier à l'écran
METIER_AFFICHE = {M.METIERS[cle][1]: libelle for cle, libelle in LIBELLES_CIBLES.items()}
METIER_AFFICHE.update({"autre juridique": "Autres juridiques", "inconnu": "Juridique (à confirmer)"})

# Couleur de la fiabilité d'un e-mail : ok (vert), attention (jaune), danger (rouge)
COULEURS = {"vérifiée": "ok", "publiée": "ok", "générale": "attention", "déduite": "attention",
            "risquée": "attention", "invalide": "danger"}


def couleur(libelle: str) -> str:
    return COULEURS.get(libelle.split(" (")[0], "attention")


def _maintenant() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _rang_email(e) -> tuple:
    """Le meilleur e-mail à montrer dans le tableau : nominatif vérifié d'abord."""
    verification = {reoon.VERIFIEE: 0, None: 1, reoon.NON_CONCLUANTE: 1, reoon.RISQUEE: 2}.get(e["verification"], 3)
    origine = {PUBLIEE: 0, DEVINEE: 1, GENERALE: 2}.get(e["statut"], 3)
    return (verification, origine, e["adresse"])


def contexte_court(date_creation: str | None, tranche: str | None, aujourdhui: date | None = None) -> str:
    depuis = anciennete(date_creation, aujourdhui)
    morceaux = [depuis.rsplit("(", 1)[1].rstrip(")") if depuis != NON_PUBLIE else "ancienneté non publiée"]
    eff = effectif(tranche, None)
    morceaux.append(eff if eff != NON_PUBLIE else "effectif non publié")
    return " · ".join(morceaux)


def liste(connexion: sqlite3.Connection, aujourdhui: date | None = None) -> list[dict]:
    """Tous les cabinets sélectionnés (toutes recherches), du plus proche au plus loin, les plus anciens d'abord."""
    lignes = connexion.execute(
        """SELECT c.siren, c.nom, c.categorie, c.date_creation, c.tranche_effectif, c.opposition_prospection,
                  MIN(rc.distance_km) AS distance_km,
                  (SELECT commune FROM etablissements e WHERE e.siren = c.siren AND e.siret = rc.siret) AS commune,
                  su.statut, su.date_rdv, t.statut AS statut_site, t.url AS url_site, l.statut AS statut_lecture
           FROM selections s
           JOIN cabinets c ON c.siren = s.siren
           LEFT JOIN recherche_cabinets rc ON rc.siren = c.siren AND rc.recherche_id = s.recherche_id
           LEFT JOIN suivi su ON su.siren = c.siren
           LEFT JOIN sites t ON t.siren = c.siren
           LEFT JOIN lectures l ON l.siren = c.siren
           WHERE c.siren NOT IN (SELECT siren FROM exclusions)
           GROUP BY c.siren""").fetchall()
    resultat = []
    for l in lignes:
        siren = l["siren"]
        decideur = connexion.execute(
            "SELECT prenom, nom, titre FROM personnes WHERE siren = ? AND decideur = 1 ORDER BY rang DESC, id LIMIT 1",
            (siren,)).fetchone()
        if decideur:
            nom_decideur, titre = f"{decideur['prenom']} {decideur['nom']}", decideur["titre"] or ""
        else:
            dirigeant = connexion.execute(
                "SELECT prenoms, nom, qualite FROM dirigeants WHERE siren = ? AND type = 'personne' AND protege = 0 "
                "ORDER BY id LIMIT 1", (siren,)).fetchone()
            if dirigeant:
                prenom = (dirigeant["prenoms"] or "").split(" ")[0].split(",")[0].title()
                nom_decideur = f"{prenom} {(dirigeant['nom'] or '').title()}".strip()
                titre = f"{dirigeant['qualite'] or 'dirigeant'} (registre)"
            else:
                nom_decideur, titre = "non publié", ""
        telephone = connexion.execute(
            "SELECT numero FROM telephones WHERE siren = ? ORDER BY source = 'site' DESC, type = 'fixe' DESC LIMIT 1",
            (siren,)).fetchone()
        emails = connexion.execute(
            "SELECT adresse, statut, verification FROM emails WHERE siren = ? "
            "AND (verification IS NULL OR verification != 'invalide')", (siren,)).fetchall()
        email = min(emails, key=_rang_email) if emails else None
        libelle_fiab = fiabilite(email["statut"], email["verification"]) if email else ""
        signaux = [s[0] for s in connexion.execute(
            "SELECT signal FROM signaux WHERE siren = ? AND signal NOT LIKE 'aucun %' ORDER BY signal", (siren,))]
        type_cible = M.type_cible(l["categorie"])
        distance = l["distance_km"]
        resultat.append({
            "siren": siren,
            "nom": l["nom"],
            "metier": METIER_AFFICHE.get(l["categorie"], l["categorie"].capitalize()),
            "type": "Client direct" if type_cible == M.CLIENT_DIRECT else "Prescripteur",
            "ville": (l["commune"] or "").title(),
            "distance_km": round(distance, 1) if distance is not None else None,
            "signaux": signaux,
            "decideur": nom_decideur,
            "decideur_titre": titre,
            "telephone": telephone[0] if telephone else "",
            "email": email["adresse"] if email else "",
            "email_fiabilite": libelle_fiab,
            "email_couleur": couleur(libelle_fiab) if email else "",
            "email_verifie": bool(email and email["verification"] == reoon.VERIFIEE),
            "contexte_court": contexte_court(l["date_creation"], l["tranche_effectif"], aujourdhui),
            "suivi": l["statut"] or STATUT_PAR_DEFAUT,
            "date_rdv": l["date_rdv"] or "",
            "refus_prospection": l["opposition_prospection"] == 1,
            "site": l["url_site"] if l["statut_site"] == "trouvé" else "",
            "etat_site": l["statut_lecture"] or (l["statut_site"] or "à chercher"),
            "_tri": cle_de_tri(distance if distance is not None else 9999, l["date_creation"], siren),
        })
    resultat.sort(key=lambda r: r.pop("_tri"))
    return resultat


# ---------- Suivi ----------

def lire_suivi(connexion: sqlite3.Connection, siren: str) -> dict:
    ligne = connexion.execute("SELECT statut, date_rdv FROM suivi WHERE siren = ?", (siren,)).fetchone()
    notes = [dict(n) for n in connexion.execute(
        "SELECT id, texte, cree_le FROM notes WHERE siren = ? ORDER BY cree_le, id", (siren,))]
    return {"statut": ligne["statut"] if ligne else STATUT_PAR_DEFAUT,
            "date_rdv": (ligne["date_rdv"] if ligne else None) or "", "notes": notes}


def _existe(connexion, siren) -> None:
    if not connexion.execute("SELECT 1 FROM cabinets WHERE siren = ?", (siren,)).fetchone():
        raise KeyError(siren)


def changer_suivi(connexion: sqlite3.Connection, siren: str, statut: str, date_rdv: str | None = None) -> None:
    if statut not in STATUTS:
        raise ValueError(f"Statut inconnu : {statut}")
    _existe(connexion, siren)
    date_rdv = (date_rdv or "").strip() or None
    if date_rdv:
        try:
            datetime.fromisoformat(date_rdv)
        except ValueError:
            raise ValueError("Date de rendez-vous invalide.") from None
    if statut != "RDV pris":
        date_rdv = None
    connexion.execute(
        """INSERT INTO suivi (siren, statut, date_rdv, modifie_le) VALUES (?, ?, ?, ?)
           ON CONFLICT(siren) DO UPDATE SET statut = excluded.statut, date_rdv = excluded.date_rdv,
               modifie_le = excluded.modifie_le""",
        (siren, statut, date_rdv, _maintenant()))
    connexion.commit()


def ajouter_note(connexion: sqlite3.Connection, siren: str, texte: str) -> dict:
    texte = (texte or "").strip()
    if not texte:
        raise ValueError("La note est vide.")
    _existe(connexion, siren)
    cree_le = _maintenant()
    curseur = connexion.execute("INSERT INTO notes (siren, texte, cree_le) VALUES (?, ?, ?)",
                                (siren, texte[:5000], cree_le))
    connexion.commit()
    return {"id": curseur.lastrowid, "texte": texte[:5000], "cree_le": cree_le}


def supprimer_note(connexion: sqlite3.Connection, siren: str, note_id: int) -> None:
    connexion.execute("DELETE FROM notes WHERE siren = ? AND id = ?", (siren, note_id))
    connexion.commit()


def supprimer_cabinet(connexion: sqlite3.Connection, siren: str, raison: str = "retiré par le CGP") -> None:
    """Efface toutes les données du cabinet (RGPD). Seul le SIREN reste, dans les exclusions."""
    _existe(connexion, siren)
    connexion.execute("INSERT OR REPLACE INTO exclusions VALUES (?, ?, ?)", (siren, raison, _maintenant()))
    connexion.execute("DELETE FROM cabinets WHERE siren = ?", (siren,))   # tout le reste suit (ON DELETE CASCADE)
    connexion.commit()


def sans_suite(connexion: sqlite3.Connection, aujourdhui: date | None = None) -> list[str]:
    """Cabinets sans suite depuis 6 mois : pas de RDV pris, et rien de changé (suivi ou
    première collecte) depuis 6 mois."""
    limite = ((aujourdhui or date.today()) - timedelta(days=MOIS_SANS_SUITE * 30)).isoformat()
    return [r[0] for r in connexion.execute(
        """SELECT c.siren FROM cabinets c LEFT JOIN suivi su ON su.siren = c.siren
           WHERE c.siren IN (SELECT siren FROM selections)
             AND COALESCE(su.statut, 'À contacter') != 'RDV pris'
             AND COALESCE(su.modifie_le, c.lu_le) < ?
             AND NOT EXISTS (SELECT 1 FROM notes n WHERE n.siren = c.siren AND n.cree_le >= ?)""",
        (limite, limite))]


def detail_sans_suite(connexion: sqlite3.Connection, aujourdhui: date | None = None) -> list[dict]:
    """La liste affichée avant de confirmer : nom, métier, suivi et dernier changement."""
    sirens = sans_suite(connexion, aujourdhui)
    resultat = []
    for siren in sirens:
        l = connexion.execute(
            """SELECT c.siren, c.nom, c.categorie, COALESCE(su.statut, 'À contacter') AS suivi,
                      COALESCE(su.modifie_le, c.lu_le) AS depuis
               FROM cabinets c LEFT JOIN suivi su ON su.siren = c.siren WHERE c.siren = ?""",
            (siren,)).fetchone()
        resultat.append({"siren": l["siren"], "nom": l["nom"], "metier": l["categorie"],
                         "suivi": l["suivi"], "depuis": (l["depuis"] or "")[:10]})
    return sorted(resultat, key=lambda d: d["nom"])


def supprimer_sans_suite(connexion: sqlite3.Connection, aujourdhui: date | None = None,
                         seulement: list[str] | None = None) -> int:
    """Supprime les cabinets sans suite ; avec « seulement », uniquement ceux de la liste
    montrée à l'écran (un cabinet qui ne serait plus « sans suite » n'est pas touché)."""
    sirens = sans_suite(connexion, aujourdhui)
    if seulement is not None:
        sirens = [s for s in sirens if s in set(seulement)]
    for siren in sirens:
        supprimer_cabinet(connexion, siren, "sans suite depuis 6 mois")
    return len(sirens)
