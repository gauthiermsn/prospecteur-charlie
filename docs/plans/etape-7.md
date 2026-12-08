# Étape 7 : écrans branchés

1. **Moteur** (app/moteur.py) : la recherche tourne dans un fil à part avec sa propre
   connexion à la base : lister + sélectionner (150), sites, lecture, vérification
   (si clé Reoon), fiches (+ LinkedIn si clé Serper). Avancement lu dans la base
   (vrais comptes), pourcentage pondéré. « Arrêter » annule proprement ; ce qui est
   enregistré reste. Une seule recherche à la fois. « 150 de plus » relance les étapes
   sur le lot suivant de la même recherche.
2. **Serveur** (app/main.py) : écrans sur la base ; petites adresses /api pour les
   boutons ; sécurité locale (Host et Origin contrôlés, JSON obligatoire pour
   modifier) ; dépendances remplaçables pour les tests.
3. **Écran 1** : lecture du site du CGP, spécialités → cibles proposées, estimation
   réelle au registre (une requête par code, 1 résultat), option « afficher quand
   même les refus de prospection » décochée, bouton Chercher.
4. **Écran 2** : progression des 5 étapes rafraîchie toutes les 1,5 s, « Voir les
   premiers résultats » dès que la sélection existe, Arrêter.
5. **Écran 3** : tous les cabinets sélectionnés (prospects.py), tri distance puis
   ancienneté, meilleur e-mail avec sa fiabilité, suivi enregistré, « 150 de plus ».
6. **Écran 4** : fiche complète avec source et date de chaque information, rappel RGPD,
   suivi, date de RDV, notes, suppression (avec confirmation).
7. app/donnees_fictives.py est gardé mais n'est plus utilisé.
