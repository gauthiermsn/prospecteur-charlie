"""Fiche de contexte : ne jamais inventer, une information absente s'affiche « non publiée »."""

from datetime import date

from tests.test_registre import base, rechercher  # noqa: F401  (base : fixture)

from app.contexte import NON_PUBLIE, anciennete, effectif, etablissements, fiche, montant

AUJOURDHUI = date(2026, 12, 8)


def test_fiche_complete(base):
    bilan, _ = rechercher(base, metiers=("medecins",))
    f = fiche(base, "900000502", bilan.recherche_id, AUJOURDHUI)
    assert f.type_cible == "client direct"
    assert f.valeur("Activité") == "médecin · médecine générale"
    assert f.valeur("Où").endswith("EXEMPLEVILLE · à 1,1 km")
    assert f.valeur("Depuis") == "créé le 15 janvier 1998 (28 ans d'existence)"
    assert f.valeur("Effectif") == "10 à 19 salariés (2024)"
    assert f.valeur("Établissements") == "2 ouverts (3 au total)"
    assert f.valeur("Chiffre d'affaires") == "1,5 M€ (2024)"   # dernière année publiée
    assert f.valeur("Résultat net") == "95 k€ (2024)"
    assert f.source.startswith("API Recherche d'entreprises") and f.lu_le


def test_fiche_avec_informations_absentes(base):
    bilan, _ = rechercher(base, metiers=("medecins",))
    f = fiche(base, "900000501", bilan.recherche_id, AUJOURDHUI)
    assert f.valeur("Effectif") == NON_PUBLIE           # tranche NN
    assert f.valeur("Chiffre d'affaires") == NON_PUBLIE
    assert f.valeur("Résultat net") == NON_PUBLIE
    assert f.valeur("Établissements") == "1 ouvert"
    assert f.valeur("Depuis") == "créé le 3 septembre 2012 (14 ans d'existence)"


def test_formats():
    assert NON_PUBLIE == "non publiée"
    assert anciennete(None) == anciennete("1900-01-01") == anciennete("pas une date") == NON_PUBLIE
    assert anciennete("2026-06-01", AUJOURDHUI) == "créé le 1er juin 2026 (moins d'un an d'existence)"
    assert anciennete("2025-12-08", AUJOURDHUI) == "créé le 8 décembre 2025 (1 an d'existence)"
    assert effectif("NN", None) == effectif(None, None) == NON_PUBLIE
    assert effectif("00", "2024") == "0 salarié (2024)"
    assert montant(None) == NON_PUBLIE
    assert (montant(506), montant(-12500), montant(21106421)) == ("506 €", "-13 k€", "21,1 M€")
    assert etablissements(None, None) == NON_PUBLIE
