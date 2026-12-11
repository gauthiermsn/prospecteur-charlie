"""Annuaires officiels interrogés EN LIGNE (API tabulaire de data.gouv.fr). Sans réseau.

Les réponses sont fictives, au format du vrai service (colonnes réelles de l'Annuaire
Santé, d'Atlasanté et du CNB), avec ses filtres « __in » / « __exact » et ses pages.
"""

import asyncio
from pathlib import Path

import httpx
import pytest

from app.base import ouvrir_base
from app.officiel import en_ligne
from app.officiel import fichiers as F
from app.officiel.rattachement import cabinets_concernes, rattacher
from app.registre.client import Rythme

ICI = Path(__file__).parent / "donnees_officielles"
ENTETE = (ICI / "entete_annuaire_sante.txt").read_text(encoding="utf-8").strip().split("|")


def ligne_rpps(**valeurs) -> str:
    noms = {"rpps": "Identifiant PP", "civ": "Libellé civilité d'exercice", "nom": "Nom d'exercice",
            "prenom": "Prénom d'exercice", "code": "Code profession", "prof": "Libellé profession",
            "sf": "Libellé savoir-faire", "mode": "Libellé mode exercice", "role": "Libellé rôle",
            "secteur": "Libellé secteur d'activité", "siret": "Numéro SIRET site", "siren": "Numéro SIREN site",
            "finess": "Numéro FINESS site", "rs": "Raison sociale site", "enseigne": "Enseigne commerciale site",
            "voie": "Libellé Voie (coord. structure)", "cp": "Code postal (coord. structure)",
            "commune": "Libellé commune (coord. structure)", "tel": "Téléphone (coord. structure)",
            "tel2": "Téléphone 2 (coord. structure)"}
    v = {noms[k]: x for k, x in valeurs.items()}
    d = {n: v.get(n) or None for n in ENTETE}
    d["Code profession"] = int(d["Code profession"]) if d["Code profession"] else None   # entier dans le service
    return d


SANTE = [
    # Dentiste du cabinet 900000004 (par SIRET)
    ligne_rpps(rpps="10000000001", civ="Docteur", nom="MOREL", prenom="Inès", code="40", prof="Chirurgien-Dentiste",
               sf="Orthopédie dento-faciale", mode="Lib,indép,artis,com", role="Titulaire de cabinet",
               secteur="Cabinet individuel", siret="90000000400012", cp="99000", tel="0320000001", tel2="0612345678"),
    # Pharmaciens de l'officine FINESS 990000001 (sans SIRET : reliés par le FINESS)
    ligne_rpps(rpps="10000000002", nom="DURAND", prenom="Luc", code="21", prof="Pharmacien",
               role="Titulaire d'officine", secteur="Pharmacie d'officine", finess="990000001", cp="99000",
               tel="0320000011"),
    ligne_rpps(rpps="10000000003", nom="PETIT", prenom="Anne", code="21", prof="Pharmacien",
               role="Adjoint", mode="Salarié", secteur="Pharmacie d'officine", finess="990000001", cp="99000"),
    # Pharmacie récente absente d'Atlasanté : secours par le nom dans l'Annuaire Santé
    ligne_rpps(rpps="10000000009", nom="KLEIN", prenom="Eva", code="21", prof="Pharmacien", rs="PHARMACIE NOUVELLE",
               role="Titulaire d'officine", secteur="Pharmacie d'officine", finess="990000009", cp="99000",
               tel="0320000019"),
    # Médecin entrepreneur individuel sans SIRET : rattaché par nom + prénom + code postal
    ligne_rpps(rpps="10000000004", civ="Docteur", nom="HENRY", prenom="Paul", code="10", prof="Médecin",
               sf="Spécialiste en Médecine Générale", mode="Lib,indép,artis,com", role="Titulaire de cabinet",
               secteur="Cabinet individuel", cp="99000", tel="03 20 00 00 04"),
    # Deux structures au même nom dans le même code postal : ambigu → pas de rattachement
    ligne_rpps(rpps="10000000005", nom="ROUX", prenom="Marc", code="10", prof="Médecin", rs="CENTRE MEDICAL DU PARC",
               cp="99100", siret="11111111100011", tel="0320000005"),
    ligne_rpps(rpps="10000000006", nom="BLANC", prenom="Lise", code="10", prof="Médecin", rs="CENTRE MEDICAL DU PARC",
               cp="99100", siret="22222222200022", tel="0320000006"),
    # Hôpital et infirmier : jamais gardés
    ligne_rpps(rpps="10000000007", nom="NOIR", prenom="Jean", code="10", prof="Médecin",
               secteur="Etablissement Public de santé", siret="33333333300033", cp="99000", tel="0320000007"),
    ligne_rpps(rpps="10000000008", nom="VERT", prenom="Lou", code="60", prof="Infirmier", cp="99000", tel="0320000008"),
    # Hors zone : jamais demandé
    ligne_rpps(rpps="10000000010", nom="LOIN", prenom="Max", code="10", prof="Médecin", cp="98000", tel="0320000020"),
]

