# Rapport : tests réels par ville

Données chiffrées et anonymisées seulement (aucun nom de cabinet ni de personne).
Règles en vigueur : celles du 11 décembre 2026 (preuve forte pour les sites, voir CLAUDE.md).

## Toulouse 10 km (base de Gauthier, 2e test du 9/12/2026)

Mesure faite le 11/12/2026 sur une copie de la base, après un nettoyage simulé (appliqué ensuite, voir plus bas)
et un nouveau rattachement à l'Annuaire Santé (61 requêtes).

Nettoyage simulé : 15 sites « trouvés » revérifiés, **12 retirés** (3 renvoyaient vers une page refusée :
site public, région, page de parking ; 4 noms sans mot fort ; 5 sans aucune preuve), 3 gardés (2 par le nom
et le code postal, 1 par le SIREN sur les mentions légales). Retirés avec eux : 8 e-mails, 7 téléphones.

**Appliqué le 11/12/2026** avec l'accord du propriétaire de la base (sauvegarde datée faite avant). Un 1er essai a retiré à tort un 13e site : ses mentions légales donnaient le SIRET puis le SIREN du cabinet côte à côte, et la règle collait les chiffres des deux numéros, donc ne reconnaissait plus le SIREN ; le SIREN de l'agence web (présentée comme « éditeur du site ») passait alors pour celui d'une autre société. Règle corrigée, test fictif ajouté, base remise depuis la sauvegarde et nettoyée à nouveau : 12 retirés, 3 gardés, comme la simulation.

| Métier | Cabinets | Téléphone | E-mail | Site sûr | Décideur | Annuaire officiel |
|---|---:|---:|---:|---:|---:|---:|
| notaire | 17 | 1 (6 %) | 1 (6 %) | 1 (6 %) | 17 (100 %) | - |
| avocat | 21 | 1 (5 %) | 1 (5 %) | 1 (5 %) | 21 (100 %) | 17 (81 %) |
| expert-comptable | 17 | 0 (0 %) | 0 (0 %) | 0 (0 %) | 14 (82 %) | - |
| agent immobilier | 17 | 0 (0 %) | 0 (0 %) | 0 (0 %) | 15 (88 %) | - |
| courtier | 17 | 1 (6 %) | 1 (6 %) | 1 (6 %) | 15 (88 %) | - |
| médecin | 80 | 30 (38 %) | 0 (0 %) | 0 (0 %) | 78 (98 %) | 61 (76 %) |
| dentiste | 16 | 1 (6 %) | 0 (0 %) | 0 (0 %) | 16 (100 %) | 11 (69 %) |
| pharmacie | 16 | 13 (81 %) | 0 (0 %) | 0 (0 %) | 16 (100 %) | 13 (81 %) |
| ingénierie | 16 | 0 (0 %) | 0 (0 %) | 0 (0 %) | 15 (94 %) | - |
| **Total** | 217 | 47 (22 %) | 3 (1 %) | 3 (1 %) | 207 (95 %) | 102 |

Le faux courtier (bourse et change) d'une ancienne sélection est caché (et compté).

