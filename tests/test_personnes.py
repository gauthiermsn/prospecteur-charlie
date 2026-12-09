"""Lot B, partie 2 : « qui est qui » et autres sociétés des dirigeants. Sans réseau."""

import asyncio

import httpx
import pytest

from tests.test_registre import charger

from app.base import ouvrir_base
from app.personnes import personnes_du_cabinet, resume_societes
from app.registre.autres_societes import chercher_autres_societes, departement, libelle_activite
from app.registre.client import Rythme


class Rapide:
    t = 0.0

    def horloge(self):
        return self.t

    async def sommeil(self, s):
        self.t += s


@pytest.fixture
def base(tmp_path):
    c = ouvrir_base(tmp_path / "p.sqlite")
    r = c.execute("INSERT INTO recherches (ville, code_insee, latitude, longitude, rayon_km, metiers, lancee_le, source) "
                  "VALUES ('Exempleville', '99001', 50, 3, 10, '[]', '2026-12-09', 'test')").lastrowid
    c.execute("INSERT INTO cabinets (siren, nom, categorie, raison_categorie, source, source_url, lu_le) "
              "VALUES ('900000001', 'SCP ALPHA ET BETA', 'notaire', 'test', 'registre', 'https://registre.example/900000001', '2026-12-09')")
    c.execute("INSERT INTO etablissements VALUES ('90000000100011', '900000001', '1 rue Exemple', '99000', 'EXEMPLEVILLE', 50, 3, 1.0, 1, 'test', '2026-12-09')")
    for nom, prenoms, qualite, protege in [("EXEMPLE", "Claire Marie", "Notaire associé", 0),
                                           ("[PROTÉGÉ]", "[PROTÉGÉ]", "Notaire associé", 1)]:
        c.execute("INSERT INTO dirigeants (siren, type, nom, prenoms, qualite, protege, source, lu_le) "
                  "VALUES ('900000001', 'personne', ?, ?, ?, ?, 'registre', '2026-12-09')", (nom, prenoms, qualite, protege))
    # La même personne lue sur le site, et une collaboratrice
    c.execute("INSERT INTO personnes (siren, prenom, nom, titre, decideur, rang, confirme_registre, source_url, lu_le) "
              "VALUES ('900000001', 'Claire', 'Exemple', 'Notaire associée', 1, 95, 1, 'https://etude-alpha.test/equipe', '2026-12-08')")
    c.execute("INSERT INTO professionnels (siren, prenom, nom, profession, specialite, role, mode, source, source_url, lu_le) "
              "VALUES ('900000001', 'Hugo', 'MARTIN', 'Avocat', 'Droit des sociétés', 'Avocat, prête serment en 2012', "
              "'EXEMPLEVILLE', 'Annuaire des avocats (CNB)', 'https://www.data.gouv.fr/x', '2026-11-15')")
    c.execute("INSERT INTO recherche_cabinets VALUES (?, '900000001', NULL, 1.0)", (r,))
    c.execute("INSERT INTO selections VALUES (?, '900000001', 1, '', '2026-12-09')", (r,))
    c.commit()
    yield c, r
    c.close()


class FauxSearch:
    def __init__(self):
        self.appels = []

    def __call__(self, requete):
        self.appels.append(dict(requete.url.params))
        assert requete.url.path == "/search"
        return httpx.Response(200, json=charger("dirigeant_autres_societes.json"))


def chercher(c, r, faux):
    rapide = Rapide()
    return asyncio.run(chercher_autres_societes(c, r, transport=httpx.MockTransport(faux),
                                                rythme=Rythme(100, horloge=rapide.horloge, sommeil=rapide.sommeil)))