FINESS = [
    {"finess": "990000001", "etat": "ACTUEL", "rs": "PHARMACIE EPSILON", "siren": "900000005",
     "siret": "90000000500015", "telephone": "0320000010", "adresse_num_voie": "1", "adresse_type_voie": "RUE",
     "adresse_nom_voie": "EXEMPLE", "adresse_code_postal": "99000", "adresse_lib_routage": "EXEMPLEVILLE",
     "categ_code": 620, "date_ouverture": "2001-05-02"},
    {"finess": "990000002", "etat": "OBSOLETE", "rs": "PHARMACIE FERMEE", "siren": "900000006", "siret": "90000000600013",
     "telephone": "0320000012", "adresse_code_postal": "99000", "categ_code": 620},
    {"finess": "990000003", "etat": "ACTUEL", "rs": "CLINIQUE EXEMPLE", "siren": "123456789", "siret": "12345678900011",
     "telephone": "0320000013", "adresse_code_postal": "99000", "categ_code": 365},
]

AVOCATS = [
    {"NomBarreau": "EXEMPLEVILLE", "avNom": "MARTIN", "avPrenom": "Sophie", "cbRaisonSociale": "BETA AVOCATS",
     "cbSiretSiren": "900000002", "cbAdresse1": "2 rue Exemple", "cbCp": "99000", "cbVille": "EXEMPLEVILLE",
     "spLibelle1": "Droit des sociétés", "spLibelle2": "Droit fiscal et droit douanier", "acDateSerment": "2005-01-13",
     "avLang": "Français"},
    {"NomBarreau": "EXEMPLEVILLE", "avNom": "LAMBERT", "avPrenom": "Simon", "cbRaisonSociale": "BETA AVOCATS",
     "cbSiretSiren": "900000002", "cbAdresse1": "2 rue Exemple", "cbCp": "99000", "cbVille": "EXEMPLEVILLE",
     "acDateSerment": "2012-01-01"},
    {"NomBarreau": "EXEMPLEVILLE", "avNom": "GARÇON", "avPrenom": "Léa", "cbRaisonSociale": "GAMMA CONSEIL",
     "cbSiretSiren": None, "cbAdresse1": "3 rue Exemple", "cbCp": "99000", "cbVille": "EXEMPLEVILLE",
     "acDateSerment": "2019-09-01"},
]

RESSOURCES = {   # jeu → (identifiant de la ressource, titre, lignes)
    F.SANTE.jeu: ("res-sante", "ps-libreacces-personne-activite.txt", SANTE),
    F.FINESS.jeu: ("res-finess", "t-finess.csv", FINESS),
    F.AVOCATS.jeu: ("res-avocats", "annuaire-avocats-20261115.csv", AVOCATS),
}