**Annuaire Santé (médecins et dentistes)** : 72 rattachés sur 96 (75 %), contre 8 médecins sur 80 avant.
- par le nom dans le même code postal (nom de naissance ou d'usage, premier prénom) : 59 ;
- par le nom et le prénom, seuls dans le département : 10 ;
- par le SIREN ou le SIRET : 3 ;
- pas rattachés : 22 absents du département (plus en activité, ou installés ailleurs), 2 sociétés sans
  SIREN ni nom dans leur code postal.

**Limites** : ce test était sans clé Serper et avec OpenStreetMap surchargé, d'où très peu de sites.
Les téléphones viennent surtout de l'Annuaire Santé (44 cabinets sur 47).

## Partie 6 : tests réels du 11/12/2026 (lecture seule, base temporaire effacée)

Conditions communes : les 9 métiers, 150 cabinets retenus, **sans clé Serper ni Reoon** (aucun crédit
utilisé), OpenStreetMap surchargé pendant tous les tests (aucun site par cette voie). Les sites viennent donc
tous des noms de domaine devinés puis prouvés. Contrôle : 20 cabinets tirés au hasard parmi ceux qui ont un
site, un e-mail, un téléphone ou un décideur lu sur le site ; chaque information relue à sa source (page du
site, ou ligne de l'Annuaire Santé portant ce numéro).

Limites des services respectées : registre 6 requêtes/s (reprise après 429), API tabulaire 8 requêtes/s,
1 à 2 s entre deux pages d'un même site, robots.txt respecté.

### Bordeaux 10 km

11 381 cabinets au registre ; 15,1 min. Requêtes : registre 1 103, API tabulaire 44, Overpass 12,
sites 575 (461 sites essayés). Département 33 : plus de 10 000 médecins, recherche départementale abandonnée.

| Métier | Cabinets | Téléphone | E-mail | Site sûr | Décideur | Annuaire officiel |
|---|---:|---:|---:|---:|---:|---:|
| notaire | 17 | 0 (0 %) | 0 (0 %) | 0 (0 %) | 17 (100 %) | - |
| avocat | 17 | 2 (12 %) | 1 (6 %) | 2 (12 %) | 17 (100 %) | 17 (100 %) |
| expert-comptable | 17 | 2 (12 %) | 1 (6 %) | 2 (12 %) | 17 (100 %) | - |
| agent immobilier | 17 | 1 (6 %) | 1 (6 %) | 1 (6 %) | 16 (94 %) | - |
| courtier | 17 | 0 (0 %) | 0 (0 %) | 0 (0 %) | 13 (76 %) | - |
| médecin | 17 | 8 (47 %) | 0 (0 %) | 0 (0 %) | 14 (82 %) | 11 (65 %) |
| dentiste | 16 | 3 (19 %) | 1 (6 %) | 1 (6 %) | 15 (94 %) | 12 (75 %) |
| pharmacie | 16 | 12 (75 %) | 0 (0 %) | 0 (0 %) | 16 (100 %) | 13 (81 %) |
| ingénierie | 16 | 1 (6 %) | 2 (12 %) | 2 (12 %) | 12 (75 %) | - |
| **Total** | 150 | 29 (19 %) | 6 (4 %) | 8 (5 %) | 137 (91 %) | 53 |

Contrôle : 3 sites (2 prouvés par le nom et le code postal, 1 par le SIREN), leurs téléphones et e-mails :
justes. **Faux trouvés et corrigés** :
- un dentiste relié à sa ligne de salarié d'un centre de santé (le téléphone était celui du centre) →
  plus de lien par le nom avec un professionnel salarié ;
- une élève avocate affichée comme décideur → élèves, étudiants, stagiaires et remplaçants jamais décideurs.
Vérifiés justes : une officine reliée par son numéro FINESS (enseigne différente), une pharmacienne titulaire
d'une officine voisine (lien par le département).

### Lyon 5 km

13 328 cabinets au registre ; 16,7 min. Requêtes : registre 1 329, API tabulaire 59, Overpass 12,
sites 558 (468 sites essayés). Département 69 : plus de 10 000 médecins, recherche départementale abandonnée.

| Métier | Cabinets | Téléphone | E-mail | Site sûr | Décideur | Annuaire officiel |
|---|---:|---:|---:|---:|---:|---:|
| notaire | 17 | 2 (12 %) | 2 (12 %) | 2 (12 %) | 17 (100 %) | - |
| avocat | 17 | 0 (0 %) | 0 (0 %) | 0 (0 %) | 17 (100 %) | 15 (88 %) |
| expert-comptable | 17 | 2 (12 %) | 1 (6 %) | 2 (12 %) | 17 (100 %) | - |
| agent immobilier | 17 | 0 (0 %) | 0 (0 %) | 0 (0 %) | 13 (76 %) | - |
| courtier | 17 | 0 (0 %) | 0 (0 %) | 0 (0 %) | 14 (82 %) | - |
| médecin | 17 | 5 (29 %) | 0 (0 %) | 0 (0 %) | 17 (100 %) | 7 (41 %) |
| dentiste | 16 | 1 (6 %) | 0 (0 %) | 0 (0 %) | 16 (100 %) | 10 (62 %) |
| pharmacie | 16 | 10 (62 %) | 0 (0 %) | 0 (0 %) | 14 (88 %) | 9 (56 %) |
| ingénierie | 16 | 0 (0 %) | 0 (0 %) | 0 (0 %) | 15 (94 %) | - |
| **Total** | 150 | 20 (13 %) | 3 (2 %) | 4 (3 %) | 140 (93 %) | 41 |

Contrôle : 4 sites prouvés (3 par le nom et le code postal, 1 par le SIREN), 15 téléphones de l'Annuaire
Santé retrouvés sur la bonne ligne. **Faux trouvés et corrigés** :
- une étude de notaires avait pour décideur son fondateur installé en 1959 → fondateur cité avec une année
  de plus de 45 ans écarté ;
- une adresse devinée à partir d'un format mal lu (initiale + nom composé) → adresse devinée seulement si
  le format est confirmé par l'adresse d'une personne nommée du site.

### Nantes 10 km

7 195 cabinets au registre ; 17,6 min. Requêtes : registre 819, API tabulaire 65, Overpass 12,
sites 527 (401 sites essayés).

| Métier | Cabinets | Téléphone | E-mail | Site sûr | Décideur | Annuaire officiel |
|---|---:|---:|---:|---:|---:|---:|
| notaire | 17 | 0 (0 %) | 0 (0 %) | 0 (0 %) | 17 (100 %) | - |
| avocat | 17 | 3 (18 %) | 2 (12 %) | 3 (18 %) | 16 (94 %) | 11 (65 %) |
| expert-comptable | 17 | 0 (0 %) | 0 (0 %) | 0 (0 %) | 17 (100 %) | - |
| agent immobilier | 17 | 1 (6 %) | 0 (0 %) | 1 (6 %) | 11 (65 %) | - |
| courtier | 17 | 0 (0 %) | 0 (0 %) | 0 (0 %) | 15 (88 %) | - |
| médecin | 17 | 3 (18 %) | 0 (0 %) | 0 (0 %) | 17 (100 %) | 14 (82 %) |
| dentiste | 16 | 0 (0 %) | 0 (0 %) | 0 (0 %) | 16 (100 %) | 14 (88 %) |
| pharmacie | 16 | 16 (100 %) | 1 (6 %) | 2 (12 %) | 16 (100 %) | 16 (100 %) |
| ingénierie | 16 | 2 (12 %) | 2 (12 %) | 3 (19 %) | 13 (81 %) | - |
| **Total** | 150 | 25 (17 %) | 5 (3 %) | 9 (6 %) | 138 (92 %) | 55 |

Contrôle : 6 sites prouvés, téléphones de l'Annuaire Santé justes (dont un médecin hospitalier dont le
cabinet privé porte, dans l'Annuaire, le standard de l'hôpital : conforme à la source). **Faux trouvés et
corrigés** :
- un fax compté comme téléphone (« Fax » écrit dans le texte du lien) → un numéro présenté une fois comme
  fax est ignoré partout ;
- deux « décideurs » qui n'en étaient pas : une adresse (« 2 Av. du Président… ») et une phrase de service
  (« … réalise des tests angine ») → une adresse ou une phrase n'est jamais un titre ;
- numéros de l'agence web et de l'hébergeur dans les mentions légales (déjà cachés comme « douteux », autre
  région) → ignorés dès la lecture, même s'ils sont de la même région.
Remarque : une agence immobilière à plusieurs agences affiche les numéros de toutes ses agences (publiés sur
son site, pas faux, mais pas tous ceux de l'agence de la zone).

### Angers 10 km

2 752 cabinets au registre ; 12,1 min. Requêtes : registre 436, API tabulaire 33, Overpass 12,
sites 545 (449 sites essayés).

| Métier | Cabinets | Téléphone | E-mail | Site sûr | Décideur | Annuaire officiel |
|---|---:|---:|---:|---:|---:|---:|
| notaire | 17 | 0 (0 %) | 0 (0 %) | 0 (0 %) | 17 (100 %) | - |
| avocat | 17 | 0 (0 %) | 0 (0 %) | 0 (0 %) | 17 (100 %) | 13 (76 %) |
| expert-comptable | 17 | 0 (0 %) | 0 (0 %) | 0 (0 %) | 14 (82 %) | - |
| agent immobilier | 17 | 0 (0 %) | 0 (0 %) | 0 (0 %) | 11 (65 %) | - |
| courtier | 17 | 2 (12 %) | 1 (6 %) | 2 (12 %) | 16 (94 %) | - |
| médecin | 17 | 8 (47 %) | 0 (0 %) | 0 (0 %) | 17 (100 %) | 11 (65 %) |
| dentiste | 16 | 2 (12 %) | 0 (0 %) | 0 (0 %) | 16 (100 %) | 13 (81 %) |
| pharmacie | 16 | 14 (88 %) | 0 (0 %) | 0 (0 %) | 16 (100 %) | 15 (94 %) |
| ingénierie | 16 | 1 (6 %) | 1 (6 %) | 1 (6 %) | 15 (94 %) | - |
| **Total** | 150 | 27 (18 %) | 2 (1 %) | 3 (2 %) | 139 (93 %) | 52 |

Contrôle : 3 sites prouvés (dont 1 par le SIREN), 16 téléphones de l'Annuaire Santé retrouvés sur la bonne
ligne (2 noms très courants revérifiés avec le code postal). **Aucune information fausse.** Corrigé quand
même : un bureau d'études national affichait les numéros de toutes ses agences (jusqu'à La Réunion) sur la
fiche de son agence d'Angers → sur un site à plusieurs agences, seuls les numéros écrits après le code
postal du cabinet sont gardés (vérifié sur la vraie page : 1 numéro gardé, 8 écartés).

### Vannes 20 km

2 002 cabinets au registre ; 28,2 min (OpenStreetMap surchargé : deux essais, puis abandon ; c'est ce qui
allonge le test). Requêtes : registre 353, API tabulaire 35, sites 575 (469 sites essayés).

| Métier | Cabinets | Téléphone | E-mail | Site sûr | Décideur | Annuaire officiel |
|---|---:|---:|---:|---:|---:|---:|
| notaire | 16 | 0 (0 %) | 0 (0 %) | 0 (0 %) | 16 (100 %) | - |
| avocat | 18 | 2 (11 %) | 1 (6 %) | 2 (11 %) | 17 (94 %) | 11 (61 %) |
| expert-comptable | 17 | 0 (0 %) | 0 (0 %) | 0 (0 %) | 14 (82 %) | - |
| agent immobilier | 17 | 1 (6 %) | 1 (6 %) | 1 (6 %) | 11 (65 %) | - |
| courtier | 17 | 0 (0 %) | 0 (0 %) | 0 (0 %) | 16 (94 %) | - |
| médecin | 17 | 10 (59 %) | 0 (0 %) | 0 (0 %) | 16 (94 %) | 10 (59 %) |
| dentiste | 16 | 2 (12 %) | 0 (0 %) | 1 (6 %) | 16 (100 %) | 16 (100 %) |
| pharmacie | 16 | 10 (62 %) | 0 (0 %) | 0 (0 %) | 16 (100 %) | 12 (75 %) |
| ingénierie | 16 | 1 (6 %) | 0 (0 %) | 1 (6 %) | 15 (94 %) | - |
| **Total** | 150 | 26 (17 %) | 2 (1 %) | 5 (3 %) | 137 (91 %) | 49 |

Contrôle : 16 téléphones de l'Annuaire Santé retrouvés sur la bonne ligne ; 4 sites sur 5 justes.
**Faux trouvé et corrigé** : une agence immobilière reliée au site d'une AUTRE société au nom proche (le
mot commun était un nom de commune, et le code postal sur la page était celui de la CCI) → une preuve par
le nom est désormais contre-vérifiée sur les mentions légales : le SIREN ou SIRET d'une autre société y
annule tout (les numéros de l'hébergeur et de l'agence web ne comptent pas). Rejoué sur les 5 vrais sites :
4 gardés, celui-là écarté.

