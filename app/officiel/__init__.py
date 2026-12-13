"""Sources officielles ouvertes, interrogées en ligne (API tabulaire de data.gouv.fr).

- Annuaire Santé (RPPS, Agence du numérique en santé) : médecins, dentistes, pharmaciens.
- FINESS d'Atlasanté (ARS) : pharmacies d'officine.
- Annuaire des avocats de France (Conseil national des barreaux).

Rien n'est téléchargé chez le CGP : les lignes utiles sont lues pour les codes postaux
des cabinets choisis et rangées dans une base SQLite en mémoire (voir en_ligne.py).
"""