class FauxService:
    """data.gouv.fr (liste des fichiers) + API tabulaire (filtres et pages), avec pannes à la demande."""

    def __init__(self, panne: str | None = None, trop_de_demandes: int = 0):
        self.panne, self.trop_de_demandes, self.appels = panne, trop_de_demandes, []

    def __call__(self, requete: httpx.Request) -> httpx.Response:
        self.appels.append(requete.url)
        chemin = requete.url.path
        for jeu, (rid, titre, lignes) in RESSOURCES.items():
            if requete.url.host == "www.data.gouv.fr" and chemin == f"/api/1/datasets/{jeu}/":
                return httpx.Response(200, json={"resources": [
                    {"id": "vieux", "title": "t-finess_20250102.csv" if rid == "res-finess" else "vieux.csv",
                     "format": "csv", "last_modified": "2026-12-31"},
                    {"id": rid, "title": titre, "format": "csv", "last_modified": "2026-12-09T03:00:00"}]})
            if requete.url.host == "tabular-api.data.gouv.fr" and chemin == f"/api/resources/{rid}/data/":
                if self.panne == rid:
                    return httpx.Response(503)
                if self.trop_de_demandes:
                    self.trop_de_demandes -= 1
                    return httpx.Response(429, headers={"Retry-After": "1"})
                return self._filtrer(lignes, dict(requete.url.params))
        return httpx.Response(404)

    @staticmethod
    def _filtrer(lignes, params):
        page, taille = int(params.pop("page", 1)), int(params.pop("page_size", 20))
        if taille > 200:
            return httpx.Response(400, json={"errors": ["page_size"]})
        gardees = []
        for i, l in enumerate(lignes):
            ok = True
            for cle, valeur in params.items():
                colonne, operation = cle.rsplit("__", 1)
                v = "" if l.get(colonne) is None else str(l.get(colonne))
                ok &= v in valeur.split(",") if operation == "in" else v == valeur
            if ok:
                gardees.append({"__id": i + 1, **l})
        morceau = gardees[(page - 1) * taille: page * taille]
        return httpx.Response(200, json={"data": morceau, "meta": {"page": page, "page_size": taille,
                                                                  "total": len(gardees)}, "links": {}})


def rythme_rapide():
    horloge = [0.0]

    async def sommeil(s):
        horloge[0] += s
    return Rythme(1000, horloge=lambda: horloge[0], sommeil=sommeil)


def charger(cabinets, faux):
    return asyncio.run(en_ligne.charger(cabinets, transport=httpx.MockTransport(faux), rythme=rythme_rapide()))


CABINETS = [
    # siren, nom, catégorie, nature, code postal
    ("900000004", "MADAME INES MOREL", "dentiste", "1000", "99000"),
    ("900000005", "PHARMACIE EPSILON", "pharmacie", "5499", "99000"),
    ("900000008", "MONSIEUR PAUL HENRY", "médecin", "1000", "99000"),
    ("900000009", "CENTRE MEDICAL DU PARC", "médecin", "5499", "99100"),
    ("900000002", "BETA AVOCATS", "avocat", "6561", "99000"),
    ("900000012", "GAMMA CONSEIL", "avocat", "5499", "99000"),
    ("900000013", "NOTAIRES DELTA", "notaire", "6565", "99000"),
    ("900000014", "PHARMACIE NOUVELLE", "pharmacie", "5499", "99000"),
]


@pytest.fixture
def base(tmp_path):
    c = ouvrir_base(tmp_path / "prospecteur.sqlite")
    r = c.execute("INSERT INTO recherches (ville, code_insee, latitude, longitude, rayon_km, metiers, lancee_le, source) "
                  "VALUES ('Exempleville', '99001', 50, 3, 10, '[]', '2026-12-09', 'test')").lastrowid
    for rang, (siren, nom, cat, nature, cp) in enumerate(CABINETS, 1):
        c.execute("INSERT INTO cabinets (siren, nom, categorie, raison_categorie, nature_juridique, source, source_url, lu_le) "
                  "VALUES (?, ?, ?, 'test', ?, 'test', 'https://registre.example', '2026-12-09')", (siren, nom, cat, nature))
        c.execute("INSERT INTO etablissements VALUES (?, ?, '1 rue Exemple', ?, 'EXEMPLEVILLE', 50, 3, 1.0, 1, 'test', '2026-12-09')",
                  (siren + "00011", siren, cp))
        c.execute("INSERT INTO recherche_cabinets VALUES (?, ?, NULL, 1.0)", (r, siren))
        c.execute("INSERT INTO selections VALUES (?, ?, ?, '', '2026-12-09')", (r, siren, rang))
    c.commit()
    yield c, r
    c.close()


