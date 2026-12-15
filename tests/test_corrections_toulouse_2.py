"""Corrections après le 2e test de Toulouse (11 décembre 2026). Sans réseau, données fictives.

Chaque cas reproduit un défaut réel, avec des noms et des sites inventés (.test / .example) :
faux sites acceptés (ville, région, mot courant, parking, redirection, site public), e-mails
d'un autre domaine, numéro d'une autre région, commissaire aux comptes affiché comme
décideur, « 72 ans », faux courtier d'une ancienne sélection, médecin avec nom d'usage.
"""

import asyncio
from datetime import date, datetime

import httpx
import pytest

from app.base import ouvrir_base
from app.contexte import cree_en, fiche, phrase_contexte
from app.lecture import coordonnees as C
from app.nettoyage import appliquer, preparer
from app.officiel import en_ligne
from app.officiel.rattachement import (ECHEC_ABSENT, ECHEC_ABSENT_CP, ECHEC_HOMONYMES, a_chercher_dans_le_departement,
                                       cabinets_concernes, rattacher)
from app.personnes import personnes_du_cabinet
from app.prospects import caches_par_les_regles, liste
from app.registre.metiers import est_role_de_controle
from app.sites.filtres import mots_forts, raison_refus
from app.sites.preuve import Identite, chercher_preuve, page_de_parking
from app.sites.recherche_sites import SOURCE_DEVINE
from app.sites.verification import DOUTEUX, REFUSE, TROUVE, Politesse, verifier
from tests.test_officiel import ligne_rpps, rythme_rapide
from tests.test_sites import FauxTemps, _transport_public


def html(texte, statut=200):
    return httpx.Response(statut, headers={"content-type": "text/html; charset=utf-8"},
                          text=f"<html><body>{texte}</body></html>")


# ---------- 1. Mots forts et domaines refusés ----------

@pytest.mark.parametrize("nom", [
    "EXEMPLEVILLE IMMOBILIER",        # la commune du cabinet (cas réel : TOULOUSE IMMOBILIER)
    "OCCITANIE FINANCES",             # une région
    "CABINET L IMMEUBLE", "INDEX (INDEX)", "AT GESTION PRIVEE", "GM FINANCE (HORIZON INVEST)",   # mots courants
    "BA NGUYEN", "SCP DUPONT",        # noms de famille très répandus
])
def test_pas_de_mot_fort(nom):
    assert mots_forts(nom, ["EXEMPLEVILLE"]) == set()


def test_mots_forts_gardes():
    assert mots_forts("ESPAGNOLA ET ASSOCIES", ["EXEMPLEVILLE"]) == {"espagnola"}
    assert mots_forts("GILLES ZORVANE", []) == {"zorvane"}                 # le prénom courant tombe


@pytest.mark.parametrize("url, motif", [
    ("https://metropole.toulouse.fr/", "public"),
    ("https://www.mairie-exempleville.fr/", "public"),
    ("https://www.occitanie.fr/", "plateforme"),
    ("https://vosdomaines.com/estrade-exemple.fr", "plateforme"),
    ("https://www.sedo.com/search", "plateforme"),
    ("https://nantes.fr/", "ville"),
    ("https://exemple.gouv.fr/", "plateforme"),
])
def test_sites_publics_et_parkings_refuses(url, motif):
    assert motif in (raison_refus(url) or "")


def test_vrais_sites_toujours_acceptes():
    for url in ("https://www.etude-exemple-notaires.test/", "https://region-immobilier.test/",
                "https://nantes-avocats-exemple.test/", "https://etude-alpha.notaires.fr/"):
        assert raison_refus(url) is None, url


# ---------- 1. Preuve forte ----------

CABINET = Identite("900000301", "SCP ESPAGNOLA ET ASSOCIES", "notaire", sirets=("90000030100011",),
                   codes_postaux=("31000",), adresses=("10 PLACE ALFONSE JOURDAINE 31000 TOULOUSE",),
                   communes=("TOULOUSE",))


@pytest.mark.parametrize("texte, exigeant, attendu", [
    ("Mentions légales — RCS Toulouse 900 000 301", True, "SIREN"),
    ("SIRET : 900 000 301 00011", True, "SIREN"),
    ("Étude Espagnola, 31000 Toulouse", False, "code postal"),
    ("Étude Espagnola, 31000 Toulouse", True, None),            # domaine deviné : le code postal seul ne suffit pas
    ("Étude Espagnola — 10, pl. Alfonse-Jourdaine", True, "rue"),
    ("Office notarial Espagnola, notaires", False, "métier"),
    ("Office notarial Espagnola, notaires", True, None),       # domaine deviné : le métier ne suffit pas
    ("Bienvenue à Toulouse, notaires", False, None),            # la ville et le métier seuls : non
    ("Espagnola, 75008 Paris", False, None),                    # le nom avec une autre adresse : non
    ("SIREN 900 000 302", True, None),                          # un autre SIREN : non
])
def test_preuve(texte, exigeant, attendu):
    raison = chercher_preuve(CABINET, [("https://x.test/", texte)], exigeant=exigeant)
    assert (raison is None) if attendu is None else (attendu in raison)


