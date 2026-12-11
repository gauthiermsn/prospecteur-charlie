"""Fiche de contexte d'un cabinet : ce qu'il fait, où, depuis quand, combien ils sont, ses comptes.

Construite sans IA, uniquement avec ce qui est publié. Règle : ne jamais
inventer. Une information absente s'affiche « non publiée ».
Étape 6 : chaque information garde sa source et sa date (registre, site,
OpenStreetMap, moteur de recherche).
"""

import re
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
    # « 72 ans » seul se lisait comme l'âge d'une personne (2e test de Toulouse)
    duree = "moins d'un an d'existence" if ans < 1 else f"{ans} an{'s' if ans > 1 else ''} d'existence"
    premier = "1er" if jour.day == 1 else str(jour.day)
    return f"créé le {premier} {MOIS[jour.month - 1]} {jour.year} ({duree})"


def cree_en(valeur: str | None) -> str:
    """Pour le tableau et l'export : « créé en 1954 », ou « non publiée »."""
    publiee = date_creation_publiee(valeur)
    return f"créé en {publiee[:4]}" if publiee else NON_PUBLIE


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
class Info:
    """Une information de la fiche, avec d'où elle vient et quand elle a été lue."""
    libelle: str
    valeur: str
    source: str = ""
    date: str = ""
    url: str | None = None

    @property
    def publiee(self) -> bool:
        return self.valeur != NON_PUBLIE


@dataclass
class Element:
    """Une personne, un téléphone, une adresse, un lien ou un signal, avec sa source."""
    valeur: str
    detail: str = ""
    source: str = ""
    date: str = ""
    url: str | None = None


@dataclass
class Fiche:
    siren: str
    nom: str
    type_cible: str
    categorie: str = ""
    infos: list[Info] = field(default_factory=list)
    site: Info | None = None
    decideurs: list[Element] = field(default_factory=list)      # lus sur le site (2 au plus)
    dirigeants: list[Element] = field(default_factory=list)     # registre officiel
    telephones: list[Element] = field(default_factory=list)
    emails: list[Element] = field(default_factory=list)
    linkedin: list[Element] = field(default_factory=list)
    signaux: list[Element] = field(default_factory=list)
    personnes: list = field(default_factory=list)              # « qui est qui » (app/personnes.py)
    phrase: str = ""                                            # contexte en phrases (lot B, sans IA)
    saisies: dict = field(default_factory=dict)                 # téléphone, e-mail, site corrigés à la main
    source: str = ""
    lu_le: str = ""

    @property
    def lignes(self) -> list[tuple[str, str]]:
        return [(i.libelle, i.valeur) for i in self.infos]

    @property
    def sources_site(self) -> list[tuple[str, str]]:
        """(ce qui vient du site, page) : présentation, équipe, spécialités."""
        sources = []
        for info in self.infos:
            if info.libelle.endswith("(site)") and info.publiee and info.url and info.libelle != "Spécialités (site)":
                sources.append((info.libelle.removesuffix(" (site)"), info.url))
        return sources + [(f"Spécialité : {e.valeur}", e.url) for e in self._specialites]

    _specialites: list[Element] = field(default_factory=list, repr=False)

    def info(self, libelle: str) -> Info:
        return next(i for i in self.infos if i.libelle == libelle)

    def valeur(self, libelle: str) -> str:
        return self.info(libelle).valeur


SOURCE_SITE = "site du cabinet"
SOURCE_SAISIE = "saisi par vous"