def test_seulement_les_codes_postaux_et_metiers_utiles(base):
    c, r = base
    faux = FauxService()
    ch = charger(cabinets_concernes(c, r, None), faux)
    demandes = [u for u in faux.appels if u.host == "tabular-api.data.gouv.fr"]
    sante = next(u for u in demandes if "res-sante" in u.path).params
    assert set(sante["Code postal (coord. structure)__in"].split(",")) == {"99000", "99100"}
    assert set(sante["Code profession__in"].split(",")) == {"10", "21", "40"}
    assert next(u for u in demandes if "res-finess" in u.path).params["categ_code__exact"] == "620"
    rpps = {r[0] for r in ch.connexion.execute("SELECT rpps FROM sante")}
    assert rpps == {"10000000001", "10000000002", "10000000003", "10000000004", "10000000005", "10000000006",
                    "10000000009"}                                  # ni hôpital, ni infirmier, ni hors zone
    assert [o["finess"] for o in ch.connexion.execute("SELECT * FROM officines")] == ["990000001"]   # ouverte seulement
    martin = ch.connexion.execute("SELECT * FROM avocats WHERE nom = 'MARTIN'").fetchone()
    assert martin["date_serment"] == "2005-01-13" and martin["siren"] == "900000002"
    assert ch.connexion.execute("SELECT date_donnees FROM fichiers WHERE source = 'finess'").fetchone()[0] == "2026-12-09"
    assert not ch.avertissements


def test_un_cabinet_sans_source_ne_demande_rien():
    faux = FauxService()
    ch = charger([{"siren": "1", "categorie": "notaire", "codes_postaux": "99000"}], faux)
    assert faux.appels == [] and ch.requetes == 0


def test_pages_suivies_et_lignes_en_double_ignorees(base, monkeypatch):
    c, r = base
    monkeypatch.setattr(en_ligne, "TAILLE_PAGE", 2)
    monkeypatch.setattr(en_ligne, "CODES_PAR_REQUETE", 1)
    ch = charger(cabinets_concernes(c, r, None), FauxService())
    assert ch.connexion.execute("SELECT COUNT(*) FROM sante").fetchone()[0] == 7
    assert ch.connexion.execute("SELECT COUNT(*) FROM avocats").fetchone()[0] == 3


def test_trop_de_lignes_rien_de_rattache(base, monkeypatch):
    c, r = base
    monkeypatch.setattr(en_ligne, "TAILLE_PAGE", 1)
    monkeypatch.setattr(en_ligne, "PAGES_MAX", 2)
    ch = charger(cabinets_concernes(c, r, None), FauxService())
    assert any(a.startswith("Annuaire Santé :") for a in ch.avertissements)
    assert "sante" not in {f["source"] for f in ch.connexion.execute("SELECT * FROM fichiers")}


def test_reprise_apres_429_et_panne_d_une_seule_source(base):
    c, r = base
    ch = charger(cabinets_concernes(c, r, None), FauxService(trop_de_demandes=2))
    assert not ch.avertissements and ch.lignes["sante"] == 7
    ch = charger(cabinets_concernes(c, r, None), FauxService(panne="res-sante"))
    assert len(ch.avertissements) == 1 and ch.avertissements[0].startswith("Annuaire Santé :")
    assert ch.lignes["avocats"] == 3 and ch.lignes["finess"] == 1        # les autres sources passent


def _rattacher_en_ligne(c, r, faux=None):
    ch = charger(cabinets_concernes(c, r, None), faux or FauxService())
    bilan = rattacher(c, ch.connexion, r)
    ch.connexion.close()
    return bilan


