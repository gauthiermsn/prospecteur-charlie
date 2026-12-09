"""Lot B, partie 1 : sources officielles (Annuaire Santé, FINESS, avocats du CNB). Sans réseau.

Les fichiers sont fictifs, au format des vrais (en-tête réel de l'Annuaire Santé).
"""

import asyncio
import gzip
import json
from pathlib import Path

import httpx
import pytest

from app.base import ouvrir_base
from app.officiel import fichiers as F
from app.officiel.rattachement import rattacher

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
    return "|".join(v.get(n, "") for n in ENTETE)


SANTE = "\n".join([
    "|".join(ENTETE),
    # Dentiste du cabinet 900000004 (par SIRET)
    ligne_rpps(rpps="10000000001", civ="Docteur", nom="MOREL", prenom="Inès", code="40", prof="Chirurgien-Dentiste",
               sf="Orthopédie dento-faciale", mode="Lib,indép,artis,com", role="Titulaire de cabinet",
               secteur="Cabinet individuel", siret="90000000400012", cp="99000", tel="0320000001", tel2="0612345678"),
    # Pharmaciens de l'officine FINESS 990000001 (sans SIRET : reliés par le FINESS)
    ligne_rpps(rpps="10000000002", nom="DURAND", prenom="Luc", code="21", prof="Pharmacien",
               role="Titulaire d'officine", secteur="Pharmacie d'officine", finess="990000001", cp="99000"),
    ligne_rpps(rpps="10000000003", nom="PETIT", prenom="Anne", code="21", prof="Pharmacien",
               role="Adjoint", mode="Salarié", secteur="Pharmacie d'officine", finess="990000001", cp="99000"),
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
]) + "\n"

FINESS_JSON = {
    "schemaVersion": "v1.0.0", "gco": [{"pmSmsseId": "1", "pmejDuGco": [], "egeDuGco": []}], "gcc": [],
    "pmej": [
        {"informationsGeneralesPMEJ": {"siren": "900000005"}, "ege": [
            {"informationsGeneralesEGE": {"numFinessEge": "990000001", "siret": "90000000500015",
                                          "nomEgeLong": "PHARMACIE EPSILON", "dateFermeture": None,
                                          "dateOuverture": "2001-05-02"},
             "categorieentiteGeographiqueExercice": "620", "etatObjet": "A",
             "adresse": [{"ligneQuatre": "1 RUE EXEMPLE", "codePostal": "99000", "ligneAcheminement": "EXEMPLEVILLE"}],
             "contact": [{"telecom": {"telephone": "0320000010", "courriel": None}}]},
            {"informationsGeneralesEGE": {"numFinessEge": "990000002", "siret": "90000000500023",
                                          "nomEgeLong": "PHARMACIE FERMEE", "dateFermeture": "2020-01-01"},
             "categorieentiteGeographiqueExercice": "620", "etatObjet": "I", "adresse": [], "contact": []},
        ]},
        {"informationsGeneralesPMEJ": {"siren": "123456789"}, "ege": [
            {"informationsGeneralesEGE": {"numFinessEge": "990000003", "siret": "12345678900011",
                                          "nomEgeLong": "CLINIQUE EXEMPLE"},
             "categorieentiteGeographiqueExercice": "365", "etatObjet": "A", "adresse": [], "contact": []}]},
    ],
}

AVOCATS = "\r\n".join([
    "NomBarreau;avNom;avPrenom;cbRaisonSociale;cbSiretSiren;cbAdresse1;cbAdresse2;cbCp;cbVille;"
    "spLibelle1;spLibelle2;spLibelle3;acDateSerment;avLang",
    "EXEMPLEVILLE;MARTIN;Sophie;BETA AVOCATS;900000002;2 rue Exemple;;99000;EXEMPLEVILLE;"
    "Droit des sociétés;Droit fiscal et droit douanier;;20050113;Français",
    "EXEMPLEVILLE;LAMBERT;Simon;BETA AVOCATS;900000002;2 rue Exemple;;99000;EXEMPLEVILLE;;;;20120101;Français",
    "EXEMPLEVILLE;GARÇON;Léa;GAMMA CONSEIL;;3 rue Exemple;;99000;EXEMPLEVILLE;;;;20190901;Français",
]).encode("cp1252")

RESSOURCES = {
    F.SANTE.jeu: ("ps-libreacces-personne-activite.txt", "txt", SANTE.encode("utf-8")),
    F.FINESS.jeu: ("finess-structures-journalier-20261209.json.gz", "json.gz",
                   gzip.compress(json.dumps(FINESS_JSON, indent=1).encode("utf-8"))),
    F.AVOCATS.jeu: ("annuaire-avocats-20261115.csv", "csv", AVOCATS),
}


