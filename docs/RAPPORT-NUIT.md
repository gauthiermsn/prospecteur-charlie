# Rapport de nuit (8 au 9 décembre 2026)

Tout ce que demandait la consigne de nuit est fait, testé hors ligne et envoyé sur GitHub.
Aucun test réel, aucune requête vers les vraies API ni les sites des cabinets, aucune clé
dans le code, aucune release. **191 tests passent.**

Les choix que j'ai faits à ta place sont dans **[QUESTIONS-DEMAIN.md](QUESTIONS-DEMAIN.md)**
(22 points, chacun avec les autres options possibles).

## Ce qui est fait

| Étape | Commit | En une phrase |
|---|---|---|
| Lot A | a693081 | OpenStreetMap cherche aussi pharmacies, médecins, dentistes et santé, et garde le téléphone fixe des lieux sans site ; domaine deviné puis vérifié (gratuit) ; lien LinkedIn du décideur par Serper (on garde seulement l'adresse, la page n'est jamais ouverte). |
| Étape 5 | 4a9d83a | Vérification des e-mails par Reoon si tu as une clé : « vérifiée », « risquée », « invalide » ; sans clé, rien n'est envoyé. |
| Étape 6 | e1643cc | Lecture de ton site → tes spécialités → cibles proposées ; fiche de contexte complète où chaque information a sa source et sa date. |
| Étape 7 | d6f6814 | Les écrans marchent sur la vraie base : recherche en arrière-plan (5 étapes, Arrêter, premiers résultats), Mes prospects, fiche, suivi. |
| Étape 8 | a2295d5 | Suivi et notes enregistrés, export Excel, réglages (clés dans le coffre Windows, dossier, sauvegarde, sans suite depuis 6 mois). Alpine.js et polices sont maintenant dans le projet : plus rien n'est chargé depuis internet. |
| Étape 9 | dc56ef8 | Le .exe se construit (version dossier) et démarre ; GitHub Actions le construit à chaque push et le dépose dans l'onglet Actions. |

Plans détaillés : docs/plans/ (lot-a, etape-5 à etape-9).

## Comment tester toi-même

1. **Les tests automatiques** (1 minute, sans internet) :
   `.venv\Scripts\python -m pytest -q -p no:cacheprovider`
   → doit finir par « 191 passed ».
2. **Le banc de lecture** : `.venv\Scripts\python scripts\banc_lecture.py` → « 111 / 111 · 100 % ».
3. **L'application** : `.venv\Scripts\python -m app` (le navigateur s'ouvre).
   - **Réglages** : colle une clé Serper ou Reoon si tu en as une → le champ se vide et
     il s'affiche « enregistrée (…xxxx) ». La clé n'est plus jamais montrée.
   - **Nouvelle recherche** : tape ton site, clique « Lire » → tes spécialités se cochent
     et les cibles changent. Tape une ville : un nombre apparaît sous le rayon.
     ⚠️ Cliquer « Chercher » lance un **vrai** test sur la ville (registre, OpenStreetMap,
     sites des cabinets). Fais-le seulement quand tu veux, sur 10 km d'abord.
   - **Recherche en cours** : la barre avance, chaque étape affiche son compte ;
     « Voir les premiers résultats » apparaît vite ; « Arrêter » garde ce qui est trouvé.
   - **Mes prospects** : change un suivi, recharge la page → il est gardé. « Exporter
     en Excel » télécharge un fichier avec 3 onglets (Prospects, Contacts, Lisez-moi).
   - **Fiche** : chaque ligne indique sa source et sa date ; ajoute une note ; le rappel
     RGPD est en bas à droite ; « Supprimer ce cabinet » demande confirmation.
4. **Le .exe** : `.venv\Scripts\python outils\construire_exe.py` (2 minutes), puis
   double-clic sur `dist\Prospecteur Charlie\Prospecteur Charlie.exe`.
   Vérification sans fenêtre : `"dist\Prospecteur Charlie\Prospecteur Charlie.exe" --auto-test` → « Auto-test : OK ».
5. **GitHub Actions** : sur github.com/gauthiermsn/prospecteur-charlie, onglet
   **Actions** → « Construire le .exe » → l'artifact « Prospecteur-Charlie-windows »
   en bas de la page de la construction.

## Ce qui reste incertain ou fragile

- **Je n'ai pas pu regarder les écrans** : le navigateur de contrôle n'était pas
  disponible. Les écrans sont vérifiés automatiquement (ils répondent, les données
  sont justes, le JavaScript est valide), mais la mise en page des nouveaux éléments
  (sources sous chaque information, case « refus de prospection », messages d'erreur)
  est à regarder demain, aussi sur petit écran.
- **Je n'ai pas pu suivre la construction GitHub Actions** (l'outil `gh` n'est pas
  installé ici). Le même enchaînement marche sur cet ordinateur ; à vérifier dans
  l'onglet Actions.
- **Rien n'a été essayé en vrai** : domaine deviné, OpenStreetMap santé, LinkedIn et
  Reoon sont testés seulement avec des réponses fictives. Le premier test réel dira
  le vrai taux de sites trouvés.
- **Le coffre Windows depuis le .exe** n'a pas été essayé (voir question 21).
- **Licence des polices** : le texte officiel OFL 1.1 doit être ajouté avant de
  distribuer le .exe (question 17).
- **LinkedIn** : stocker l'adresse d'un profil est une donnée personnelle ; à faire
  valider par le juriste avec les autres points en attente (refus de prospection,
  dates de naissance des dirigeants).
- **Fichier inutilisé** : app/donnees_fictives.py n'est plus utilisé (gardé, question 13).

## Les questions

→ **[QUESTIONS-DEMAIN.md](QUESTIONS-DEMAIN.md)**