def test_rattachement_sur(base):
    c, r = base
    bilan = _rattacher_en_ligne(c, r)
    tel = {(t["siren"], t["numero"], t["source"]) for t in c.execute("SELECT * FROM telephones")}
    assert tel == {("900000004", "03 20 00 00 01", "Annuaire Santé"),       # par SIRET ; portable ignoré
                   ("900000005", "03 20 00 00 10", "FINESS"),               # officine (Atlasanté, par SIREN)
                   ("900000005", "03 20 00 00 11", "Annuaire Santé"),       # pharmaciens reliés par le FINESS
                   ("900000014", "03 20 00 00 19", "Annuaire Santé"),       # pharmacie récente : secours par le nom
                   ("900000008", "03 20 00 00 04", "Annuaire Santé")}       # médecin : nom + prénom + code postal
    pros = {(p["siren"], p["nom"], p["role"]) for p in c.execute("SELECT * FROM professionnels")}
    assert ("900000005", "DURAND", "Titulaire d'officine") in pros and ("900000005", "PETIT", "Adjoint") in pros
    assert ("900000004", "MOREL", "Titulaire de cabinet") in pros
    assert not any(p[0] == "900000009" for p in pros)                        # deux structures : ambigu
    avocats = {(p["siren"], p["nom"], p["specialite"], p["role"]) for p in c.execute(
        "SELECT * FROM professionnels WHERE source = 'Annuaire des avocats (CNB)'")}
    assert ("900000002", "MARTIN", "Droit des sociétés ; Droit fiscal et droit douanier",
            "Avocat, prête serment en 2005") in avocats
    assert ("900000012", "GARÇON", "", "Avocat, prête serment en 2019") in avocats   # même nom de structure + code postal
    morel = c.execute("SELECT * FROM professionnels WHERE nom = 'MOREL'").fetchone()
    assert morel["specialite"] == "Orthopédie dento-faciale" and morel["lu_le"] == "2026-12-09"
    assert morel["source_url"] == F.SANTE.page
    finess = c.execute("SELECT * FROM telephones WHERE source = 'FINESS'").fetchone()
    assert finess["source_url"] == F.FINESS.page
    assert bilan.rattaches == 6 and bilan.cabinets == 7                      # le notaire n'a pas de source
    # Relancer ne duplique rien
    avant = c.execute("SELECT COUNT(*) FROM professionnels").fetchone()[0]
    _rattacher_en_ligne(c, r)
    assert c.execute("SELECT COUNT(*) FROM professionnels").fetchone()[0] == avant
    # Source en panne à la relance : ce qui avait été rattaché reste
    _rattacher_en_ligne(c, r, FauxService(panne="res-sante"))
    assert c.execute("SELECT COUNT(*) FROM professionnels WHERE nom = 'MOREL'").fetchone()[0] == 1


def test_un_numero_du_site_garde_sa_source(base):
    c, r = base
    c.execute("INSERT INTO telephones (siren, numero, type, source_url, lu_le, source) "
              "VALUES ('900000004', '03 20 00 00 01', 'fixe', 'https://dentaire.test/', '2026-12-08', 'site')")
    c.commit()
    _rattacher_en_ligne(c, r)
    assert c.execute("SELECT source FROM telephones WHERE numero = '03 20 00 00 01'").fetchone()[0] == "site"


def test_rien_n_est_ecrit_sur_le_disque(base, tmp_path):
    c, r = base
    _rattacher_en_ligne(c, r)
    assert not list(tmp_path.glob("officiel*"))


# ---------- Dans l'application ----------

from tests.test_ecrans import attendre_fin, client  # noqa: E402,F401  (fixture)
from app.main import app  # noqa: E402


def test_recherche_interroge_en_ligne(client):
    faux = FauxService()
    app.state.dependances.officiel_auto = True
    app.state.dependances.transport_officiel = httpx.MockTransport(faux)
    numero = client.post("/api/recherches", json={"ville": "Exempleville", "rayon": 10,
                                                  "metiers": ["notaires", "medecins"]}).json()["numero"]
    etat = attendre_fin(client, numero)
    assert etat["etat"] == "terminée", etat
    jeux = {u.path for u in faux.appels if u.host == "www.data.gouv.fr"}
    assert jeux == {f"/api/1/datasets/{F.SANTE.jeu}/"}                  # seulement ce qui sert (médecins)
    assert not list(app.state.chemin_base.parent.glob("officiel*"))      # aucun fichier téléchargé
    assert not etat["avertissements"]


def test_recherche_source_indisponible_message_simple(client):
    app.state.dependances.officiel_auto = True
    app.state.dependances.transport_officiel = httpx.MockTransport(lambda r: httpx.Response(503))
    numero = client.post("/api/recherches", json={"ville": "Exempleville", "rayon": 10,
                                                  "metiers": ["medecins"]}).json()["numero"]
    etat = attendre_fin(client, numero)
    assert etat["etat"] == "terminée"
    assert etat["avertissements"] == ["Annuaire Santé indisponible pour l'instant, réessayez plus tard."]
    journal = (app.state.chemin_base.parent / "journal.txt").read_text(encoding="utf-8")
    assert "503" in journal


def test_plus_de_panneau_de_telechargement(client):
    assert "Annuaires officiels" not in client.get("/reglages").text
    assert client.post("/api/officiel/sante", json={}).status_code in (404, 405)