def test_sans_mot_fort_seul_le_siren_prouve():
    ident = Identite("900000302", "EXEMPLEVILLE IMMOBILIER", "agent immobilier", codes_postaux=("31000",),
                     communes=("EXEMPLEVILLE",))
    assert chercher_preuve(ident, [("u", "Exempleville immobilier, agence immobilière, 31000")]) is None
    assert "SIREN" in chercher_preuve(ident, [("u", "RCS 900000302")])


def test_page_de_parking():
    assert page_de_parking("Ce nom de domaine est à vendre ! Contactez-nous.")
    assert page_de_parking("This domain may be for sale")
    assert not page_de_parking("Étude Espagnola, notaires à Toulouse")


def _verifier(pages, url, identite=CABINET, exigeant=False):
    temps = FauxTemps()

    async def lancer():
        from app.sites.reseau import client_sites
        async with client_sites("test", _transport_public(pages, {})) as client:
            return await verifier(client, Politesse(horloge=temps.horloge, sommeil=temps.sommeil), url,
                                  identite, exigeant=exigeant)
    return asyncio.run(lancer())


def test_redirection_vers_un_autre_domaine_refusee_pour_un_domaine_devine():
    pages = {("espagnola.test", "/"): httpx.Response(302, headers={"Location": "https://parking-exemple.test/x"}),
             ("parking-exemple.test", "/x"): html("Étude Espagnola, 31000")}
    v = _verifier(pages, "https://espagnola.test/", exigeant=True)
    assert v.statut == REFUSE and "autre domaine" in v.raison
    # www. et https : même site, accepté
    pages = {("espagnola.test", "/"): httpx.Response(301, headers={"Location": "https://www.espagnola.test/"}),
             ("www.espagnola.test", "/"): html("Étude Espagnola, RCS 900 000 301")}
    assert _verifier(pages, "http://espagnola.test/", exigeant=True).statut == TROUVE


def test_page_de_parking_refusee():
    pages = {("espagnola.test", "/"): html("<h1>espagnola.test</h1><p>Ce domaine est à vendre</p> Espagnola 31000")}
    assert _verifier(pages, "https://espagnola.test/", exigeant=True).statut == REFUSE


def test_preuve_trouvee_sur_les_mentions_legales():
    pages = {("espagnola.test", "/"): html("<h1>Bienvenue</h1><a href='/mentions-legales'>Mentions légales</a>"
                                           "<a href='/contact'>Contact</a>"),
             ("espagnola.test", "/mentions-legales"): html("Éditeur : SCP Espagnola, RCS 900 000 301")}
    v = _verifier(pages, "https://espagnola.test/", exigeant=True)
    assert v.statut == TROUVE and "mentions-legales" in v.raison


def test_site_sans_preuve_douteux():
    pages = {("espagnola.test", "/"): html("<h1>Espagnola</h1><p>Bienvenue à Toulouse</p>")}
    v = _verifier(pages, "https://espagnola.test/")
    assert v.statut == DOUTEUX and "aucune preuve" in v.raison


# ---------- 2. E-mails et téléphones ----------

def test_emails_d_un_autre_domaine_refuses():
    assert not C.email_du_cabinet("direction.education@mairie-exempleville.fr", "espagnola.test")
    assert not C.email_du_cabinet("support@hebergeur-exemple.test", "espagnola.test")
    assert C.email_du_cabinet("contact@espagnola.test", "www.espagnola.test")
    assert C.email_du_cabinet("accueil@mail.espagnola.test", "espagnola.test")       # sous-domaine
    assert C.email_du_cabinet("office.espagnola@paris.notaires.fr", "espagnola.test")  # messagerie de l'ordre
    assert C.email_du_cabinet("cabinet@orange.fr", "espagnola.test")                 # grand public


def test_adresses_d_exemple_refusees():
    page = ('<a href="mailto:contact@yoursite.com">x</a> votre.email@espagnola.test '
            'prenom.nom@espagnola.test contact@votre-domaine.fr vrai@espagnola.test')
    assert C.emails_de_la_page(page) == ["vrai@espagnola.test"]


def test_telephone_d_une_autre_region_douteux():
    assert "autre région" in C.telephone_douteux("01 77 00 00 00", ["31000"])     # parisien pour Toulouse
    assert C.telephone_douteux("05 61 00 00 00", ["31000"]) is None
    assert C.telephone_douteux("09 70 00 00 00", ["31000"]) is None               # non géographique
    assert C.telephone_douteux("06 00 00 00 00", ["31000"]) is None
    assert C.telephone_douteux("04 00 00 00 00", ["99000"]) is None               # zone inconnue : rien
    assert C.zone_du_code_postal("97400") == "02" and C.zone_du_code_postal("20000") == "04"


