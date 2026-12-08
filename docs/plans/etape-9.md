# Étape 9 (partielle) : construction du .exe

1. lancer.py (point d'entrée) et `--auto-test` : démarre le serveur sur une base
   temporaire, vérifie que 5 adresses répondent, s'arrête. Aucune fenêtre, aucun réseau
   extérieur.
2. outils/construire_exe.py : PyInstaller version « dossier » (--onedir), fenêtre console
   (la fermer arrête l'application), gabarits, styles, Alpine.js, polices, LICENSE et
   NOTICE embarqués. requirements-construction.txt (pyinstaller 6.16.0).
3. .github/workflows/construire.yml : à chaque push sur main, sur Windows : tests, construction,
   auto-test du .exe, puis dépôt du dossier comme « artifact » (30 jours) dans l'onglet
   Actions. Pas de release, pas de mise en ligne.
4. Construit et vérifié sur cet ordinateur le 9 décembre 2026 (auto-test OK).
