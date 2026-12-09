"""Sources officielles ouvertes (Licence Ouverte 2.0), téléchargées à la demande.

- Annuaire Santé (RPPS, Agence du numérique en santé) : médecins, dentistes, pharmaciens.
- FINESS « Structures » (Agence du numérique en santé) : pharmacies d'officine.
- Annuaire des avocats de France (Conseil national des barreaux).

Les fichiers sont lus en continu (jamais entièrement en mémoire) ; seules les colonnes
utiles sont gardées, dans une base à part (officiel.sqlite) du dossier de données.
"""