# ---------- Base de test ----------

@pytest.fixture
def base(tmp_path):
    c = ouvrir_base(tmp_path / "prospecteur.sqlite")
    r = c.execute("INSERT INTO recherches (ville, code_insee, latitude, longitude, rayon_km, metiers, lancee_le, source) "
                  "VALUES ('Exempleville', '31555', 43.6, 1.44, 10, '[]', '2026-12-09', 'test')").lastrowid
    yield c, r
    c.close()


def ajouter(c, r, siren, nom, categorie, *, nature="5499", cp="31000", adresse="1 RUE EXEMPLE 31000 TOULOUSE",
            creation="1954-03-01", rang=1):
    c.execute("INSERT INTO cabinets (siren, nom, categorie, raison_categorie, nature_juridique, date_creation, "
              "tranche_effectif, source, source_url, lu_le) VALUES (?, ?, ?, 'test', ?, ?, '11', 'test', "
              "'https://registre.example', '2026-12-09')", (siren, nom, categorie, nature, creation))
    c.execute("INSERT INTO etablissements VALUES (?, ?, ?, ?, 'TOULOUSE', 43.6, 1.44, 1.0, 1, 'test', '2026-12-09')",
              (siren + "00011", siren, adresse, cp))
    c.execute("INSERT INTO recherche_cabinets VALUES (?, ?, ?, 1.0)", (r, siren, siren + "00011"))
    c.execute("INSERT INTO selections VALUES (?, ?, ?, '', '2026-12-09')", (r, siren, rang))
    c.commit()


def dirigeant(c, siren, nom, prenoms, qualite):
    c.execute("INSERT INTO dirigeants (siren, type, nom, prenoms, qualite, source, lu_le) "
              "VALUES (?, 'personne', ?, ?, ?, 'test', '2026-12-09')", (siren, nom, prenoms, qualite))
    c.commit()


# ---------- 2. Décideurs : pas les rôles de contrôle ----------

def test_roles_de_controle():
    for q in ("Commissaire aux comptes titulaire", "Commissaire aux comptes suppléant", "Contrôleur des comptes",
              "Liquidateur", "Membre du conseil de surveillance"):
        assert est_role_de_controle(q), q
    for q in ("Gérant", "Président de SAS", "Gérant, Liquidateur", None):
        assert not est_role_de_controle(q), q


def test_commissaire_aux_comptes_pas_decideur(base):
    c, r = base
    ajouter(c, r, "900000310", "EXEMPLE ZORVANE EXPERTISE", "expert-comptable")
    dirigeant(c, "900000310", "AUDITEUR", "JEAN", "Commissaire aux comptes suppléant")
    dirigeant(c, "900000310", "ZORVANE", "CLAIRE", "Président de SAS")
    noms = [p.nom for p in personnes_du_cabinet(c, "900000310")]
    assert noms == ["ZORVANE"]
    assert [d.valeur for d in fiche(c, "900000310").dirigeants] == ["Claire Zorvane"]
    ligne = next(l for l in liste(c) if l["siren"] == "900000310")
    assert "Zorvane" in ligne["decideur"].title()


# ---------- 3. Ancienneté ----------

def test_cree_en(base):
    c, r = base
    ajouter(c, r, "900000311", "EXEMPLE ZORVANE NOTAIRES", "notaire", creation="1954-03-01")
    assert cree_en("1954-03-01") == "créé en 1954"
    ligne = next(l for l in liste(c, date(2026, 12, 11)) if l["siren"] == "900000311")
    assert ligne["contexte_court"].startswith("créé en 1954")
    assert "72 ans d'existence" in fiche(c, "900000311", date(2026, 12, 11)).valeur("Depuis")
    phrase = phrase_contexte(categorie="notaire", date_creation="1954-03-01", tranche="11", distance_km=1.0,
                             personnes=[], finances=[], specialites=[], site_lu=False,
                             aujourdhui=date(2026, 12, 11))
    assert "créé en 1954," in phrase and "72 ans" not in phrase


# ---------- 4. Anciennes sélections ----------

def test_faux_courtier_d_une_ancienne_selection_cache(base):
    c, r = base
    ajouter(c, r, "900000312", "COMPTOIR EXEMPLE DE BOURSE ET DE CHANGE", "courtier", rang=1)
    ajouter(c, r, "900000313", "EXEMPLE ZORVANE COURTAGE", "courtier", rang=2)
    c.execute("INSERT INTO suivi VALUES ('900000312', 'Contacté', NULL, '2026-12-09')")
    c.commit()
    assert [l["siren"] for l in liste(c)] == ["900000313"]
    assert sum(caches_par_les_regles(c).values()) == 1
    # caché, pas supprimé : le suivi reste
    assert c.execute("SELECT statut FROM suivi WHERE siren = '900000312'").fetchone()[0] == "Contacté"