class FauxDataGouv:
    def __init__(self, panne: str | None = None, url: str | None = None):
        self.panne, self.url, self.appels = panne, url, []

    def __call__(self, requete: httpx.Request) -> httpx.Response:
        self.appels.append(str(requete.url))
        for jeu, (titre, fmt, contenu) in RESSOURCES.items():
            if requete.url.path == f"/api/1/datasets/{jeu}/":
                return httpx.Response(200, json={"resources": [
                    {"title": "vieux.csv", "format": fmt, "last_modified": "2020-01-01", "url": "https://static.data.gouv.fr/vieux"},
                    {"title": titre, "format": fmt, "last_modified": "2026-12-09T03:00:00",
                     "url": self.url or f"https://static.data.gouv.fr/resources/{titre}"}]})
            if requete.url.path.endswith(titre):
                if self.panne == titre:
                    return httpx.Response(503)
                # par petits morceaux, pour vérifier la lecture en continu
                return httpx.Response(200, stream=_par_morceaux(contenu))
        return httpx.Response(404)


class _par_morceaux(httpx.AsyncByteStream):
    def __init__(self, contenu: bytes, taille: int = 97):
        self.contenu, self.taille = contenu, taille

    async def __aiter__(self):
        for i in range(0, len(self.contenu), self.taille):
            yield self.contenu[i:i + self.taille]


def importer_tout(chemin, faux=None):
    faux = faux or FauxDataGouv()
    for cle in ("sante", "finess", "avocats"):
        asyncio.run(F.importer(cle, chemin, transport=httpx.MockTransport(faux)))
    return faux


@pytest.fixture
def officiel(tmp_path):
    chemin = tmp_path / "officiel.sqlite"
    importer_tout(chemin)
    return chemin


def test_import_garde_seulement_l_utile(officiel):
    c = F.ouvrir_officiel(officiel)
    rpps = {r[0] for r in c.execute("SELECT rpps FROM sante")}
    assert rpps == {"10000000001", "10000000002", "10000000003", "10000000004", "10000000005", "10000000006"}
    assert c.execute("SELECT COUNT(*) FROM officines").fetchone()[0] == 1          # fermée et clinique écartées
    o = c.execute("SELECT * FROM officines").fetchone()
    assert (o["siren"], o["telephone"], o["finess"]) == ("900000005", "0320000010", "990000001")
    avocats = c.execute("SELECT * FROM avocats ORDER BY nom").fetchall()
    assert [a["nom"] for a in avocats] == ["GARÇON", "LAMBERT", "MARTIN"]          # accents (cp1252) lus
    assert avocats[2]["specialites"] == "Droit des sociétés ; Droit fiscal et droit douanier"
    assert avocats[2]["date_serment"] == "2005-01-13"
    etat = {e["cle"]: e for e in F.etat_des_sources(officiel)}
    assert etat["sante"]["present"] and etat["sante"]["lignes"] == 6
    assert etat["sante"]["date_donnees"] == "2026-12-09" and not etat["sante"]["a_mettre_a_jour"]
    c.close()


def test_mise_a_jour_proposee_apres_un_mois(officiel):
    from datetime import date
    etat = {e["cle"]: e for e in F.etat_des_sources(officiel, aujourdhui=date(2030, 1, 1))}
    assert etat["sante"]["a_mettre_a_jour"]


def test_lecteur_json_en_continu():
    texte = json.dumps(FINESS_JSON)
    lecteur = F.LecteurJSON("pmej")
    objets = []
    for i in range(0, len(texte), 7):
        objets += lecteur.ajouter(texte[i:i + 7])
    assert len(objets) == 2 and lecteur.fini
    assert objets[0]["informationsGeneralesPMEJ"]["siren"] == "900000005"


def test_adresse_hors_data_gouv_refusee(tmp_path):
    with pytest.raises(F.SourceIndisponible):
        asyncio.run(F.importer("avocats", tmp_path / "o.sqlite",
                               transport=httpx.MockTransport(FauxDataGouv(url="https://ailleurs.example/x.csv"))))


def test_echec_garde_l_ancienne_version(officiel):
    with pytest.raises(F.SourceIndisponible):
        asyncio.run(F.importer("sante", officiel, transport=httpx.MockTransport(
            FauxDataGouv(panne="ps-libreacces-personne-activite.txt"))))
    c = F.ouvrir_officiel(officiel)
    assert c.execute("SELECT COUNT(*) FROM sante").fetchone()[0] == 6
    c.close()


# ---------- Rattachement à nos cabinets ----------

