# Questions pour demain (nuit du 8 décembre 2026)

Chaque fois qu'une décision n'était pas claire, j'ai pris l'option la plus prudente
et je l'ai notée ici, avec les autres options. Rien n'est définitif : dis-moi ce qui
ne te va pas.

## Lot A : OpenStreetMap, LinkedIn, domaine deviné

1. **Portables trouvés dans OpenStreetMap.** J'ai choisi de ne garder QUE les fixes
   (un 06/07 dans OSM peut être le portable personnel d'un praticien, et l'étape 4 dit
   « portable gardé seulement s'il est publié sur le site du cabinet »).
   Autres options : garder les portables OSM avec l'étiquette « mobile (OpenStreetMap) ».
2. **Lien LinkedIn : qui est cherché ?** Les décideurs lus sur le site (2 au plus) ;
   si le site n'en donne pas, les dirigeants du registre, SAUF ceux qui ont demandé
   que leurs données ne soient pas diffusées (« protégés »).
   Autres options : seulement les décideurs du site ; ou aussi les dirigeants du
   registre quand le site en donne déjà.
   À faire confirmer par un juriste : stocker l'adresse d'un profil LinkedIn est une
   donnée personnelle (source et date gardées, suppression possible avec le cabinet).
3. **Quand chercher LinkedIn ?** Après la lecture des sites, dans la même recherche
   (étape 7), et seulement si une clé Serper existe. Cela consomme 1 recherche Serper
   par personne (2 au plus par cabinet), en plus de la recherche du site.
   Autre option : un bouton « chercher LinkedIn » sur la fiche, à la demande (moins de
   quota consommé).
4. **Domaine deviné, activé par défaut.** Gratuit, 4 essais au plus par cabinet, sur des
   domaines .fr/.com qui ne sont peut-être pas ceux du cabinet (on lit leur robots.txt
   puis leur page d'accueil, poliment). Gardé seulement si le NOM COMPLET du cabinet est
   sur la page. Autres options : désactivé par défaut, réglable dans Réglages.
5. **Mots ajoutés aux mots « génériques »** (ne servent plus à reconnaître un cabinet) :
   monsieur, madame, docteur, pharmacie, officine, dentaire, médical, santé, ingénierie,
   bureau. Cela évite qu'une « Pharmacie X » soit confondue avec une « Pharmacie Y ».

## Étape 5 : Reoon

6. **Quelles adresses vérifier ?** Toutes celles des cabinets sélectionnés (déduites
   d'abord, puis publiées, puis générales). Cela peut consommer beaucoup de crédits
   Reoon (environ 1 à 3 par cabinet). Autres options : seulement les déduites et les
   nominatives ; ou un plafond par recherche réglable dans Réglages.
7. **Adresse invalide** : gardée en base avec « invalide » (pour savoir qu'elle ne
   marche pas), affichée en dernier sur la fiche. Autre option : la masquer.

## Étape 6 : spécialités et cibles

8. **Deux spécialités ajoutées** à celles de la maquette : Fiscalité et Prévoyance.
9. **Table de correspondance** (app/cgp.py, CORRESPONDANCE) : c'est mon choix, à relire
   avec ton expérience de CGP. Par exemple « Retraite » propose experts-comptables,
   médecins, dentistes, pharmacies ; « Chefs d'entreprise » propose aussi les bureaux
   d'ingénierie (clients directs).
10. **Sans spécialité** : notaires et experts-comptables proposés par défaut.

## Étape 7 : écrans branchés

11. **Cabinet supprimé** : toutes ses données sont effacées, mais son SIREN est gardé
    dans une liste d'exclusion pour qu'une nouvelle recherche ne le remette pas dans
    tes prospects (sinon il reviendrait à chaque relance). C'est une donnée d'entreprise,
    pas de personne. Autre option : ne rien garder du tout (il reviendrait).
12. **Estimation de l'écran 1** : c'est le total du registre pour les codes NAF cochés,
    AVANT tri (fermés, associations, refus, et pour les notaires et avocats, toute
    l'activité juridique 69.10). Le chiffre est donc plus haut que le nombre final.
    Autre option : ne pas afficher d'estimation, ou faire la recherche complète.
13. **app/donnees_fictives.py** n'est plus utilisé par l'application. Je ne l'ai pas
    supprimé (consigne). Tu peux décider de le supprimer.
14. **Une seule recherche à la fois** (plus simple et plus poli envers les sites).
15. **Le navigateur de contrôle n'était pas disponible cette nuit** : les écrans sont
    testés automatiquement (réponses, données, JavaScript valide) mais je n'ai pas pu
    les regarder. À vérifier à l'œil demain (voir docs/RAPPORT-NUIT.md).

## Étape 8 : suivi, export, réglages

16. **« Sans suite depuis 6 mois »** : j'ai compris « pas de RDV pris, et ni le suivi ni
    une note n'ont changé depuis 6 mois (ou, jamais suivi, collecté il y a plus de
    6 mois) ». Les « À contacter » jamais touchés sont donc aussi concernés (minimisation
    RGPD). Autre option : seulement « Contacté » et « Pas intéressé ».
17. **Polices et Alpine.js** : copiés depuis ton projet lettre-de-mission-der (mêmes
    fichiers, rien modifié là-bas), car je ne devais rien télécharger cette nuit. Il
    faudra ajouter le texte officiel de la licence OFL 1.1 (docs/licences/OFL.txt) avant
    de distribuer le .exe.
18. **Dossier de données du .exe** : %LOCALAPPDATA%\ProspecteurCharlie par défaut (le
    dossier du programme peut être en lecture seule). Changeable dans Réglages.

## Étape 9 : .exe

19. **Python 3.12 ou 3.13 ?** CLAUDE.md dit 3.12, mais l'environnement du projet (.venv)
    est en 3.13 et tous les tests y passent ; le .exe a été construit et vérifié en 3.13.
    J'ai mis 3.13 dans GitHub Actions pour construire avec la même version que celle
    testée. Autre option : tout passer en 3.12 (recréer .venv) et mettre à jour CLAUDE.md.
20. **Fenêtre noire (console)** : le .exe ouvre une fenêtre qui affiche l'adresse ; la
    fermer arrête l'application. Autre option : sans fenêtre, avec une icône près de
    l'horloge (plus de travail).
21. **Coffre Windows dans le .exe** : la lecture et l'écriture des clés passent les tests
    (coffre simulé), mais je n'ai pas essayé d'écrire dans ton vrai coffre Windows depuis
    le .exe. À essayer demain dans Réglages.
22. **.exe non signé** : Windows (SmartScreen) affichera un avertissement au premier
    lancement. Une signature de code coûte environ 100 à 300 € par an.

## Réponses de Gauthier (9 décembre 2026) — appliquées

1 OK (fixes seulement) · 2 OK, protégés exclus, validation juriste · 3 pas de LinkedIn
automatique (code gardé, désactivé ; bouton « Voir sur LinkedIn » à venir) · 4 OK · 5 OK ·
6 Reoon : nominatives et déduites seulement, plafond réglable (100) · 7 OK · 8 OK ·
9 table gardée, relue plus tard · 10 OK · 11 OK · 12 « environ X cabinets avant tri » ·
13 donnees_fictives.py supprimé · 14 OK · 15 écrans vérifiés · 16 liste affichée avant de
confirmer · 17 licences OFL ajoutées (docs/licences/) · 18 OK · 19 Python 3.13 ·
20 OK · 21 test du coffre par Gauthier · 22 pas de signature.

## Lot B

1. **Faux courtiers (66.19B)** : écartés quand le nom contient bourse, change, or,
   numismatique, monnaie, métaux précieux, devises, lingot ou transfert d'argent. Un vrai
   courtier dont le nom contient un de ces mots serait écarté à tort (rare). Idée pour plus
   tard : vérifier chaque courtier dans le registre ORIAS des intermédiaires (inscription
   IOBSP obligatoire pour un courtier en crédit) ; l'ORIAS n'a pas de fichier ouvert
   téléchargeable, seulement une recherche une par une : à étudier.
2. **Répartition des 150** : l'ordre final reste « distance puis ancienneté » sur
   l'ensemble (les métiers sont mélangés). Autre option : grouper par métier.
3. **Journal technique** : fichier journal.txt dans le dossier de données, jamais effacé
   automatiquement (il grossit lentement). Autre option : le vider au-delà de 1 Mo.
4. **Annuaire Santé : 835 Mo à télécharger** (une fois, puis une mise à jour conseillée
   par mois). Gardé : 116 Mo sur le disque. Autre option : l'« API tabulaire » de
   data.gouv.fr, qui permet d'interroger le fichier commune par commune sans tout
   télécharger (plus léger, mais dépend d'un service en ligne à chaque recherche).
5. **Numéros des annuaires officiels** : fixes seulement, comme pour OpenStreetMap (un
   portable publié dans l'Annuaire Santé est ignoré). Les adresses e-mail des structures
   de l'Annuaire Santé (≈ 24 000 pour les pharmaciens) ne sont PAS reprises pour
   l'instant : à décider.
6. **Notaires et experts-comptables** : aucun annuaire ouvert sur data.gouv.fr
   (vérifié le 9/12/2026). Les annuaires des ordres (notaires.fr, experts-comptables.fr)
   ne sont pas sous licence ouverte : non utilisés.
7. **Avocats (CNB)** : pas de téléphone dans le fichier, mais les avocats de chaque
   structure, leurs spécialités certifiées (5 018 avocats en ont) et leur date de
   serment. Utile aussi pour repérer les « avocats d'affaires » (droit des sociétés,
   fiscal, commercial) : pas encore utilisé pour la sélection.
8. **Rattachement par le nom** : seulement si une seule structure (ou une seule
   personne) correspond dans le même code postal. Des homonymes empêchent le lien
   (on préfère ne rien mettre).
9. **Autres sociétés : la recherche par dirigeant n'a jamais été essayée en vrai** (pas
   de test réel autorisé). Les paramètres (nom_personne, prenoms_personne,
   type_personne, departement) viennent de la documentation de l'API ; si l'API les
   refuse, un message apparaît et la recherche continue. À vérifier au prochain test réel.
10. **Même département obligatoire** pour une autre société : un dirigeant dont la SCI
    est dans un autre département ne la verra pas affichée (prudence contre les
    homonymes). Autre option : accepter tous les départements si le prénom complet
    (tous les prénoms) est identique.
11. **Deux décideurs par cabinet** cherchés au plus (150 cabinets ≈ 300 requêtes, environ
    1 minute au rythme permis).
12. **« Voir sur Doctolib »** ouvre une recherche Google limitée à doctolib.fr (l'adresse
    de recherche de Doctolib change souvent et dépend de la spécialité). Autre option :
    un lien direct vers doctolib.fr/recherche (à vérifier par toi dans ton navigateur).
13. **« Voir sur LinkedIn »** ouvre la recherche LinkedIn : elle ne marche que si tu es
    connecté à LinkedIn dans ton navigateur.
14. **Saisie à la main** : une seule valeur par champ (un téléphone, un e-mail, un site).
    Autre option : pouvoir en ajouter plusieurs.