# ---------- 5. Médecins : nom d'usage, prénoms multiples, département ----------

class FauxSante:
    """API tabulaire : Annuaire Santé seulement, avec « __in », « __exact », « __greater »,
    « __strictly_less » (plage de codes postaux pour un département)."""

    def __init__(self, lignes):
        self.lignes, self.appels = lignes, []

    def __call__(self, requete):
        self.appels.append(requete.url)
        from app.officiel import fichiers as F
        if requete.url.host == "www.data.gouv.fr":
            if requete.url.path == f"/api/1/datasets/{F.SANTE.jeu}/":
                return httpx.Response(200, json={"resources": [
                    {"id": "res-sante", "title": "ps-libreacces-personne-activite.txt", "format": "csv",
                     "last_modified": "2026-12-09T03:00:00"}]})
            return httpx.Response(404)
        params = dict(requete.url.params)
        page, taille = int(params.pop("page", 1)), int(params.pop("page_size", 20))
        gardees = []
        for i, l in enumerate(self.lignes):
            ok = True
            for cle, valeur in params.items():
                colonne, op = cle.rsplit("__", 1)
                v = "" if l.get(colonne) is None else str(l.get(colonne))
                ok &= {"in": lambda: v in valeur.split(","), "exact": lambda: v == valeur,
                       "greater": lambda: v >= valeur, "strictly_less": lambda: v < valeur}[op]()
            if ok:
                gardees.append({"__id": i + 1, **l})
        return httpx.Response(200, json={"data": gardees[(page - 1) * taille: page * taille],
                                         "meta": {"total": len(gardees)}})


LIGNES_SANTE = [
    # Nom d'usage dans l'annuaire, nom de naissance + usage dans le registre
    ligne_rpps(rpps="10000000101", nom="FONTANEX", prenom="Élisabeth", code="10", prof="Médecin",
               cp="31000", tel="05 61 00 00 01"),
    # Prénom composé dans l'annuaire, prénoms séparés dans le registre
    ligne_rpps(rpps="10000000102", nom="ZORVANE", prenom="Marie-José", code="10", prof="Médecin",
               cp="31000", tel="05 61 00 00 02"),
    # Exerce ailleurs dans le département : seul à ce nom → rattaché
    ligne_rpps(rpps="10000000103", nom="QUILLEBEC", prenom="Paul", code="10", prof="Médecin",
               cp="31500", tel="05 61 00 00 03"),
    # Deux homonymes dans le département : rien
    ligne_rpps(rpps="10000000104", nom="VARNIERE", prenom="Luc", code="10", prof="Médecin", cp="31500"),
    ligne_rpps(rpps="10000000105", nom="VARNIERE", prenom="Luc", code="10", prof="Médecin", cp="31700"),
    # Même nom dans un autre département : ne compte pas
    ligne_rpps(rpps="10000000106", nom="QUILLEBEC", prenom="Paul", code="10", prof="Médecin", cp="32000"),
    # Salariée d'un centre de santé du même code postal : jamais reliée par le nom (test de Bordeaux)
    ligne_rpps(rpps="10000000107", nom="SALVEXEMPLE", prenom="Jeanne", code="10", prof="Médecin", mode="Salarié",
               role="Salarié en poste fixe", rs="CENTRE DE SANTE EXEMPLE", cp="31000", tel="05 61 00 00 07"),
]