def fiche(connexion: sqlite3.Connection, siren: str, recherche_id: int | None = None,
          aujourdhui: date | None = None) -> Fiche:
    """La fiche de contexte complète d'un cabinet : registre, site, OpenStreetMap, LinkedIn.

    Chaque information garde sa source et sa date ; ce qui manque vaut « non publiée ».
    """
    from app.emails.verification import fiabilite  # import tardif : évite un import circulaire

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
        "SELECT annee, chiffre_affaires, resultat_net, source, lu_le FROM finances WHERE siren = ? "
        "ORDER BY annee DESC LIMIT 1", (siren,)).fetchone()
    q = lambda sql: connexion.execute(sql, (siren,)).fetchall()  # noqa: E731

    libelle_naf = M.LIBELLES_NAF.get(c["code_naf"] or "")
    activite = c["categorie"] + (f" · {libelle_naf}" if libelle_naf else "")
    if etab:
        distance = f" · à {etab['distance_km']:.1f} km".replace(".", ",") if etab["distance_km"] is not None else ""
        lieu = ", ".join(v for v in (etab["adresse"], etab["commune"]) if v) or NON_PUBLIE
        lieu += distance if lieu != NON_PUBLIE else ""
    else:
        lieu = NON_PUBLIE

    def registre(libelle, valeur):
        return Info(libelle, valeur, c["source"], c["lu_le"], c["source_url"])

    def du_compte(libelle, colonne):
        if not compte or compte[colonne] is None:
            return Info(libelle, NON_PUBLIE)
        return Info(libelle, f"{montant(compte[colonne])} ({compte['annee']})", compte["source"], compte["lu_le"],
                    c["source_url"])

    lecture = connexion.execute("SELECT * FROM lectures WHERE siren = ?", (siren,)).fetchone()
    specialites = [Element(s["specialite"], "", SOURCE_SITE, s["lu_le"], s["source_url"])
                   for s in q("SELECT * FROM specialites WHERE siren = ? ORDER BY rowid")]
    lu_site = lecture["lu_le"] if lecture else ""
    if lecture and lecture["presentation"]:
        presentation = Info("Présentation (site)", f"« {lecture['presentation']} »", SOURCE_SITE, lu_site,
                            lecture["presentation_url"])
    else:
        presentation = Info("Présentation (site)", NON_PUBLIE)
    if lecture and lecture["taille_equipe"] is not None:
        equipe = Info("Équipe (site)", f"{lecture['taille_equipe']} (« {lecture['equipe_texte']} »)", SOURCE_SITE,
                      lu_site, lecture["equipe_url"])
    else:
        equipe = Info("Équipe (site)", NON_PUBLIE)
    if specialites:
        info_specialites = Info("Spécialités (site)", ", ".join(s.valeur for s in specialites), SOURCE_SITE,
                                lu_site, specialites[0].url)
    else:
        info_specialites = Info("Spécialités (site)", NON_PUBLIE)

    site = connexion.execute("SELECT * FROM sites WHERE siren = ?", (siren,)).fetchone()
    if site and site["url"] and site["statut"] == "trouvé":
        info_site = Info("Site web", site["url"], site["source"] or "", site["lu_le"], site["url"])
    elif site and site["url"]:
        info_site = Info("Site web", f"{site['url']} (douteux : {site['raison']})", site["source"] or "",
                         site["lu_le"], site["url"])
    else:
        info_site = Info("Site web", "non trouvé" if site else NON_PUBLIE, "", site["lu_le"] if site else "")
    if lecture and lecture["statut"] != "lu":
        info_site.valeur += f" · {lecture['statut']}"

    resultat = Fiche(
        siren=siren, nom=c["nom"], type_cible=M.type_cible(c["categorie"]), categorie=c["categorie"],
        infos=[
            registre("Activité", activite),
            registre("Où", lieu),
            registre("Depuis", anciennete(c["date_creation"], aujourdhui)),
            registre("Effectif", effectif(c["tranche_effectif"], c["annee_effectif"])),
            registre("Établissements", etablissements(c["nombre_etablissements"], c["nombre_etablissements_ouverts"])),
            du_compte("Chiffre d'affaires", "chiffre_affaires"),
            du_compte("Résultat net", "resultat_net"),
            presentation, info_specialites, equipe,
        ],
        site=info_site, source=c["source"], lu_le=c["lu_le"], _specialites=specialites,
    )
    for info in resultat.infos:
        if not info.publiee:
            info.source = info.date = ""
            info.url = None

    resultat.decideurs = [
        Element(f"{p['prenom']} {p['nom']}", (p["titre"] or "") + (" · confirmé par le registre" if p["confirme_registre"] else ""),
                SOURCE_SITE, p["lu_le"], p["source_url"])
        for p in q("SELECT * FROM personnes WHERE siren = ? AND decideur = 1 ORDER BY rang DESC, id")]
    resultat.dirigeants = [
        Element(" ".join(v for v in ((d["prenoms"] or "").split(" ")[0].title(), (d["nom"] or "").title()) if v)
                or (d["denomination"] or ""), d["qualite"] or "", d["source"], d["lu_le"], c["source_url"])
        for d in q("SELECT * FROM dirigeants WHERE siren = ? AND protege = 0 ORDER BY id")
        if not M.est_role_de_controle(d["qualite"])]
    # Un numéro « douteux » (autre région que le cabinet) reste visible ici, en dernier, avec la mention.
    resultat.telephones = [
        Element(t["numero"], t["type"] + (f" · douteux : {t['douteux']}" if t["douteux"] else ""),
                SOURCE_SITE if t["source"] == "site" else t["source"], t["lu_le"], t["source_url"])
        for t in q("SELECT * FROM telephones WHERE siren = ? "
                   "ORDER BY douteux IS NOT NULL, source = 'site' DESC, type, numero")]
    resultat.emails = [
        Element(e["adresse"],
                fiabilite(e["statut"], e["verification"])
                + (f" · {e['prenom']} {e['nom']}" if e["prenom"] else ""),
                (SOURCE_SITE if e["source_url"] else "déduite du format publié sur le site")
                + (f" · vérifiée par {e['verifie_par']} le {e['verifie_le'][:10]}" if e["verifie_le"] else ""),
                e["lu_le"], e["source_url"])
        for e in q("SELECT * FROM emails WHERE siren = ? ORDER BY verification = 'invalide', statut, adresse")]
    resultat.linkedin = [
        Element(l["url"], f"{l['prenom']} {l['nom']}", l["source"], l["lu_le"], l["url"])
        for l in q("SELECT * FROM liens_linkedin WHERE siren = ? AND url IS NOT NULL ORDER BY prenom")]
    resultat.signaux = [
        Element(s["signal"], s["extrait"] or "", SOURCE_SITE if s["source"] == "site" else s["source"], s["lu_le"],
                # un signal d'absence (« aucun conseiller cité ») vaut pour toutes les pages lues du site
                s["source_url"] or (info_site.url if s["source"] == "site" else None))
        for s in q("SELECT * FROM signaux WHERE siren = ? ORDER BY signal")]
    # Corrections saisies par le CGP : en premier, jamais écrasées par une relance (lot B)
    saisies = {r["champ"]: r for r in q("SELECT * FROM saisies WHERE siren = ?")}
    if "telephone" in saisies:
        s = saisies["telephone"]
        resultat.telephones = [Element(s["valeur"], "corrigé à la main", SOURCE_SAISIE, s["saisi_le"])] + [
            t for t in resultat.telephones if t.valeur != s["valeur"]]
    if "email" in saisies:
        s = saisies["email"]
        resultat.emails = [Element(s["valeur"], SOURCE_SAISIE, SOURCE_SAISIE, s["saisi_le"])] + [
            e for e in resultat.emails if e.valeur != s["valeur"]]
    if "site" in saisies:
        s = saisies["site"]
        resultat.site = Info("Site web", s["valeur"], SOURCE_SAISIE, s["saisi_le"], s["valeur"])
    resultat.saisies = {champ: r["valeur"] for champ, r in saisies.items()}

    from app.personnes import personnes_du_cabinet
    resultat.personnes = personnes_du_cabinet(connexion, siren)
    finances = connexion.execute(
        "SELECT annee, chiffre_affaires FROM finances WHERE siren = ? AND chiffre_affaires IS NOT NULL "
        "ORDER BY annee DESC", (siren,)).fetchall()
    resultat.phrase = phrase_contexte(
        categorie=c["categorie"], date_creation=c["date_creation"], tranche=c["tranche_effectif"],
        distance_km=etab["distance_km"] if etab else None, personnes=resultat.personnes,
        finances=[(f["annee"], f["chiffre_affaires"]) for f in finances],
        specialites=[s.valeur for s in specialites], site_lu=bool(lecture and lecture["statut"] == "lu"),
        aujourdhui=aujourdhui)
    return resultat


