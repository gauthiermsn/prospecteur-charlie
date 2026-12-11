# Sources gratuites : partie 1 (vérification et mesure), 11 décembre 2026

Consigne : trouver plus de sites, téléphones et e-mails SANS rien payer, légalement, avec zéro
information fausse. Partie 1 = vérifier les pistes et mesurer, sans coder dans l'application.

## Échantillon mesuré

180 cabinets de Toulouse (rayon 10 km) **sans site** dans la base : 30 par métier (notaires,
avocats, experts-comptables, agents immobiliers, courtiers, ingénierie), tirés au hasard parmi
les cabinets éligibles (graine 2026). Lecture seule, sur une copie de la base. Chaque site
« trouvé » a été vérifié par la règle actuelle (preuve forte), puis contrôlé à la main à la source
quand la preuve n'était pas le SIREN.

## Tableau

| Piste | Gratuit ? | Légal ? | Apport mesuré (sur 30 par métier) | Justesse |
|---|---|---|---|---|
| 10. Devinette de domaine actuelle (4 essais) | oui | oui | not. 0, av. 1, EC 0, immo 2, court. 5, ingé. 5 = **13 sites** | **12/13** : 1 faux (voir plus bas) |
| 10. Devinette élargie (enseigne, nom commercial, sigle, dirigeants, tous les modèles en .fr et .com, .notaires.fr, .avocat.fr) | oui | oui | **+6** : avocats +5, courtiers +1 | 6/6 |
| 1. AFNIC open data (.fr) : domaines contenant tous les mots forts du nom | oui, sans compte | Licence Ouverte 1.0 | **+5** : not. +2, av. +1, court. +1, ingé. +1 | 5/5 |
| 8. OpenStreetMap par une instance de secours autorisée, requête en **rectangle** | oui | ODbL (citer OSM) | site +1 (immo) ; téléphones +2 (immo) avec une règle stricte | 3/3 avec la règle stricte |
| 8. Wikidata (SIREN + site officiel) | oui | CC0 | ≈ 0 (13 936 entités ont SIREN + site en France, 19 cabinets d'avocats) | — |
| 9. Moteurs de recherche gratuits sans carte | voir plus bas | selon CGU | non mesuré (clé personnelle nécessaire) | — |
| 2. Notaires (notaires.fr, open data des offices) | — | **non** : CGU interdisent la réutilisation commerciale, robots.txt interdit l'annuaire ; aucun jeu ouvert | 0 | — |
| 3. Experts-comptables (annuaire de l'Ordre) | — | **non** : pas d'open data, robots.txt interdit la recherche | 0 | — |
| 4. Agents immobiliers (cartes pro CCI) | — | aucun jeu ouvert ; page CCI non lisible par robot | 0 | — |
| 5. Courtiers (ORIAS) | — | **non** sans accord écrit (mentions légales) ; service web sur inscription ; pas de site/tél./e-mail | 0 | — |
| 6. Avocats (CNB) | oui | Licence Ouverte 2.0 | rien de plus que le fichier déjà utilisé (ni site, ni tél., ni e-mail) | — |
| 7. INPI / RNE | compte gratuit | licence gratuite | enseigne et nom commercial (déjà dans l'API Recherche d'entreprises) ; ni site, ni tél., ni e-mail | — |
| Ingénierie (OPQIBI, Syntec, CINOV) | — | **non** : usage commercial interdit ou annuaire fermé | 0 | — |

**Total des pistes retenues : 24 sites justes sur 180 (13 %), contre 12 aujourd'hui (7 %).**
Par métier : notaires 2/30, avocats 7/30, experts-comptables 0/30, agents immobiliers 3/30,
courtiers 7/30, ingénierie 5/30. Chaque site trouvé donne en général le téléphone du cabinet
et souvent un e-mail (lus ensuite par l'étape « lire les sites »).

## Informations fausses trouvées pendant la mesure

1. **Téléphones OpenStreetMap (défaut du code actuel)** : le téléphone d'un lieu OSM est enregistré
   dès que les noms se ressemblent un peu et que le lieu est à moins de 1,5 km, même si son site est
   refusé. Sur l'échantillon : 19 lieux rapprochés, environ 13 téléphones faux (un médecin pour une
   SCP d'avocats, une association de danse pour un courtier, un réseau national pour une agence…).
   Invisible jusqu'ici parce qu'Overpass était presque toujours saturé. Règle stricte mesurée :
   tous les mots forts du nom dans le nom OSM ET moins de 300 m → 2 rapprochements, justes tous les deux.
2. **Domaine deviné prouvé par le nom + le code postal seulement** : un domaine au nom d'une ancienne
   société appartient aujourd'hui à son repreneur (autre SIREN, autre rue, même commune). Exiger la
   **rue** (ou le SIREN) pour un domaine deviné écarte ce faux ; les 23 autres sites gardent leur preuve.

## Moteurs de recherche (piste 9)

- Fermés ou payants : Google Custom Search (fermé aux nouveaux clients, arrêt le 1/1/2027), Bing
  (retiré en août 2025), Brave et Mojeek (carte bancaire demandée).
- Gratuits sans carte : Exa (crédit renouvelé chaque mois, ≈ 2 500 recherches), Tavily
  (1 000 crédits/mois, usage interne), Serper (2 500 requêtes une seule fois, puis payant).
  Chaque CGP devrait créer SON compte (clés non partageables). Qualité sur les PME françaises
  non mesurée. Écartés : Marginalia (non commercial), SearXNG public et tout ce qui lit Google
  sans autorisation.

## Coût et poids

- Devinette élargie : 180 cabinets en 93 s (domaines inexistants écartés par le DNS, sans requête web).
- AFNIC : fichier mensuel de 122 Mo (zip), 719 Mo décompressé, 10,4 millions de lignes dont
  4,7 millions de domaines actifs ; pas de titulaire ni de SIREN. Lecture en continu ≈ 1 min ;
  médiane de 16 domaines candidats par cabinet, on n'en vérifie que 5 (les plus courts).
- OSM en rectangle : 62 s pour Toulouse sur ovp.dresel.systems (la requête « autour d'un point »
  dépasse la limite de temps des instances de secours).

## Recommandation et plan court (partie 2, après accord)

1. **D'abord corriger les deux faux** : téléphone OSM seulement avec la règle stricte (ou site prouvé) ;
   domaine deviné prouvé par le SIREN ou le nom + la rue. Tests fictifs.
2. **Devinette élargie** : enseigne, nom commercial, sigle, noms des dirigeants (notaires, avocats,
   experts-comptables), .fr et .com, .notaires.fr, .avocat.fr ; DNS d'abord ; 12 essais au plus.
3. **AFNIC** : téléchargé au premier besoin puis une fois par mois (122 Mo), réduit à une petite
   liste locale de domaines actifs ; 5 domaines vérifiés au plus par cabinet. Source et date notées.
4. **OSM** : requête en rectangle, instances de secours autorisées (ovp.dresel.systems,
   overpass.private.coffee) après overpass-api.de, mention « © les contributeurs d'OpenStreetMap ».
5. Moteur de recherche : option facultative plus tard (Exa avec la clé du CGP), à décider.
6. Relancer Toulouse et une autre ville, mesurer le gain, CLAUDE.md, commit, push.

Limite : les experts-comptables restent à 0 (aucune source gratuite et légale trouvée).