def test_medecins_nom_d_usage_et_departement(base):
    c, r = base
    ajouter(c, r, "900000320", "ELISABETH DUMASIER (FONTANEX)", "médecin", nature="1000", cp="31000", rang=1)
    dirigeant(c, "900000320", "DUMASIER (FONTANEX)", "ELISABETH", None)
    ajouter(c, r, "900000321", "MARIE ZORVANE", "médecin", nature="1000", cp="31000", rang=2)
    dirigeant(c, "900000321", "ZORVANE", "MARIE JOSE ANNE", None)
    ajouter(c, r, "900000322", "PAUL QUILLEBEC", "médecin", nature="1000", cp="31000", rang=3)
    dirigeant(c, "900000322", "QUILLEBEC", "PAUL HENRI", None)
    ajouter(c, r, "900000323", "LUC VARNIERE", "médecin", nature="1000", cp="31000", rang=4)
    dirigeant(c, "900000323", "VARNIERE", "LUC", None)
    ajouter(c, r, "900000324", "ANNE INCONNUE-EXEMPLE", "médecin", nature="1000", cp="31000", rang=5)
    dirigeant(c, "900000324", "INCONNUE-EXEMPLE", "ANNE", None)
    ajouter(c, r, "900000325", "JEANNE SALVEXEMPLE", "médecin", nature="1000", cp="31000", rang=6)
    dirigeant(c, "900000325", "SALVEXEMPLE", "JEANNE", None)

    faux = FauxSante(LIGNES_SANTE)
    transport = httpx.MockTransport(faux)
    chargement = asyncio.run(en_ligne.charger(cabinets_concernes(c, r, None), transport=transport,
                                              rythme=rythme_rapide()))
    bilan = rattacher(c, chargement.connexion, r)
    assert bilan.par_methode["nom dans le même code postal"] == 2
    assert bilan.echecs == {"900000322": ECHEC_ABSENT_CP, "900000323": ECHEC_ABSENT_CP,
                            "900000324": ECHEC_ABSENT_CP, "900000325": ECHEC_ABSENT_CP}

    demandes, sirens = a_chercher_dans_le_departement(c, bilan)
    assert demandes == {("31", "10")} and sorted(sirens) == ["900000322", "900000323", "900000324", "900000325"]
    asyncio.run(en_ligne.charger_departements(chargement, demandes, transport=transport, rythme=rythme_rapide()))
    plage = [u.params for u in faux.appels if "Code postal (coord. structure)__greater" in u.params][0]
    assert plage["Code postal (coord. structure)__greater"] == "31000"
    assert plage["Code postal (coord. structure)__strictly_less"] == "32000"
    second = rattacher(c, chargement.connexion, sirens=sirens)
    assert second.par_methode["nom et prénom uniques dans le département"] == 1
    assert second.echecs == {"900000323": ECHEC_HOMONYMES, "900000324": ECHEC_ABSENT, "900000325": ECHEC_ABSENT}

    pros = {r["siren"]: r["identifiant"] for r in c.execute("SELECT siren, identifiant FROM professionnels")}
    assert pros == {"900000320": "RPPS 10000000101", "900000321": "RPPS 10000000102",
                    "900000322": "RPPS 10000000103"}
    tel = c.execute("SELECT numero FROM telephones WHERE siren = '900000322'").fetchone()[0]
    assert tel == "05 61 00 00 03"


def test_departement_pas_lu_pas_de_rattachement(base):
    """Sans les lignes de tout le département, un homonyme pourrait manquer : rien."""
    c, r = base
    ajouter(c, r, "900000322", "PAUL QUILLEBEC", "médecin", nature="1000", cp="31000")
    dirigeant(c, "900000322", "QUILLEBEC", "PAUL", None)
    chargement = en_ligne.Chargement(connexion=en_ligne.ouvrir_officiel(":memory:"))
    chargement.connexion.execute("INSERT INTO fichiers VALUES ('sante', 'p', '2026-12-09', '2026-12-09', 1, 0)")
    from app.officiel.fichiers import ligne_sante_api
    chargement.connexion.execute(f"INSERT INTO sante VALUES ({', '.join('?' * 20)})",
                                 ligne_sante_api(LIGNES_SANTE[2]))
    bilan = rattacher(c, chargement.connexion, r)
    assert bilan.rattaches == 0 and bilan.echecs["900000322"] == ECHEC_ABSENT_CP


# ---------- 3. Nettoyage de la base ----------

