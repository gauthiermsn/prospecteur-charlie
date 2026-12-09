# Plan : corrections après le 2e test de Toulouse (9 décembre 2026)

Diagnostic fait en lecture seule sur donnees/prospecteur.sqlite (recherches 1 à 3, Toulouse 10 km).

## Diagnostic

- **Sites** : 15 « trouvés », tous par le domaine deviné (OpenStreetMap était surchargé :
  0 site par lui). Environ 10 sur 15 sont faux. Exemples : metropole.toulouse.fr,
  vosdomaines.com/estrade.fr, immeuble.fr, occitanie.fr, privee.com, index.fr, nguyen.fr,
  lafayette.fr, arcole.com, torrens.com. Probablement justes : espagno-notaires.fr,
  occitanieavocats.fr (gilles.sorel@…), agro-process.fr, andrau.com, horizon-invest.com.
  - Cause 1 : un seul mot « distinctif » suffit, et ce mot peut être une ville, une région
    ou un mot courant.
  - Cause 2 : une **redirection vers un autre domaine** est acceptée (estrade.fr →
    vosdomaines.com).
  - Cause 3 : rien ne prouve que la page parle du MÊME cabinet (ni SIREN, ni adresse, ni métier).
  - Conséquences : 12 e-mails et 15 téléphones venus de ces sites, dont
    direction.education@mairie-toulouse.fr, contact@vosdomaines.com, support@ovh.com,
    contact@yoursite.com, et un numéro parisien en 01.
- **Décideurs** : le registre donne « Commissaire aux comptes titulaire » (501),
  « suppléant » (159), « Contrôleur des comptes » (11), « Liquidateur » (8), « Membre du
  conseil de surveillance » (64). Ce sont des rôles de contrôle, pas des dirigeants.
- **Ancienneté** : « 72 ans » se lit comme l'âge d'une personne.
- **Faux courtier** : COMPTOIR REGIONAL DE BOURSE ET DE CHANGE est encore dans la
  sélection de la recherche 1 (faite avant la correction).
- **Mesure actuelle** (tous cabinets sélectionnés) : téléphone 23 sur 218, e-mail 8, site 15
  (dont la plupart faux). Médecins : 8 rattachés sur 80. Les 72 autres :
  - 46 entrepreneurs individuels dont le nom est bien dans le code postal, mais
    l'écriture diffère. Le registre écrit « ELISABETH DUMAS (FONTAN) » (nom de naissance et
    nom d'usage) ou plusieurs prénoms ; l'Annuaire Santé donne le nom d'exercice et un
    seul prénom.
  - 21 personnes absentes du code postal (exercent ailleurs, ou plus en activité).
  - 5 sociétés : nom de structure différent, ou SIREN présent mais ailleurs.

## Plan

1. **Domaine deviné : preuve forte, sinon rien**
   - Mots distinctifs : retirer villes (commune du cabinet + liste des grandes villes),
     départements, régions, mots courants (immobilier, immeuble, index, privé, horizon,
     invest, finance, conseil, gestion…) et noms de famille très courants (liste courte,
     ex. Martin, Nguyen, Bernard). Si aucun mot ne reste : pas de domaine deviné.
   - Redirection vers un autre domaine : refusée (sauf www. et http → https).
   - Preuve exigée sur les pages lues (accueil, puis mentions légales et contact) :
     - le SIREN ou le SIRET du cabinet ;
     - OU le nom complet + le code postal ou la rue du cabinet ;
     - OU le nom complet + le métier.
   - Refusés : parkings et revendeurs de domaines (vosdomaines, sedo, godaddy, ovh,
     dan.com…), sites publics (*.gouv.fr, mairie-*, *metropole*, région, département :
     liste dans filtres.py).
   - Même preuve exigée pour les sites venus d'OpenStreetMap ou de Serper. Aujourd'hui,
     « la ville sur la page » suffit : je retire cette règle (prudent).
2. **E-mails et téléphones des sites**
   - E-mail gardé seulement s'il est sur le domaine du site, ou sur une messagerie pro
     connue (notaires.fr, avocat.fr…) ou grand public déjà acceptée.
   - Adresses d'exemple refusées (yoursite.com, example, votre-domaine…).
   - Téléphone d'une autre région que le cabinet (indicatif 01 à 05 différent) :
     « douteux », non affiché par défaut et visible sur la fiche avec cette mention. Les
     09 et les portables publiés restent.
3. **Nettoyage de ta base** : script `scripts/reverifier_sites.py`, avec `--simulation`
   par défaut (montre seulement) et `--appliquer`.
   - Il relit les sites acceptés avec les nouvelles règles. Ceux qui échouent passent en
     « douteux », et leurs e-mails, téléphones, personnes et signaux venus du site sont retirés.
   - Une sauvegarde datée de la base est faite avant. Rien n'est supprimé d'autre
     (suivi et notes intacts).
4. **Décideurs** : rôles de contrôle exclus (commissaire aux comptes, contrôleur des
   comptes, liquidateur, membre du conseil de surveillance), à l'affichage et dans la
   recherche des autres sociétés.
5. **Ancienneté** : « créé en 1954 » dans le tableau, la phrase de contexte et l'export.
6. **Anciennes sélections** : les exclusions (faux courtiers, etc.) s'appliquent aussi à
   l'affichage. Le cabinet est caché et compté, pas supprimé.
7. **Rattachement des médecins (lien toujours sûr)** :
   - Pour un entrepreneur individuel, comparer le nom d'exercice de l'Annuaire Santé au
     nom de naissance OU au nom d'usage du registre, et le prénom au premier prénom.
     Toujours une seule correspondance exigée.
   - Si personne dans le code postal : même recherche dans la commune, puis le
     département, seulement si une seule personne correspond (même nom + même prénom +
     même profession).
8. **Mesure** sur ta base après corrections : téléphone, e-mail et site sûr par métier et
   par source ; médecins rattachés et causes des échecs. Résultats dans
   docs/RAPPORT-VILLES.md (section Toulouse).
9. **Tests fictifs** pour chaque cas réel (.test / .example) : ville seule, région, mot
   courant, parking, redirection, site public, e-mail d'un autre domaine, numéro parisien,
   commissaire aux comptes, « créé en », ancienne sélection, médecin avec nom d'usage.
   Puis CLAUDE.md, commit et push.
10. **Partie 6 : tests réels dans 5 villes**, après les points 1 à 9, en lecture seule et
    sur une base temporaire. Bordeaux 10 km, Lyon 5 km, Nantes 10 km, Angers 10 km,
    Vannes 20 km, tous les métiers.
    - Pour chaque ville : taux par métier (téléphone, e-mail, site sûr, décideur,
      rattachement), temps, requêtes par service (limites respectées).
    - Contrôle des faux : 20 cabinets au hasard avec site, e-mail ou téléphone. Je relis
      moi-même la page source de chaque information. Toute fausse donnée = règle corrigée,
      test fictif ajouté, ville relancée.
    - Aucune donnée réelle dans le dépôt : bilan chiffré et anonymisé dans
      docs/RAPPORT-VILLES.md. Commit et push après chaque ville.
    - Durée estimée : 15 à 30 min par ville (lecture polie des sites).

## Points à valider

- a. Sites venus d'OpenStreetMap ou de Serper : même preuve forte (prudent, moins de sites).
- b. Téléphone d'une autre région : caché par défaut, visible sur la fiche avec la mention
  « douteux ».
- c. Nettoyage de ta base : je lance d'abord la simulation, je te montre la liste, puis
  j'applique après ton accord.
