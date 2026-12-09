"""Sélection avant la recherche des sites : filtres, écarts comptés, ordre distance puis ancienneté."""

from tests.test_sites import ajouter, base, creer_recherche  # noqa: F401  (base : fixture)

from app.selection import (ECART_ASSOCIATION, ECART_EI, ECART_GRANDE, ECART_INCONNU, ECART_REFUS,
                           candidats, selectionner, trier)


def test_ecartes_comptes_avec_leur_raison(base):
    r = creer_recherche(base)
    ajouter(base, r, "900000201", "NOTAIRE PROCHE", "notaire", 50.01)
    ajouter(base, r, "900000202", "AVOCAT LOIN", "avocat", 50.08, tranche="01")
    ajouter(base, r, "900000203", "EI SANS SALARIE", "avocat", 50.01, nature="1000", tranche="NN")
    ajouter(base, r, "900000204", "EI SANS TRANCHE", "avocat", 50.01, nature="1000", tranche=None)
    ajouter(base, r, "900000205", "EI AVEC SALARIES", "avocat", 50.02, nature="1000", tranche="02")
    ajouter(base, r, "900000206", "REFUSE LA PROSPECTION", "notaire", 50.01, opposition=1)
    ajouter(base, r, "900000207", "JURIDIQUE INCONNU", "inconnu", 50.01)
    ajouter(base, r, "900000208", "COMPTABLE NON COCHE", "expert-comptable", 50.01)
    ajouter(base, r, "900000209", "ASSOCIATION EXEMPLE", "avocat", 50.01, nature="9220")
    ajouter(base, r, "900000210", "FONDATION EXEMPLE", "notaire", 50.01, nature="9300")
    ajouter(base, r, "900000211", "GRAND GROUPE EXEMPLE", "avocat", 50.01, taille_entreprise="GE")

    tri = trier(base, r, ["notaires", "avocats"])
    assert [c.siren for c in tri.choix] == ["900000201", "900000205", "900000202"]
    assert tri.ecartes == {ECART_EI: 2, ECART_REFUS: 1, ECART_INCONNU: 1,
                           ECART_ASSOCIATION: 2, ECART_GRANDE: 1}
    assert tri.choix[0].raison == "1,1 km · créé en 2010"
    assert not hasattr(tri.choix[0], "score")  # aucun score

    # Refus de prospection : caché par défaut, visible avec l'option (étape 7)
    assert "900000206" in [c.siren for c in candidats(base, r, ["notaires"], afficher_refus=True)]


def test_clients_directs_gardent_les_entrepreneurs_individuels(base):
    r = creer_recherche(base)
    ajouter(base, r, "900000301", "DOCTEUR EXEMPLE", "médecin", 50.01, nature="1000", tranche="NN")
    ajouter(base, r, "900000302", "CABINET DENTAIRE EXEMPLE", "dentiste", 50.02, nature="1000", tranche=None)
    ajouter(base, r, "900000303", "PHARMACIE EXEMPLE", "pharmacie", 50.03, nature="5499", tranche="02")
    ajouter(base, r, "900000304", "CENTRE DE SANTE ASSOCIATIF", "médecin", 50.01, nature="9220")
    ajouter(base, r, "900000305", "NOTAIRE SEUL", "notaire", 50.01, nature="1000", tranche="NN")
    tri = trier(base, r, ["medecins", "dentistes", "pharmacies", "notaires"])
    assert [c.siren for c in tri.choix] == ["900000301", "900000302", "900000303"]
    assert tri.ecartes == {ECART_ASSOCIATION: 1, ECART_EI: 1}


def test_ordre_tranches_de_1_km_puis_le_plus_ancien(base):
    r = creer_recherche(base)
    ajouter(base, r, "900000401", "RECENT TRES PROCHE", "notaire", 0, distance=0.2, creation="2020-01-01")
    ajouter(base, r, "900000402", "ANCIEN UN PEU PLUS LOIN", "notaire", 0, distance=0.9, creation="1985-03-01")
    ajouter(base, r, "900000403", "DATE INCONNUE", "notaire", 0, distance=0.1, creation=None)
    ajouter(base, r, "900000404", "DATE FICTIVE INSEE", "notaire", 0, distance=0.5, creation="1900-01-01")
    ajouter(base, r, "900000405", "TRES ANCIEN MAIS 2E KM", "notaire", 0, distance=1.4, creation="1950-01-01")
    choix = candidats(base, r, ["notaires"])
    assert [c.siren for c in choix] == ["900000402", "900000401", "900000403", "900000404", "900000405"]
    assert choix[2].raison == "0,1 km · date de création non publiée"


def test_selection_par_lots_de_150(base):
    r = creer_recherche(base)
    for i in range(320):
        ajouter(base, r, f"9100{i:05d}", f"CABINET {i}", "notaire", 50.0 + i / 10000)
    premier = selectionner(base, r, ["notaires"])
    deuxieme = selectionner(base, r, ["notaires"])  # « 150 de plus »
    troisieme = selectionner(base, r, ["notaires"])
    assert (len(premier), len(deuxieme), len(troisieme)) == (150, 150, 20)
    assert not {c.siren for c in premier} & {c.siren for c in deuxieme}
    assert base.execute("SELECT MAX(rang) FROM selections").fetchone()[0] == 320
    assert base.execute("SELECT raison FROM selections WHERE rang = 1").fetchone()[0].endswith("créé en 2010")


# ---------- Lot B : répartition équilibrée, faux courtiers ----------

from app.selection import Choix, pas_un_courtier, repartir


def _choix(categorie, n, debut=0):
    return [Choix(f"{categorie[:3]}{i:06d}", f"{categorie} {i}", categorie, 0.1 * i, "2000-01-01", "")
            for i in range(debut, debut + n)]


def test_repartition_a_parts_egales():
    tous = _choix("médecin", 80) + _choix("notaire", 40) + _choix("avocat", 40)
    lot = repartir(tous, 30)
    from collections import Counter
    assert Counter(c.categorie for c in lot) == {"médecin": 10, "notaire": 10, "avocat": 10}
    # dans chaque métier, les plus proches
    assert {c.siren for c in lot if c.categorie == "notaire"} == {f"not{i:06d}" for i in range(10)}


def test_places_restantes_donnees_aux_autres():
    tous = _choix("médecin", 80) + _choix("notaire", 1) + _choix("avocat", 4)
    lot = repartir(tous, 30)
    from collections import Counter
    assert Counter(c.categorie for c in lot) == {"médecin": 25, "notaire": 1, "avocat": 4}
    assert len(repartir(tous, 500)) == 85
    lot = repartir(_choix("médecin", 10) + _choix("notaire", 10) + _choix("avocat", 10), 10,
                   ["notaire", "avocat", "médecin"])
    assert Counter(c.categorie for c in lot) == {"notaire": 4, "avocat": 3, "médecin": 3}
    assert [c.distance_km for c in lot] == sorted(c.distance_km for c in lot)   # ordre final : distance


def test_faux_courtiers():
    for nom in ("Comptoir régional de bourse et de change", "Or en Cash", "Bureau de change",
                "Numismatique du Nord", "CPOR Devises"):
        assert pas_un_courtier(nom), nom
    for nom in ("Courtage Crédit Lille", "Horizon Financement", "Orpi Crédit", "Sorbonne Courtage"):
        assert not pas_un_courtier(nom), nom