CABINETS = [
    # siren, nom, catégorie, nature, code postal
    ("900000004", "MADAME INES MOREL", "dentiste", "1000", "99000"),
    ("900000005", "PHARMACIE EPSILON", "pharmacie", "5499", "99000"),
    ("900000008", "MONSIEUR PAUL HENRY", "médecin", "1000", "99000"),
    ("900000009", "CENTRE MEDICAL DU PARC", "médecin", "5499", "99100"),
    ("900000002", "BETA AVOCATS", "avocat", "6561", "99000"),
    ("900000012", "GAMMA CONSEIL", "avocat", "5499", "99000"),
    ("900000013", "NOTAIRES DELTA", "notaire", "6565", "99000"),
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


def test_rattachement_sur(base, officiel):
    c, r = base
    bilan = rattacher(c, officiel, r)
    tel = {(t["siren"], t["numero"], t["source"]) for t in c.execute("SELECT * FROM telephones")}
    assert tel == {("900000004", "03 20 00 00 01", "Annuaire Santé"),       # par SIRET ; portable ignoré
                   ("900000005", "03 20 00 00 10", "FINESS"),               # officine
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
    assert bilan.rattaches == 5 and bilan.cabinets == 6                      # le notaire n'a pas de source
    # Relancer ne duplique rien
    avant = c.execute("SELECT COUNT(*) FROM professionnels").fetchone()[0]
    rattacher(c, officiel, r)
    assert c.execute("SELECT COUNT(*) FROM professionnels").fetchone()[0] == avant
    assert c.execute("SELECT COUNT(*) FROM professionnels WHERE siren = '900000005'").fetchone()[0] == 2


def test_un_numero_du_site_garde_sa_source(base, officiel):
    c, r = base
    c.execute("INSERT INTO telephones VALUES ('900000004', '03 20 00 00 01', 'fixe', 'https://dentaire.test/', '2026-12-08', 'site')")
    c.commit()
    rattacher(c, officiel, r)
    assert c.execute("SELECT source FROM telephones WHERE numero = '03 20 00 00 01'").fetchone()[0] == "site"


def test_sans_fichier_rien_n_est_rattache(base, tmp_path):
    c, r = base
    bilan = rattacher(c, tmp_path / "vide.sqlite", r)
    assert bilan.rattaches == 0 and bilan.manquants == {"sante", "finess", "avocats"}


# ---------- Dans l'application ----------

from tests.test_ecrans import attendre_fin, client  # noqa: E402,F401  (fixture)
from app.main import app  # noqa: E402


def test_recherche_telecharge_au_premier_besoin(client):
    faux = FauxDataGouv()
    app.state.dependances.officiel_auto = True
    app.state.dependances.transport_officiel = httpx.MockTransport(faux)
    numero = client.post("/api/recherches", json={"ville": "Exempleville", "rayon": 10,
                                                  "metiers": ["notaires", "medecins"]}).json()["numero"]
    etat = attendre_fin(client, numero)
    assert etat["etat"] == "terminée", etat
    chemin = F.chemin_officiel(app.state.chemin_base)
    assert F.sources_presentes(chemin) == {"sante"}              # seulement ce qui sert (médecins)
    assert not any("data.gouv" in a for a in etat["avertissements"])


def test_recherche_source_indisponible_message_simple(client):
    app.state.dependances.officiel_auto = True
    app.state.dependances.transport_officiel = httpx.MockTransport(lambda r: httpx.Response(503))
    numero = client.post("/api/recherches", json={"ville": "Exempleville", "rayon": 10,
                                                  "metiers": ["medecins"]}).json()["numero"]
    etat = attendre_fin(client, numero)
    assert etat["etat"] == "terminée"
    assert "Annuaire Santé indisponible pour l'instant, réessayez plus tard (Réglages)." in etat["avertissements"]
    journal = (app.state.chemin_base.parent / "journal.txt").read_text(encoding="utf-8")
    assert "503" in journal


def test_telechargement_depuis_les_reglages(client):
    app.state.dependances.transport_officiel = httpx.MockTransport(FauxDataGouv())
    assert client.post("/api/officiel/inconnue", json={}).status_code == 400
    assert client.post("/api/officiel/finess", json={}).json()["etat"] == "en cours"
    app.state.officiel.attendre("finess")
    etat = client.get("/api/officiel").json()
    assert etat["telechargements"]["finess"]["etat"] == "fait"
    finess = next(s for s in etat["sources"] if s["cle"] == "finess")
    assert finess["present"] and finess["lignes"] == 1
    page = client.get("/reglages").text
    assert "Annuaires officiels" in page