def test_nettoyage_simulation_puis_application(base):
    c, r = base
    maintenant = datetime.now().isoformat(timespec="seconds")
    ajouter(c, r, "900000330", "EXEMPLEVILLE IMMOBILIER", "agent immobilier", rang=1)
    ajouter(c, r, "900000331", "SCP ESPAGNOLA ET ASSOCIES", "notaire", rang=2)
    c.execute("INSERT INTO sites (siren, statut, url, domaine, source, raison, lu_le) VALUES ('900000330', 'trouvé', 'https://metropole.exempleville.test/', "
              "'metropole.exempleville.test', ?, 'nom complet du cabinet sur la page (exempleville)', ?)",
              (SOURCE_DEVINE, maintenant))
    c.execute("INSERT INTO sites (siren, statut, url, domaine, source, raison, lu_le) VALUES ('900000331', 'trouvé', 'https://espagnola.test/', 'espagnola.test', "
              "'OpenStreetMap', 'nom du cabinet sur la page', ?)", (maintenant,))
    for siren, adresse in (("900000330", "direction@mairie-exempleville.test"), ("900000331", "contact@espagnola.test"),
                           ("900000331", "support@hebergeur-exemple.test"), ("900000331", "contact@yoursite.com")):
        c.execute("INSERT INTO emails (siren, adresse, statut, raison, source_url, lu_le) "
                  "VALUES (?, ?, 'générale', 'test', 'https://x.test/', ?)", (siren, adresse, maintenant))
    for siren, numero in (("900000330", "05 61 00 00 30"), ("900000331", "05 61 00 00 31"),
                          ("900000331", "01 77 00 00 31")):
        c.execute("INSERT INTO telephones (siren, numero, type, source_url, lu_le, source) "
                  "VALUES (?, ?, 'fixe', 'https://x.test/', ?, 'site')", (siren, numero, maintenant))
    c.execute("INSERT INTO personnes (siren, prenom, nom, titre, decideur, rang, source_url, lu_le) "
              "VALUES ('900000330', 'Jean', 'Exemple', 'Directeur', 1, 40, 'https://x.test/', ?)", (maintenant,))
    c.execute("INSERT INTO suivi VALUES ('900000330', 'Contacté', NULL, ?)", (maintenant,))
    c.execute("INSERT INTO notes (siren, texte, cree_le) VALUES ('900000330', 'note', ?)", (maintenant,))
    c.commit()

    pages = {("metropole.exempleville.test", "/"): html("Métropole d'Exempleville — Exempleville immobilier"),
             ("espagnola.test", "/"): html("Office notarial Espagnola, notaires à Toulouse (31000)")}
    temps = FauxTemps()
    plan = asyncio.run(preparer(c, transport_sites=_transport_public(pages, {}),
                                politesse=Politesse(horloge=temps.horloge, sommeil=temps.sommeil)))
    # Simulation : rien n'a changé
    assert c.execute("SELECT COUNT(*) FROM emails").fetchone()[0] == 4
    assert [rv.siren for rv in plan.retires] == ["900000330"]
    assert plan.retires[0].a_retirer["e-mails"] == 1 and plan.retires[0].a_retirer["personnes"] == 1
    assert sorted(a for _, a, _ in plan.emails_hors_domaine) == ["contact@yoursite.com", "support@hebergeur-exemple.test"]
    assert [n for _, n, _ in plan.telephones_douteux] == ["01 77 00 00 31"]

    compte = appliquer(c, plan)
    assert compte["sites passés en douteux"] == 1 and compte["e-mails retirés"] == 3
    assert c.execute("SELECT statut FROM sites WHERE siren = '900000330'").fetchone()[0] == "douteux"
    assert c.execute("SELECT COUNT(*) FROM telephones WHERE siren = '900000330'").fetchone()[0] == 0
    assert c.execute("SELECT COUNT(*) FROM personnes").fetchone()[0] == 0
    assert [e[0] for e in c.execute("SELECT adresse FROM emails")] == ["contact@espagnola.test"]
    # suivi et notes intacts
    assert c.execute("SELECT statut FROM suivi WHERE siren = '900000330'").fetchone()[0] == "Contacté"
    assert c.execute("SELECT COUNT(*) FROM notes").fetchone()[0] == 1
    # numéro parisien : caché du tableau, visible sur la fiche avec la mention
    ligne = next(l for l in liste(c) if l["siren"] == "900000331")
    assert ligne["telephone"] == "05 61 00 00 31"
    douteux = [t for t in fiche(c, "900000331").telephones if t.valeur == "01 77 00 00 31"][0]
    assert "douteux" in douteux.detail


# ---------- Contrôle des faux, test de Lyon (11/12/2026) ----------

def test_fondateur_historique_pas_decideur():
    from app.lecture.personnes import depuis_les_phrases
    page = ("<p>Nous devons notre notoriété à notre fondateur, Me Raymond ZORVANE, "
            "qui a su dès son installation en 1959 faire des choix innovants.</p>")
    assert depuis_les_phrases(page, "https://x.test/") == []
    recent = "<p>Fondée en 2005 par Me Gérald ZORVANE, l'étude dessert la métropole.</p>"
    assert [p.nom_complet for p in depuis_les_phrases(recent, "https://x.test/")] == ["Gérald Zorvane"]


def test_pas_d_adresse_devinee_sans_proprietaire_connu():
    """« vmarmey-ravau@ » (initiale + nom composé) ne doit pas faire croire au format « prénom-nom »."""
    personnes = [("Raymond", "Zorvane"), ("Valérie", "Quillebec Exemple")]
    emails = C.classer_emails([("vquillebec-exemple@etude.test", "u")], personnes, [("Raymond", "Zorvane")])
    assert [e.statut for e in emails] == [C.PUBLIEE]          # rien de deviné
    # format confirmé par une personne nommée : déduction permise
    emails = C.classer_emails([("c.dupont@etude.test", "u")], [("Claire", "Dupont"), ("Hugo", "Zorvane")],
                              [("Hugo", "Zorvane")])
    assert any(e.adresse == "h.zorvane@etude.test" and e.statut == C.DEVINEE for e in emails)


def test_eleve_avocate_pas_decideur():
    """Test de Bordeaux (11/12/2026) : « Élève Avocate » affichée comme décideur."""
    from app.lecture.personnes import rang
    for titre in ("Élève Avocate", "Élève avocat", "Avocate stagiaire", "Étudiante en droit", "Médecin remplaçant"):
        assert rang(titre) == 10, titre
    assert rang("Avocat associé et Présidente") == 100