def test_autres_societes_correspondance_sure(base):
    c, r = base
    faux = FauxSearch()
    bilan = chercher(c, r, faux)
    assert len(faux.appels) == 1                                   # le protégé n'est jamais cherché
    p = faux.appels[0]
    assert p["nom_personne"] == "EXEMPLE" and p["prenoms_personne"] == "Claire" and p["departement"] == "99"
    societes = {s["siren"]: s for s in c.execute("SELECT * FROM autres_societes")}
    # SCI et holding gardées ; homonyme d'un autre département, autre prénom, fermée,
    # le cabinet lui-même et une société dirigée par une personne morale : écartés
    assert set(societes) == {"900000201", "900000202"} and bilan.societes == 2
    assert societes["900000201"]["libelle"] == "SCI" and societes["900000202"]["libelle"] == "holding"
    assert societes["900000201"]["qualite"] == "Gérant"
    colonnes = [x[1] for x in c.execute("PRAGMA table_info(autres_societes)")]
    assert not any("naissance" in col for col in colonnes)        # jamais de date de naissance
    # Relance : pas de nouvelle requête
    faux2 = FauxSearch()
    chercher(c, r, faux2)
    assert faux2.appels == []


def test_qui_est_qui_fusionne_et_trie(base):
    c, r = base
    chercher(c, r, FauxSearch())
    personnes = personnes_du_cabinet(c, "900000001")
    assert [p.nom_affiche for p in personnes] == ["Claire EXEMPLE", "Hugo MARTIN"]   # une seule Claire, décideurs d'abord
    claire = personnes[0]
    assert claire.decideur and [r.valeur for r in claire.roles] == ["notaire associé", "notaire associée"]
    assert {r.source for r in claire.roles} == {"registre", "site du cabinet"}
    assert claire.resume_autres == "une SCI et une holding" or claire.resume_autres == "une holding et une SCI"
    hugo = personnes[1]
    assert not hugo.decideur and hugo.roles[0].valeur == "avocat"
    assert [d.valeur for d in hugo.details] == ["spécialités : Droit des sociétés", "prête serment en 2012"]
    assert all(r.date for p in personnes for r in p.roles)                          # source + date partout


def test_roles_sante(tmp_path):
    c = ouvrir_base(tmp_path / "s.sqlite")
    c.execute("INSERT INTO cabinets (siren, nom, categorie, raison_categorie, source, source_url, lu_le) "
              "VALUES ('900000005', 'PHARMACIE EPSILON', 'pharmacie', 't', 'r', 'https://registre.example', '2026-12-09')")
    for prenom, nom, prof, role, spec in [("Anne", "PETIT", "Pharmacien", "Adjoint", ""),
                                          ("Luc", "DURAND", "Pharmacien", "Titulaire d'officine", ""),
                                          ("Paul", "HENRY", "Médecin", "Titulaire de cabinet", "Spécialiste en Médecine Générale")]:
        c.execute("INSERT INTO professionnels (siren, prenom, nom, profession, specialite, role, source, source_url, lu_le) "
                  "VALUES ('900000005', ?, ?, ?, ?, ?, 'Annuaire Santé', 'https://www.data.gouv.fr/x', '2026-12-08')",
                  (prenom, nom, prof, spec, role))
    personnes = personnes_du_cabinet(c, "900000005")
    roles = {p.nom_affiche: (p.role_principal, p.decideur) for p in personnes}
    assert roles == {"Luc DURAND": ("pharmacien titulaire", True), "Anne PETIT": ("pharmacien adjoint", False),
                     "Paul HENRY": ("médecin titulaire du cabinet (Médecine Générale)", True)}
    assert personnes[-1].nom_affiche == "Anne PETIT"
    c.close()


def test_petites_fonctions():
    assert departement("59000") == "59" and departement("97400") == "974" and departement("2A004") is None
    assert departement("20000") == "2A" and departement("20200") == "2B"
    assert libelle_activite("6540", "68.20B") == "SCI" and libelle_activite("5710", "64.20Z") == "holding"
    assert libelle_activite("5499", "62.01Z") == "activité 62.01Z"
    assert resume_societes([{"libelle": "SCI"}, {"libelle": "SCI"}, {"libelle": "holding"}]) == "2 SCI et une holding"
