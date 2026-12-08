# Étape 5 : vérification des e-mails (Reoon, en option)

1. **Clés** (app/cles.py) : un seul endroit pour lire, enregistrer et effacer une clé
   dans le coffre Windows (service « prospecteur-charlie », noms « serper » et « reoon »),
   ou dans les variables SERPER_API_KEY / REOON_API_KEY. Jamais dans le code ni la base.
2. **Reoon** (app/emails/reoon.py), adapté de verify_reoon de Sellbird : mode « power »,
   la clé n'apparaît jamais dans un message ; verdict traduit en
   vérifiée / risquée (le serveur accepte tout) / invalide / non concluante.
3. **Vérification** (app/emails/verification.py) : pour les cabinets sélectionnés,
   chaque adresse pas encore vérifiée, les déduites d'abord, puis les publiées, puis les
   générales. 4 en parallèle, 2 par seconde au plus. Résultat, détail, date et service
   gardés sur la ligne de l'adresse. Utilisation comptée par mois (utilisation_reoon).
   Clé refusée ou crédits épuisés : on s'arrête proprement avec un message en français.
4. **Sans clé** : rien n'est envoyé ; les statuts restent « publiée / générale / déduite »,
   sans vérification. fiabilite() donne le libellé à afficher dans les écrans.
5. Tests hors ligne : réponses Reoon fictives.
