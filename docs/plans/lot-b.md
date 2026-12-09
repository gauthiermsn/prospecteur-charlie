# Lot B : plus de numéros, « qui est qui », corrections du test de Toulouse

Ordre de travail (un commit + push par partie) : 5, puis 1, 2, 3, 4.

## 5. Corrections du test de Toulouse
- **Sélection équilibrée** (app/selection.py) : 150 places réparties à parts égales entre
  les métiers cochés (ex. 9 métiers → 16 ou 17 chacun) ; un métier qui n'a pas assez de
  cabinets laisse ses places aux autres. Dans chaque métier : tranches de 1 km, puis le plus
  ancien. Le rang final alterne les métiers (tri distance puis ancienneté sur l'ensemble).
- **Messages techniques cachés** : journal (fichier journal.txt dans le dossier de données
  + table journal) ; le CGP ne voit que des phrases utiles (« Carte OpenStreetMap
  indisponible, réessayez plus tard »).
- **Progression** : pendant « Lister », le nombre de cabinets trouvés en direct (rappel de
  progression depuis le registre) et une barre qui avance.
- **Faux courtiers** (66.19B) : écartés par mots du nom (bourse, change, or, numismatique…)
  avec la raison.
- **Réglages** : bouton orange sans texte coupé (retour à la ligne permis).
- **OpenStreetMap surchargé** : nouvel essai après la lecture des sites, avant d'abandonner.

## 1. Sources officielles (données ouvertes, Licence Ouverte 2.0)
Vérifié le 9/12/2026 sur data.gouv.fr :
- Annuaire Santé (RPPS, Agence du numérique en santé), quotidien : fichier
  « ps-libreacces-personne-activite.txt » (≈ 835 Mo, séparateur |) et
  « ps-libreacces-savoirfaire.txt » (≈ 57 Mo).
- FINESS nouvelle génération (« FINESS - Structures », ANS), quotidien + mensuel, JSON
  compressé (≈ 52 Mo). L'ancien fichier CSV est arrêté depuis mai 2026.
- Annuaire des avocats de France (CNB), mensuel, CSV (≈ 9,5 Mo) : nom, prénom, structure,
  SIREN, adresse, 3 spécialités, date de serment. Pas de téléphone.
- Notaires, experts-comptables : aucun annuaire ouvert trouvé sur data.gouv.fr.

Dans l'application (app/officiel/) : téléchargement à la demande (bouton dans Réglages, ou
au premier besoin pendant une recherche qui contient ces métiers), lu en continu sans tout
charger en mémoire, seules les colonnes utiles gardées, dans une base à part
(officiel.sqlite) du dossier de données, avec la date ; mise à jour proposée après un mois.
Rapprochement : SIRET puis SIREN ; sinon nom de la structure + même code postal (lien sûr
seulement, sinon rien). Résultat : téléphone (source « Annuaire Santé » ou « FINESS » +
date), professionnels de la structure (profession, spécialité, rôle), avocats du cabinet
(spécialités, date de serment).

## 2. « Qui est qui »
app/personnes.py : une liste de personnes par cabinet, fusionnée (registre + site +
Annuaire Santé + CNB) par prénom + nom normalisés ; rôle lisible ; source + date de
chaque information ; décideurs d'abord. « Autres sociétés » : API Recherche d'entreprises
par dirigeant (nom + prénoms), correspondance sûre seulement (même nom, même premier
prénom, même département), table autres_societes, limite de débit respectée, pas de date
de naissance.

## 3. Contexte en phrases
app/contexte.py : phrase(s) type construites sans IA à partir de la fiche
(activité, création, effectif, distance, dirigeant et ses autres sociétés, chiffre
d'affaires, spécialités) ; « non publié » si absent.

## 4. Boutons « Voir sur… » et saisie à la main
Liens de recherche Google, LinkedIn, Doctolib (santé) ouverts dans le navigateur du CGP
(l'application ne les lit jamais). Téléphone, e-mail et site modifiables sur la fiche
(source « saisi par vous » + date), jamais écrasés par une relance.