def test_numero_du_prestataire_web_ignore():
    """Test de Nantes (11/12/2026) : numéros de l'agence web et de l'hébergeur dans les mentions légales."""
    page = ("<h2>Éditeur du site</h2><p>Pharmacie Exemple, 3 rue de l'Exemple 44000 Nantes. "
            "Téléphone : 02 40 00 00 01</p>"
            "<h2>Conception &amp; développement</h2><p>Agence Exemple, 11 rue de l'Écu 44000 Nantes, "
            "téléphone : 02 40 00 00 02</p>"
            "<h2>Hébergeur</h2><p>Hébergeur Exemple, <a href='tel:+33240000003'>02 40 00 00 03</a></p>")
    assert C.telephones_de_la_page(page) == ["02 40 00 00 01"]
    # Un numéro du cabinet placé après « Nous contacter » reste gardé
    assert C.telephones_de_la_page("<p>Site réalisé par Exemple.</p><h3>Nous contacter</h3><p>02 40 00 00 04</p>") \
        == ["02 40 00 00 04"]


def test_fax_dans_le_texte_du_lien_tel():
    """Test de Nantes : <a href="tel:…">Fax : 02 …</a> n'est pas un téléphone."""
    page = ('<a href="tel:0240000001">Tél. : 02 40 00 00 01</a><br>'
            '<a href="tel:0240000002">Fax : 02 40 00 00 02</a>')
    assert C.telephones_de_la_page(page) == ["02 40 00 00 01"]


def test_adresse_ou_phrase_pas_un_titre():
    """Test de Nantes : « Technopôle Exemple — 2 Av. du Président… » et « Test Angine — La pharmacien
    réalise des tests » ne sont pas des personnes."""
    from app.lecture.personnes import est_un_titre, depuis_les_lignes
    assert not est_un_titre("2 Av. du Président Pierre Exemple")
    assert not est_un_titre("La pharmacien réalise des tests angine")
    assert est_un_titre("Pharmacienne titulaire")
    page = ("<div><h3>Test Angine</h3><p>La pharmacien réalise des tests angine</p></div>"
            "<div><h3>Technopôle Exemple</h3><p>2 Av. du Président Pierre Exemple</p></div>"
            "<div><h3>Hélène Zorvane</h3><p>Pharmacienne titulaire</p></div>")
    assert [p.nom_complet for p in depuis_les_lignes(page, "https://x.test/")] == ["Hélène Zorvane"]


def test_site_a_plusieurs_agences_seulement_celle_du_cabinet():
    """Test d'Angers (11/12/2026) : un site national liste toutes ses agences."""
    page = ("<p>Siège, 12 rue Exemple, 31000 Toulouse 05 61 00 00 01</p>"
            "<p>Agence Pays de la Loire, 13 rue Exemple, 49000 Angers 06 50 00 00 02</p>"
            "<p>Agence Réunion, 2 rue Exemple, 97400 Saint-Denis 06 92 00 00 03</p>")
    assert C.numeros_d_autres_agences(page, ["49000"]) == {"05 61 00 00 01", "06 92 00 00 03"}
    assert C.numeros_d_autres_agences(page, ["75001"]) == set()          # cabinet absent : rien écarté
    assert C.numeros_d_autres_agences("<p>1 rue X 49000 Angers 02 41 00 00 01</p>", ["49000"]) == set()


def test_site_d_une_autre_societe_douteux():
    """Test de Vannes (11/12/2026) : le nom et le code postal sont sur l'accueil, mais les mentions
    légales donnent le SIRET d'une autre société → ce n'est pas le site du cabinet."""
    accueil = html("<h1>Espagnola</h1><p>10 rue Exemple, 31000 Toulouse</p>"
                   "<a href='/mentions-legales'>Mentions légales</a>")
    autre = html("Société Espagnola Conseil, SIRET 900 000 399 00015. "
                 "Hébergeur : Hébergeur Exemple, RCS 900 000 398.")
    pages = {("espagnola.test", "/"): accueil, ("espagnola.test", "/mentions-legales"): autre}
    v = _verifier(pages, "https://espagnola.test/")
    assert v.statut == DOUTEUX and "900000399" in v.raison
    # Seul le numéro de l'hébergeur : pas un conflit
    pages[("espagnola.test", "/mentions-legales")] = html("Hébergeur : Hébergeur Exemple, RCS 900 000 398.")
    assert _verifier(pages, "https://espagnola.test/").statut == TROUVE
    # Le SIREN du cabinet à côté d'un autre (groupe) : pas un conflit
    pages[("espagnola.test", "/mentions-legales")] = html("SCP Espagnola RCS 900 000 301 ; filiale RCS 900 000 399")
    v = _verifier(pages, "https://espagnola.test/")
    assert v.statut == TROUVE and "SIREN" in v.raison
    # SIRET puis SIREN du cabinet collés, éditeur = agence web (nettoyage du 11/12/2026) : pas un conflit
    pages[("espagnola.test", "/mentions-legales")] = html(
        "SELARL Espagnola, N° Siret : 900 000 301 00035 – 900 000 301 RCS Toulouse. "
        "Editeur du site : AGENCE EXEMPLE SARL, immatriculée au RCS sous le n° 900 000 397 00035")
    v = _verifier(pages, "https://espagnola.test/")
    assert v.statut == TROUVE and "SIREN" in v.raison


