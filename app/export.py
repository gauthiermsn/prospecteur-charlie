"""Export Excel (openpyxl) : les prospects, leur suivi, et la source + la date de chaque information.

Trois onglets :
- Prospects : une ligne par cabinet (comme l'écran « Mes prospects ») ;
- Contacts : une ligne par personne, téléphone, e-mail ou lien, avec sa source et sa date ;
- Lisez-moi : d'où viennent les données et le rappel RGPD.
"""

import io
import sqlite3
from datetime import datetime

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from app.contexte import fiche
from app.prospects import lire_suivi, liste

ENTETE = PatternFill("solid", fgColor="0D1C15")
TEXTE_ENTETE = Font(bold=True, color="EEF5F1")

COLONNES_PROSPECTS = (
    ("Cabinet", 34), ("SIREN", 12), ("Métier", 18), ("Groupe", 20), ("Ville", 18), ("Distance (km)", 12),
    ("Décideur", 22), ("Titre", 24), ("Téléphone", 16), ("E-mail", 32), ("Fiabilité de l'e-mail", 22),
    ("Site", 32), ("Signaux", 36), ("Contexte", 28), ("Créé le", 12), ("Effectif", 22),
    ("Chiffre d'affaires", 18), ("Suivi", 14), ("Date du RDV", 16), ("Notes", 50), ("Source du registre", 30),
    ("Lu le", 20), ("Contexte en phrases", 70),
)
COLONNES_CONTACTS = (("Cabinet", 34), ("SIREN", 12), ("Sorte", 14), ("Valeur", 40), ("Détail", 40),
                     ("Source", 34), ("Page", 46), ("Lu le", 20))


def _feuille(classeur, titre, colonnes, premiere=False):
    feuille = classeur.active if premiere else classeur.create_sheet()
    feuille.title = titre
    for i, (nom, largeur) in enumerate(colonnes, 1):
        cellule = feuille.cell(row=1, column=i, value=nom)
        cellule.fill, cellule.font = ENTETE, TEXTE_ENTETE
        feuille.column_dimensions[get_column_letter(i)].width = largeur
    feuille.freeze_panes = "A2"
    return feuille


def _texte(valeur):
    """Excel exécute les formules : une valeur qui commence par = + - @ est rendue inoffensive."""
    if isinstance(valeur, str) and valeur[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + valeur
    return valeur


def classeur(connexion: sqlite3.Connection) -> bytes:
    wb = Workbook()
    prospects = _feuille(wb, "Prospects", COLONNES_PROSPECTS, premiere=True)
    contacts = _feuille(wb, "Contacts", COLONNES_CONTACTS)

    for p in liste(connexion):
        f = fiche(connexion, p["siren"])
        suivi = lire_suivi(connexion, p["siren"])
        notes = "\n".join(f"{n['cree_le'][:10]} : {n['texte']}" for n in suivi["notes"])
        ligne = [p["nom"], p["siren"], p["metier"], p["type"], p["ville"], p["distance_km"],
                 p["decideur"], p["decideur_titre"], p["telephone"], p["email"], p["email_fiabilite"],
                 p["site"], ", ".join(p["signaux"]), p["contexte_court"], f.valeur("Depuis"),
                 f.valeur("Effectif"), f.valeur("Chiffre d'affaires"), suivi["statut"], suivi["date_rdv"],
                 notes, f.source, f.lu_le, f.phrase]
        prospects.append([_texte(v) for v in ligne])
        for sorte, elements in (("Décideur", f.decideurs), ("Dirigeant", f.dirigeants), ("Téléphone", f.telephones),
                                ("E-mail", f.emails), ("LinkedIn", f.linkedin), ("Signal", f.signaux)):
            for e in elements:
                contacts.append([_texte(v) for v in (p["nom"], p["siren"], sorte, e.valeur, e.detail, e.source,
                                                     e.url or "", e.date)])
        for pro in connexion.execute("SELECT * FROM professionnels WHERE siren = ? ORDER BY id", (p["siren"],)):
            contacts.append([_texte(v) for v in (
                p["nom"], p["siren"], "Professionnel", f"{pro['prenom']} {pro['nom']}",
                " · ".join(x for x in (pro["profession"], pro["role"], pro["specialite"]) if x),
                pro["source"], pro["source_url"], pro["lu_le"])])
        for personne in f.personnes:
            for s in personne.autres_societes:
                contacts.append([_texte(v) for v in (
                    p["nom"], p["siren"], "Autre société", s["nom"],
                    f"{personne.nom_affiche} · {s['libelle']} · créée en {(s['date_creation'] or '')[:4] or 'date non publiée'}",
                    s["source"], f"https://annuaire-entreprises.data.gouv.fr/entreprise/{s['siren']}", s["lu_le"])])
        if f.site and f.site.url:
            contacts.append([_texte(v) for v in (p["nom"], p["siren"], "Site", f.site.valeur, "", f.site.source,
                                                 f.site.url, f.site.date)])
    for colonne in ("T", "W"):
        for cellule in prospects[colonne][1:]:
            cellule.alignment = Alignment(wrap_text=True, vertical="top")

    lisez = wb.create_sheet("Lisez-moi")
    lisez.column_dimensions["A"].width = 110
    for texte in (
        f"Export du Prospecteur Charlie, le {datetime.now():%d/%m/%Y à %H:%M}.",
        "Sources : registre officiel (API Recherche d'entreprises de l'État), site de chaque cabinet,",
        "OpenStreetMap, et, si vous avez une clé, le moteur de recherche Serper et le vérificateur Reoon.",
        "Chaque information garde sa source et sa date (onglet Contacts).",
        "Données OpenStreetMap : © les contributeurs d'OpenStreetMap (licence ODbL, openstreetmap.org/copyright).",
        "« non publiée » : l'information n'est pas publiée. Rien n'est inventé ni rédigé par une IA.",
        "Prospection entre professionnels uniquement. Au premier contact, indiquez d'où vient l'adresse",
        "(par exemple : « trouvée sur le site de votre cabinet ») et proposez de ne plus être recontacté.",
    ):
        lisez.append([texte])

    sortie = io.BytesIO()
    wb.save(sortie)
    return sortie.getvalue()