# ---------- Contexte en phrases (lot B) : phrases types, sans IA, rien d'inventé ----------

DESIGNATIONS = {
    "notaire": "Office notarial", "avocat": "Cabinet d'avocats", "autre juridique": "Structure juridique",
    "expert-comptable": "Cabinet d'expertise comptable", "agent immobilier": "Agence immobilière",
    "courtier": "Cabinet de courtage", "médecin": "Cabinet médical", "dentiste": "Cabinet dentaire",
    "pharmacie": "Pharmacie", "ingénierie": "Bureau d'ingénierie",
}


def _distance(km: float | None) -> str:
    if km is None:
        return "distance non publiée"
    if km < 1:
        return f"à {km:.1f} km".replace(".", ",")
    return f"à {round(km)} km"


def phrase_contexte(*, categorie: str, date_creation: str | None, tranche: str | None,
                    distance_km: float | None, personnes: list, finances: list[tuple[str, int]],
                    specialites: list[str], site_lu: bool, aujourdhui: date | None = None) -> str:
    """« Cabinet d'avocats créé en 1981, 1 ou 2 salariés, à 1 km. Dirigé par … »"""
    aujourdhui = aujourdhui or date.today()
    morceaux = []
    publiee = date_creation_publiee(date_creation)
    if publiee:
        creation = f"créé en {publiee[:4]}"
    else:
        creation = "date de création non publiée"
    libelle = M.TRANCHES.get(tranche or "")
    debut = DESIGNATIONS.get(categorie, "Cabinet")
    morceaux.append(f"{debut} {creation}, {libelle if libelle else 'effectif non publié'}, {_distance(distance_km)}.")

    decideurs = [p for p in personnes if p.decideur][:2]
    if decideurs:
        noms = []
        for p in decideurs:
            texte = p.nom_affiche
            if p.autres_societes:
                texte += f", qui dirige aussi {p.resume_autres},"
            noms.append(texte)
        phrase = "Dirigé par " + " et ".join(noms)
        morceaux.append(phrase.rstrip(",") + ".")
    else:
        morceaux.append("Dirigeant non publié.")

    if finances:
        annee, ca = finances[0]
        texte = f"Chiffre d'affaires {annee} : {montant(ca)}"
        if len(finances) > 1:
            texte += f" ({finances[1][0]} : {montant(finances[1][1])})"
        else:
            texte += " (années précédentes non publiées)"
        morceaux.append(texte + ".")
    else:
        morceaux.append("Chiffre d'affaires non publié.")

    if specialites:
        morceaux.append("Spécialités lues sur le site : " + ", ".join(specialites) + ".")
    elif site_lu:
        morceaux.append("Spécialités : non publiées sur le site.")
    return " ".join(morceaux)


def resume_court(f: Fiche) -> str:
    """Pour le tableau : « créé en 1998 · 10 à 19 salariés »."""
    depuis = f.valeur("Depuis")
    morceaux = []
    annee = re.search(r"\b(\d{4})\b", depuis) if depuis != NON_PUBLIE else None
    morceaux.append(f"créé en {annee.group(1)}" if annee else "ancienneté non publiée")
    eff = f.valeur("Effectif")
    morceaux.append(eff.split(" (")[0] if eff != NON_PUBLIE else "effectif non publié")
    return " · ".join(morceaux)