## 2e passage, avec toutes les corrections (11/12/2026)

### Bordeaux 10 km

14,8 min. Nouveau tirage de 20 cabinets (autre graine que le 1er contrôle).

| Métier | Cabinets | Téléphone | E-mail | Site sûr | Décideur | Annuaire officiel |
|---|---:|---:|---:|---:|---:|---:|
| notaire | 17 | 0 (0 %) | 0 (0 %) | 0 (0 %) | 17 (100 %) | - |
| avocat | 17 | 2 (12 %) | 1 (6 %) | 2 (12 %) | 17 (100 %) | 17 (100 %) |
| expert-comptable | 17 | 2 (12 %) | 1 (6 %) | 2 (12 %) | 17 (100 %) | - |
| agent immobilier | 17 | 1 (6 %) | 1 (6 %) | 1 (6 %) | 16 (94 %) | - |
| courtier | 17 | 0 (0 %) | 0 (0 %) | 0 (0 %) | 13 (76 %) | - |
| médecin | 17 | 8 (47 %) | 0 (0 %) | 0 (0 %) | 14 (82 %) | 11 (65 %) |
| dentiste | 16 | 2 (12 %) | 1 (6 %) | 1 (6 %) | 15 (94 %) | 12 (75 %) |
| pharmacie | 16 | 12 (75 %) | 0 (0 %) | 0 (0 %) | 16 (100 %) | 13 (81 %) |
| ingénierie | 16 | 1 (6 %) | 2 (12 %) | 2 (12 %) | 12 (75 %) | - |
| **Total** | 150 | 28 (19 %) | 6 (4 %) | 8 (5 %) | 137 (91 %) | 53 |

