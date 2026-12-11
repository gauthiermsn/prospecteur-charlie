"""Boutons « Voir sur… » : des liens de recherche que le CGP ouvre lui-même dans son navigateur.

L'application ne les ouvre jamais et ne lit jamais ces pages (Google, Google Maps, LinkedIn,
Doctolib) : elle construit seulement l'adresse de la recherche (nom + métier + ville ; pour
Google Maps, nom + adresse, car Maps montre souvent le téléphone et le site).
Google et Google Maps sont les boutons principaux (« principal ») : l'outil pour compléter.
"""

from urllib.parse import quote_plus

METIERS_RECHERCHE = {
    "notaire": "notaire", "avocat": "avocat", "autre juridique": "juridique",
    "expert-comptable": "expert-comptable", "agent immobilier": "agence immobilière",
    "courtier": "courtier", "médecin": "médecin", "dentiste": "dentiste",
    "pharmacie": "pharmacie", "ingénierie": "bureau d'études ingénierie",
}
SANTE_DOCTOLIB = {"médecin", "dentiste"}


def _texte(*morceaux: str | None) -> str:
    vus, mots = set(), []
    for m in morceaux:
        for mot in (m or "").split():
            if mot.lower() not in vus:
                vus.add(mot.lower())
                mots.append(mot)
    return " ".join(mots)


def liens_voir(nom: str, categorie: str, ville: str | None, personne: str | None = None,
               adresse: str | None = None) -> list[dict]:
    """[{libelle, court, url, principal}] : Google, Google Maps (cabinet seulement), LinkedIn,
    et Doctolib pour les médecins et dentistes."""
    metier = METIERS_RECHERCHE.get(categorie, categorie or "")
    recherche = _texte(nom, metier, ville)
    liens = [
        {"libelle": "Voir sur Google", "court": "Google", "principal": True,
         "url": "https://www.google.com/search?q=" + quote_plus(recherche)},
    ]
    if personne is None:
        liens.append({"libelle": "Voir sur Google Maps", "court": "Google Maps", "principal": True,
                      "url": "https://www.google.com/maps/search/?api=1&query=" + quote_plus(_texte(nom, adresse or ville))})
    liens += [
        {"libelle": "Voir sur LinkedIn", "court": "LinkedIn", "principal": False,
         "url": "https://www.linkedin.com/search/results/all/?keywords=" + quote_plus(_texte(personne or nom, metier, ville))},
    ]
    if categorie in SANTE_DOCTOLIB:
        # Recherche Google limitée à doctolib.fr : l'adresse de recherche de Doctolib change souvent
        liens.append({"libelle": "Voir sur Doctolib", "court": "Doctolib", "principal": False,
                      "url": "https://www.google.com/search?q=" + quote_plus(f"site:doctolib.fr {_texte(personne or nom, ville)}")})
    return liens
