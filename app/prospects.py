"""Écran « Mes prospects » et suivi du CGP, à partir de la base.

Le suivi (statut, date de RDV, notes) est dans ses propres tables : une relance
de recherche ne le touche jamais. Supprimer un cabinet efface toutes ses
données ; seul son SIREN est gardé (table exclusions) pour qu'une relance ne
le remette pas dans la liste.
"""

import re
import sqlite3
from collections import Counter
from datetime import date, datetime, timedelta

from app.cgp import LIBELLES_CIBLES
from app.contexte import NON_PUBLIE, cree_en, effectif
from app.lecture.lecture_sites import SOURCE_INDIQUE
from app.liens import liens_voir
from app.personnes import personnes_du_cabinet
from app.emails import reoon
from app.emails.verification import fiabilite
from app.lecture.coordonnees import DEVINEE, GENERALE, PUBLIEE
from app.registre import metiers as M
from app.selection import cle_de_tri, motif_d_ecart

SOURCE_SAISIE = "saisi par vous"
CHAMPS_SAISIS = ("telephone", "email", "site")

STATUTS = ["À contacter", "Contacté", "RDV pris", "Pas intéressé"]
STATUT_PAR_DEFAUT = STATUTS[0]
MOIS_SANS_SUITE = 6

# Catégorie du registre → libellé du métier à l'écran
METIER_AFFICHE = {M.METIERS[cle][1]: libelle for cle, libelle in LIBELLES_CIBLES.items()}
METIER_AFFICHE.update({"autre juridique": "Autres juridiques", "inconnu": "Juridique (à confirmer)"})


def metier_affiche(categorie: str) -> str:
    """Libellé du métier : cibles fixes, puis métiers ajoutés par le CGP (même supprimés)."""
    if categorie in METIER_AFFICHE:
        return METIER_AFFICHE[categorie]
    for m in M.PERSO.values():
        if m.categorie == categorie:
            return m.nom
    return (categorie or "").capitalize()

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
    depuis = cree_en(date_creation)
    morceaux = [depuis if depuis != NON_PUBLIE else "ancienneté non publiée"]
    eff = effectif(tranche, None)
    morceaux.append(eff if eff != NON_PUBLIE else "effectif non publié")
    return " · ".join(morceaux)


def caches_par_les_regles(connexion: sqlite3.Connection) -> Counter:
    """Cabinets d'anciennes sélections que les règles actuelles écartent (raison → nombre).
    Ils restent en base (suivi et notes intacts) mais ne sont plus affichés."""
    compte = Counter()
    for l in connexion.execute(
            """SELECT DISTINCT c.siren, c.nom, c.categorie, c.nature_juridique, c.tranche_effectif,
                      c.categorie_entreprise
               FROM selections s JOIN cabinets c ON c.siren = s.siren
               WHERE c.siren NOT IN (SELECT siren FROM exclusions)"""):
        motif = motif_d_ecart(l)
        if motif:
            compte[motif] += 1
    return compte