def test_domaine_devine_d_un_repreneur_refuse():
    """Mesure du 11/12/2026 : le domaine au nom d'une ancienne société appartient à son repreneur
    (même commune, autre rue, pas de SIREN). Le nom + le code postal ne prouvent plus un domaine deviné."""
    repreneur = html("<h1>Espagnola</h1><p>Exemple Reprise SAS, 5 avenue Autre, 31000 Toulouse</p>")
    assert _verifier({("espagnola.test", "/"): repreneur}, "https://espagnola.test/", exigeant=True).statut == DOUTEUX
    # trouvé par OSM ou par un moteur (pas deviné) : le code postal reste une preuve
    assert _verifier({("espagnola.test", "/"): repreneur}, "https://espagnola.test/").statut == TROUVE
    # la rue du cabinet : prouvé, même deviné
    vrai = html("<h1>Étude Espagnola</h1><p>10 place Alfonse Jourdaine, 31000 Toulouse</p>")
    assert _verifier({("espagnola.test", "/"): vrai}, "https://espagnola.test/", exigeant=True).statut == TROUVE


def test_telephone_osm_seulement_si_le_lieu_est_sur():
    """Mesure du 11/12/2026 : « nom proche à 1,5 km » donnait des numéros faux (un médecin pour une
    SCP d'avocats). Sans site prouvé, tous les mots forts du nom et moins de 300 m sont exigés."""
    from app.sites.osm import LieuOSM, lieu_sur
    def lieu(nom, lat=43.6, lon=1.44):
        return LieuOSM(nom=nom, url=None, latitude=lat, longitude=lon, osm_id="node/1", telephone="05 61 00 00 01")
    assert lieu_sur("SCP ESPAGNOLA ET ASSOCIES", ("TOULOUSE",), 43.6, 1.44, lieu("Étude Espagnola"))
    assert not lieu_sur("SCP ESPAGNOLA ET ASSOCIES", ("TOULOUSE",), 43.6, 1.44, lieu("Dr Espagnolo"))
    assert not lieu_sur("SCP ESPAGNOLA ET ASSOCIES", ("TOULOUSE",), 43.6, 1.44, lieu("Étude Espagnola", lat=43.61))  # 1,1 km
    assert not lieu_sur("TOULOUSE IMMOBILIER", ("TOULOUSE",), 43.6, 1.44, lieu("Toulouse Immobilier"))  # aucun mot fort


def test_telephone_osm_lieu_d_un_autre_cabinet():
    """Contrôle des mesures du 11/12/2026 : deux téléphones OSM faux.
    Bordeaux : une pharmacie « d'Albret » avait le numéro du cabinet DENTAIRE « d'Albret » voisin.
    Toulouse : « Pharmacie Dispan » avait le numéro de « Pharmacie Dispan Puig », autre officine."""
    from app.sites.osm import LieuOSM, lieu_sur
    def lieu(nom, genre=None):
        return LieuOSM(nom=nom, url=None, latitude=43.6, longitude=1.44, osm_id="node/1",
                       telephone="05 61 00 00 01", genre=genre)
    # type d'un autre métier : jamais
    assert not lieu_sur("PHARMACIE D' ZORVALE", (), 43.6, 1.44, lieu("Cabinet dentaire Zorvale", "dentist"), "pharmacie")
    assert lieu_sur("PHARMACIE D' ZORVALE", (), 43.6, 1.44, lieu("Pharmacie Zorvale", "pharmacy"), "pharmacie")
    assert lieu_sur("PHARMACIE ZORVALE", (), 43.6, 1.44, lieu("Pharmacie Zorvale", "yes"), "pharmacie")  # type général
    # le lieu porte un nom de plus que le cabinet : un autre cabinet
    assert not lieu_sur("PHARMACIE ZORVALE", (), 43.6, 1.44, lieu("Pharmacie Zorvale Quintavo", "pharmacy"), "pharmacie")
    assert lieu_sur("MARIE ZORVALE-QUINTAVO (QUINTAVO)", (), 43.6, 1.44,
                    lieu("Pharmacie Zorvale Quintavo", "pharmacy"), "pharmacie")