Contrôle : 7 sites (3 par le SIREN, 4 par le nom avec le code postal ou la rue ; l'adresse exacte vérifiée
à chaque fois), leurs téléphones et e-mails, 2 décideurs, 13 téléphones de l'Annuaire Santé : **aucune
information fausse.**
Remarque : une pharmacienne entrepreneuse individuelle inscrite au registre à Bordeaux est titulaire d'une
officine dans une autre commune du département ; le téléphone affiché est celui de cette officine (juste
pour la joindre, mais l'adresse du registre n'est plus la bonne).

Lyon, Nantes, Angers et Vannes : 2e passage interrompu (mémoire de l'ordinateur presque pleine), à relancer.


## Sources gratuites : mesure du gain (11/12/2026, lecture seule, base temporaire)

Après : faux OSM et domaine deviné corrigés, devinette élargie (enseigne, nom commercial, sigle,
dirigeants, .com, .notaires.fr, .avocat.fr, DNS d'abord), OpenStreetMap en rectangle avec instances
de secours. Sans Serper ni Reoon, sans l'AFNIC.

| Ville (150 cabinets) | Durée | Sites sûrs avant → après | Téléphones avant → après | E-mails avant → après |
|---|---:|---:|---:|---:|
| Toulouse 10 km | 6,0 min | 1 % → **6 (4 %)** | 22 % → **25 (17 %)** | 1 % → **1 (1 %)** |
| Bordeaux 10 km | 5,9 min | 8 (5 %) → **12 (8 %)** | 28 (19 %) → **32 (21 %)** | 6 (4 %) → **7 (5 %)** |

« Avant » : Toulouse = base du propriétaire après nettoyage (217 cabinets, autre tirage, OSM en panne) ;
Bordeaux = 2e passage du jour. Overpass : overpass-api.de n'a pas répondu, l'instance de secours oui
(une requête par ville). Sites sûrs par source : Toulouse 3 devinés + 3 OSM ; Bordeaux 7 devinés + 5 OSM.
Téléphones OSM : 6 par ville. Les durées baissent (6 min contre 12 à 15) : OSM répond du premier coup.

Contrôle à la source : 18 sites (9 par le SIREN, 5 par le nom + la rue, 3 trouvés par OSM avec le nom +
le code postal ou le métier, adresse vérifiée) et les 12 téléphones OSM (nom, type et adresse du lieu lus
sur openstreetmap.org). **Deux téléphones faux**, corrigés avant le compte rendu :
- une pharmacie avait le numéro du cabinet dentaire voisin qui porte le même nom (celui de la rue) →
  le type du lieu OSM doit correspondre au métier ;
- une officine avait le numéro d'une autre officine dont le nom contient un nom de plus (autre
  pharmacien) → les noms doivent se correspondre dans les deux sens.
Rejouée sur les 12 cas réels, la règle corrigée écarte exactement ces 2 numéros et garde les 10 autres.
Tableau ci-dessus : chiffres après correction (Bordeaux 33 → 32 téléphones ; à Toulouse, la pharmacie
garde son numéro de l'Annuaire Santé).

Limites : notaires, experts-comptables et courtiers restent bas (0 à 12 %) : leurs sites portent rarement
un nom devinable et OSM les connaît peu. Le complément passe par les boutons Google / Google Maps et la
saisie rapide du tableau.
