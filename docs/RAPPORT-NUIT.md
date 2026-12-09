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

---

# Lot B (9 décembre 2026) : plus de numéros, « qui est qui », corrections de Toulouse

Tout est fait, testé hors ligne, envoyé sur GitHub. **224 tests passent.** Aucun test réel
sur une ville. Seuls les fichiers officiels de santé et des avocats ont été téléchargés
(autorisé) pour étudier leur format, hors du dépôt. Choix à valider : section « Lot B » de
[QUESTIONS-DEMAIN.md](QUESTIONS-DEMAIN.md) (14 points). Plan : docs/plans/lot-b.md.

## Ce qui est fait

| Partie | Commit | En une phrase |
|---|---|---|
| 5. Corrections de Toulouse | 30b35a2 | Les 150 sont répartis à parts égales entre les métiers cochés ; faux courtiers (bourse, change, or…) écartés ; messages techniques dans un journal, seuls les messages utiles affichés ; nombre de cabinets trouvés en direct pendant « Lister » ; second essai d'OpenStreetMap s'il était surchargé ; boutons qui passent à la ligne. |
| 1. Annuaires officiels | 8e54355 | Annuaire Santé (RPPS), FINESS et annuaire des avocats (CNB) : téléchargés au premier besoin ou depuis Réglages, rattachés aux cabinets seulement si le lien est sûr ; téléphones fixes et professionnels de chaque structure, avec source et date. |
| 2. « Qui est qui » | 63d8717 | Chaque personne une seule fois (registre + site + annuaires), son rôle clair, ses autres sociétés (SCI, holding…) si même nom, même prénom et même département. |
| 3. Contexte en phrases | 4aeff4c | « Cabinet d'avocats créé en 1981 (45 ans), 1 ou 2 salariés, à 1 km. Dirigé par …, qui dirige aussi 2 SCI et une holding. … » ; « non publié » sinon. Aussi dans l'export Excel. |
| 4. « Voir sur… » et saisie | 982902c | Boutons Google, LinkedIn, Doctolib (santé) ouverts par toi ; téléphone, e-mail et site modifiables à la main, jamais écrasés. |

## Les chiffres des fichiers officiels (fichiers du 8 décembre 2026)

| Source | Fichier téléchargé | Gardé | Colonnes gardées |
|---|---|---|---|
| Annuaire Santé (RPPS) | 835 Mo, 56 colonnes, ≈ 2,4 millions de lignes (toutes professions) | **339 558** lignes : médecins 217 786 (148 693 personnes), dentistes 57 027, pharmaciens 64 745 ; 138 261 lignes avec téléphone | 20 sur 56 |
| FINESS (structures) | 52 Mo compressé (767 Mo de JSON) | **19 869** pharmacies ouvertes, 17 111 avec téléphone | 9 |
| Avocats (CNB) | 9,5 Mo | **81 476** avocats, 71 191 avec le SIREN de leur structure, 5 018 avec une spécialité ; pas de téléphone | 10 sur 14 |

- Tout tient dans **officiel.sqlite : 116 Mo** (dossier de données). Import sur cet
  ordinateur : environ 35 s pour l'Annuaire Santé, 20 s pour FINESS, 1 s pour les avocats
  (sans compter le temps de téléchargement).
- 51 420 lignes de pharmaciens sont reliées à une pharmacie ouverte par le numéro FINESS.
- Notaires et experts-comptables : **aucun annuaire ouvert** trouvé.

## Comment tester

1. Tests automatiques : `.venv\Scripts\python -m pytest -q -p no:cacheprovider` → « 224 passed ».
2. `.venv\Scripts\python -m app`, puis **Réglages** → panneau « Annuaires officiels » :
   clique « Télécharger » sur « Annuaire des avocats (CNB) » (10 Mo, rapide) : la taille
   lue avance, puis « 81 476 lignes gardées » et la date des données. L'Annuaire Santé
   (840 Mo) prend plusieurs minutes selon ta connexion.
3. Une **recherche réelle** (quand tu le décides) avec médecins, dentistes, pharmacies ou
   avocats : à l'étape « Préparer les fiches », tu verras « rattachement des annuaires
   officiels », puis « … numéros des annuaires officiels ».
   - **Mes prospects** : les métiers sont équilibrés (ex. 9 métiers → 16 ou 17 chacun) ;
     petits liens « Google · LinkedIn · Doctolib » sous chaque cabinet.
   - **Fiche** : la phrase de contexte en haut ; « Les personnes » (rôle, source et date,
     « Dirige aussi ») ; boutons « Voir sur… » ; « Corriger ou compléter à la main » en
     bas du panneau téléphones (essaie un numéro, recharge, relance : il reste).
   - **Recherche en cours** : pendant « Lister les cabinets », le nombre trouvé avance ;
     plus de message « Le registre refuse le code 69.10Y ».
   - Le détail technique est dans `journal.txt` (dossier de données, bouton « Ouvrir le
     dossier » dans Réglages).

## Ce qui reste incertain

- **Recherche des autres sociétés par dirigeant jamais essayée en vrai** (paramètres de
  l'API d'après sa documentation). Si l'API les refuse, un message s'affiche et la
  recherche continue. À vérifier au prochain test réel.
- **Taux de rattachement réel inconnu** : le rattachement par SIREN est sûr ; pour les
  médecins sans SIRET dans l'annuaire (environ la moitié), il faut le même nom, prénom et
  code postal. Le prochain test réel donnera le vrai gain de numéros.
- **Annuaire Santé lourd** (835 Mo à télécharger, 116 Mo gardés) : voir la question 4
  (autre option : l'API de data.gouv.fr sans téléchargement).
- **Formats des fichiers officiels** : s'ils changent (colonnes renommées), l'import
  s'arrête proprement avec un message et l'ancienne version est gardée.
- **Écrans vérifiés en captures** (Edge sans fenêtre) : fiche, tableau, Réglages, petit
  écran. Corrigé au passage : les boutons « Télécharger » n'étaient pas cliquables.
