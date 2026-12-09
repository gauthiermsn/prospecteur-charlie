"""Lot B, partie 3 : le contexte en phrases, sans IA, sans rien inventer."""

from datetime import date

from app.contexte import phrase_contexte
from app.personnes import Personne

AUJOURDHUI = date(2026, 12, 9)


def test_phrase_complete():
    michel = Personne("Michel", "Didier-Balestier", decideur=True,
                      autres_societes=[{"libelle": "SCI"}, {"libelle": "SCI"}, {"libelle": "holding"}])
    texte = phrase_contexte(categorie="avocat", date_creation="1981-03-02", tranche="01", distance_km=1.2,
                            personnes=[michel], finances=[("2023", 310_000)],
                            specialites=["droit des sociétés", "successions"], site_lu=True, aujourdhui=AUJOURDHUI)
    assert texte == ("Cabinet d'avocats créé en 1981 (45 ans), 1 ou 2 salariés, à 1 km. "
                     "Dirigé par Michel DIDIER-BALESTIER, qui dirige aussi 2 SCI et une holding. "
                     "Chiffre d'affaires 2023 : 310 k€ (années précédentes non publiées). "
                     "Spécialités lues sur le site : droit des sociétés, successions.")


def test_rien_d_invente_quand_tout_manque():
    texte = phrase_contexte(categorie="pharmacie", date_creation="1900-01-01", tranche="NN", distance_km=None,
                            personnes=[Personne("Anne", "Petit", decideur=False)], finances=[], specialites=[],
                            site_lu=False, aujourdhui=AUJOURDHUI)
    assert texte == ("Pharmacie date de création non publiée, effectif non publié, distance non publiée. "
                     "Dirigeant non publié. Chiffre d'affaires non publié.")


def test_deux_dirigeants_et_deux_annees():
    a = Personne("Claire", "Exemple", decideur=True)
    b = Personne("Jean", "Modele", decideur=True, autres_societes=[{"libelle": "SCI"}])
    texte = phrase_contexte(categorie="notaire", date_creation="2026-06-01", tranche="11", distance_km=0.4,
                            personnes=[a, b], finances=[("2024", 1_250_000), ("2023", 980_000)],
                            specialites=[], site_lu=True, aujourdhui=AUJOURDHUI)
    assert "Office notarial créé en 2026 (moins d’un an), 10 à 19 salariés, à 0,4 km." in texte
    assert "Dirigé par Claire EXEMPLE et Jean MODELE, qui dirige aussi une SCI." in texte
    assert "Chiffre d'affaires 2024 : 1,2 M€ (2023 : 980 k€)." in texte
    assert texte.endswith("Spécialités : non publiées sur le site.")