def liste(connexion: sqlite3.Connection, aujourdhui: date | None = None, siren: str | None = None) -> list[dict]:
    """Tous les cabinets sélectionnés (toutes recherches), du plus proche au plus loin, les plus anciens d'abord.
    siren : la ligne d'un seul cabinet (mise à jour du tableau après une saisie)."""
    lignes = connexion.execute(
        """SELECT c.siren, c.nom, c.categorie, c.date_creation, c.tranche_effectif, c.opposition_prospection,
                  c.nature_juridique, c.categorie_entreprise,
                  MIN(rc.distance_km) AS distance_km,
                  (SELECT commune FROM etablissements e WHERE e.siren = c.siren AND e.siret = rc.siret) AS commune,
                  COALESCE((SELECT adresse FROM etablissements e WHERE e.siren = c.siren AND e.siret = rc.siret),
                           (SELECT adresse FROM etablissements e WHERE e.siren = c.siren
                            ORDER BY e.distance_km LIMIT 1)) AS adresse,
                  su.statut, su.date_rdv, t.statut AS statut_site, t.url AS url_site, t.source AS source_site,
                  t.raison AS raison_site, l.statut AS statut_lecture
           FROM selections s
           JOIN cabinets c ON c.siren = s.siren
           LEFT JOIN recherche_cabinets rc ON rc.siren = c.siren AND rc.recherche_id = s.recherche_id
           LEFT JOIN suivi su ON su.siren = c.siren
           LEFT JOIN sites t ON t.siren = c.siren
           LEFT JOIN lectures l ON l.siren = c.siren
           WHERE c.siren NOT IN (SELECT siren FROM exclusions) AND (? IS NULL OR c.siren = ?)
           GROUP BY c.siren""", (siren, siren)).fetchall()
    resultat = []
    for l in lignes:
        siren = l["siren"]
        if motif_d_ecart(l):
            continue   # sélectionné avant une correction des règles (ex. faux courtier) : caché, pas supprimé
        personnes = personnes_du_cabinet(connexion, siren)
        principal = next((p for p in personnes if p.decideur), personnes[0] if personnes else None)
        if principal:
            nom_decideur = principal.nom_affiche
            source = principal.roles[0].source if principal.roles else ""
            court = "" if source in ("", "site du cabinet") else (
                source if source in ("Annuaire Santé", "Annuaire des avocats (CNB)") else "registre")
            titre = principal.role_principal + (f" ({court})" if court else "")
        else:
            nom_decideur, titre = "non publié", ""
        saisies = lire_saisies(connexion, siren)
        telephone = connexion.execute(
            "SELECT numero FROM telephones WHERE siren = ? AND douteux IS NULL "
            "ORDER BY source IN ('site', ?) DESC, type = 'fixe' DESC LIMIT 1",
            (siren, SOURCE_INDIQUE)).fetchone()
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
            "metier": metier_affiche(l["categorie"]),
            "type": M.GROUPES_COURTS[type_cible],
            "ville": (l["commune"] or "").title(),
            "distance_km": round(distance, 1) if distance is not None else None,
            "signaux": signaux,
            "decideur": nom_decideur,
            "decideur_titre": titre,
            "telephone": saisies["telephone"]["valeur"] if "telephone" in saisies else (telephone[0] if telephone else ""),
            "email": saisies["email"]["valeur"] if "email" in saisies else (email["adresse"] if email else ""),
            "email_fiabilite": SOURCE_SAISIE if "email" in saisies else libelle_fiab,
            "email_couleur": "ok" if "email" in saisies else (couleur(libelle_fiab) if email else ""),
            "email_verifie": bool(email and email["verification"] == reoon.VERIFIEE),
            "contexte_court": contexte_court(l["date_creation"], l["tranche_effectif"], aujourdhui),
            "suivi": l["statut"] or STATUT_PAR_DEFAUT,
            "date_rdv": l["date_rdv"] or "",
            "refus_prospection": l["opposition_prospection"] == 1,
            "site": saisies["site"]["valeur"] if "site" in saisies else (l["url_site"] if l["statut_site"] == "trouvé" else ""),
            "liens": liens_voir(l["nom"], l["categorie"], l["commune"], adresse=l["adresse"]),
            "avertissement_site": (l["raison_site"] if l["source_site"] == SOURCE_INDIQUE
                                   and (l["raison_site"] or "").startswith("Attention") else ""),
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


def lire_saisies(connexion: sqlite3.Connection, siren: str) -> dict:
    return {r["champ"]: {"valeur": r["valeur"], "saisi_le": r["saisi_le"]}
            for r in connexion.execute("SELECT * FROM saisies WHERE siren = ?", (siren,))}


def _valider_saisie(champ: str, valeur: str) -> str:
    from app.lecture.coordonnees import normaliser_numero
    if champ == "telephone":
        numero = normaliser_numero(valeur)
        if not numero:
            raise ValueError("Numéro de téléphone français attendu (ex. 03 20 00 00 00).")
        return numero
    if champ == "email":
        adresse = valeur.strip().lower()
        if not re.fullmatch(r"[a-z0-9._%+'-]+@[a-z0-9.-]+\.[a-z]{2,}", adresse) or len(adresse) > 200:
            raise ValueError("Adresse e-mail attendue (ex. contact@cabinet.fr).")
        return adresse
    adresse = valeur.strip()
    if not re.match(r"https?://", adresse, re.I):
        adresse = "https://" + adresse
    if not re.fullmatch(r"https?://[A-Za-z0-9.-]+\.[A-Za-z]{2,}(/[^\s]*)?", adresse) or len(adresse) > 300:
        raise ValueError("Adresse de site attendue (ex. cabinet-dupont.fr).")
    return adresse


def deviner_champ(valeur: str) -> str:
    """Ce que le CGP a collé : « telephone », « email » ou « site » (saisie rapide du tableau).
    Un numéro : surtout des chiffres (avec +, espaces, points, tirets, parenthèses)."""
    v = (valeur or "").strip()
    if "@" in v:
        return "email"
    chiffres = re.sub(r"\D", "", v)
    if len(chiffres) >= 9 and re.fullmatch(r"[\d\s+().\-/]+", v):
        return "telephone"
    return "site"


def saisir(connexion: sqlite3.Connection, siren: str, champ: str, valeur: str | None) -> dict:
    """Téléphone, e-mail ou site corrigé à la main (vide = effacer la saisie)."""
    if champ not in CHAMPS_SAISIS:
        raise ValueError("Champ inconnu.")
    if not connexion.execute("SELECT 1 FROM cabinets WHERE siren = ?", (siren,)).fetchone():
        raise KeyError(siren)
    valeur = (valeur or "").strip()
    if not valeur:
        connexion.execute("DELETE FROM saisies WHERE siren = ? AND champ = ?", (siren, champ))
    else:
        connexion.execute("INSERT OR REPLACE INTO saisies VALUES (?, ?, ?, ?)",
                          (siren, champ, _valider_saisie(champ, valeur), datetime.now().isoformat(timespec="seconds")))
    connexion.commit()
    return lire_saisies(connexion, siren)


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
