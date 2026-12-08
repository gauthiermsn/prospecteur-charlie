# Projet : Prospecteur Charlie (Charlie Club)

## Le but
Application locale pour CGP (conseillers en gestion de patrimoine), distribuée aux membres de Charlie Club. Le CGP choisit des métiers prescripteurs (notaires, experts-comptables, avocats d'affaires, agents immobiliers, courtiers…), une ville et un rayon. L'application trouve les cabinets autour de lui, lit leur site, trouve les décideurs, leurs téléphones et e-mails, résume la situation de chaque cabinet et les classe par priorité selon les spécialités du CGP. Le CGP contacte lui-même et suit chaque cabinet dans un tableau de bord.
L'application n'écrit et n'envoie AUCUN mail, ne passe aucun appel, n'utilise AUCUNE IA.

## Qui je suis
Je débute en code. Explique chaque étape en une ou deux phrases simples, en français. Avant chaque commande, dis ce qu'elle fait. Réponses courtes.

## Règles de travail
- Toujours présenter un plan avant de coder et attendre mon accord. Une étape à la fois, avec un test que je peux faire moi-même.
- Ne jamais supprimer un fichier sans me demander. Ne jamais modifier le dossier sellbird-ref.
- Travailler uniquement dans ce dossier et ne pousser que vers github.com/gauthiermsn/prospecteur-charlie.
- Données fictives uniquement dans le dépôt (tests compris : pages HTML fictives sur des domaines .test ou .example). Aucune clé, aucun mot de passe dans le code ou sur GitHub.
- Après chaque étape réussie : commit avec un message clair en français, puis push.
- Si quelque chose n'est pas clair, me poser la question plutôt que deviner.

## Sellbird : ce qu'on reprend, ce qu'on retire
Sellbird (AGPL-3.0, Python) fait : trouver des entreprises → lire leur site (signaux) → trouver qui décide → trouver et vérifier l'e-mail → écrire et envoyer des mails → gérer les réponses.
On reprend TOUT jusqu'à la vérification des e-mails, avec la même qualité, en étudiant et en adaptant son code :
- sellbird/collectors/discover.py : géocodage et recherche dans un rayon (OpenStreetMap / Overpass), filtrage des annuaires et sites parasites.
- sellbird/collectors/profile.py : lecture du site (accueil, robots.txt, sitemap, pages équipe et recrutement), détection des signaux par règles, gestion des sites protégés.
- sellbird/collectors/people.py : repérage des personnes (cartes nom + titre, phrases « fondée par… », schema.org, exclusion des témoignages et anciens associés, 2 décideurs maximum, noms avec accents). Voir tests/test_people_finder_fr.py.
- sellbird/integrations/email_finder.py : adresses publiées (y compris masquées), déduction du format, vérification (Reoon), statuts vérifié / risqué / deviné / invalide, adresses générales (contact@, accueil@).
- La sécurité réseau de Sellbird (adresses publiques seulement, contrôle des redirections), les délais entre requêtes et le respect de robots.txt.
- La note de pertinence (sellbird/fit.py et la notation de scout.py), MAIS sans IA, par règles.
On RETIRE : écriture et envoi de mails, relances, gestion des réponses, chauffe de boîte mail, LinkedIn, SMS, réseaux sociaux, veille de marque, webhooks, connexion à Claude ou Codex (brain.py, writer, handler, sender, trainer, humanize, offer), et toute dépendance à un abonnement IA.

## Ce qu'on ajoute pour la France et les CGP
- Source principale des cabinets : l'API Recherche d'entreprises de l'État (recherche-entreprises.api.gouv.fr), gratuite et sans clé : recherche par code NAF (69.10Z activités juridiques, 69.20Z activités comptables, 68.31Z agences immobilières, 66.19B intermédiaires en crédit…), autour d'un point GPS dans un rayon (50 km maximum), avec les dirigeants officiels. Respecter ses limites de requêtes.
- Géocodage de la ville : service de l'IGN data.geopf.fr/geocodage (gratuit ; remplace l'ancienne api-adresse.data.gouv.fr).
- Recherche du site web de chaque cabinet (le registre ne le donne pas) : OpenStreetMap d'abord, puis, si le CGP a mis une clé Serper, un moteur de recherche. Mesurer le taux de sites trouvés.
- Lecture du site du CGP lui-même (facultatif) pour repérer ses spécialités par mots-clés : transmission, chefs d'entreprise, retraite, immobilier, professions libérales, expatriés…
- Correspondance spécialités → cibles proposées (ex. transmission → notaires, avocats d'affaires ; chefs d'entreprise → experts-comptables ; immobilier → agents immobiliers, courtiers).
- Signaux CGP sur les sites des cabinets, par mots-clés et règles : transmission, cession, succession, donation, création d'entreprise, patrimoine, recrutement, partenaires cités (et absence de partenaire CGP), taille de l'équipe.
- Résumé « Situation » en quelques phrases, construit SANS IA à partir de phrases types remplies avec ce qui a été trouvé.
- Note de priorité sur 100, expliquée (« pourquoi il est en tête »), selon les spécialités du CGP, la distance, le décideur trouvé et la fiabilité de l'e-mail.
- Tableau de bord : filtres, recherche, suivi manuel (À contacter, Contacté, RDV pris, Pas intéressé), date de RDV, notes, sources cliquables, export Excel.
- Relancer une recherche ajoute seulement les nouveaux cabinets, sans toucher au suivi ni aux notes.

## Les 5 écrans (fidèles à docs/maquette/maquette.pdf)
1. Nouvelle recherche : 1 · Votre cabinet (site facultatif + spécialités), 2 · Vos cibles (proposées, modifiables), 3 · La zone (ville, rayon 10/20/30/50 km, estimation du nombre de cabinets), bouton Chercher.
2. Recherche en cours : barre de progression et 5 étapes (lister, trouver les sites, lire les sites, vérifier les e-mails, classer), bouton « Voir les premiers résultats », bouton Arrêter.
3. Mes prescripteurs : compteurs par statut, filtres, tableau (cabinet + signaux, décideur, téléphone + e-mail avec fiabilité, priorité, suivi), export Excel.
4. Fiche d'un cabinet : situation, raison de la priorité, personnes, sources, suivi, notes, suppression du cabinet.
5. Réglages : clé Reoon (option), clé Serper (option), ville et site du cabinet, dossier de données, sauvegarde, suppression des contacts sans suite depuis 6 mois.
Style Charlie Club : fond #07100c, panneaux #0d1c15, bordures #1f3b2d, texte #eef5f1, secondaire #a9bdb3, accent #3ec088, police Inter, titres en accent Instrument Serif italique. Champs alignés, peu de texte, rien de coupé sur petit écran.

## Choix techniques
- Python 3.12, FastAPI sur localhost, ouvert automatiquement dans le navigateur. Interface HTML/CSS + Alpine.js.
- httpx (asynchrone, avec limites de débit), selectolax ou BeautifulSoup pour lire le HTML, SQLite pour les données (dossier donnees/ ignoré par git), openpyxl pour l'export Excel, keyring pour garder les clés dans le coffre Windows.
- Lecture polie : robots.txt respecté, 1 à 2 secondes entre pages d'un même site, 6 pages maximum par cabinet, identification honnête du programme.
- Vitesse : la recherche tourne en arrière-plan ; les premiers résultats s'affichent avant la fin.
- Livraison finale : .exe (PyInstaller, version dossier) construit par GitHub Actions, téléchargeable sur le site Charlie Club.

## Cadre légal (à respecter dans le produit)
- Prospection B2B uniquement (professionnels, sur leur métier). Jamais de particuliers.
- RGPD : garder la source et la date de chaque information, permettre de supprimer un cabinet, rappeler au CGP d'indiquer d'où vient l'adresse au premier contact.
- Licence : on reprend du code de Sellbird, donc ce dépôt est sous AGPL-3.0 (fichier LICENSE déjà présent), avec un fichier NOTICE qui crédite Sellbird (github.com/ethanplusai/sellbird) et indique ce qui a été modifié. Le produit ne s'appelle jamais « Sellbird ».

## Tests
- tests/ : sites de cabinets fictifs (HTML) avec les bonnes réponses attendues (décideurs, téléphones, e-mails, signaux), plus des réponses fictives de l'API du registre.
- Un script affiche le score (infos justes / total) et le temps par étape.
- Un test réel sur une ville, en lecture seule, uniquement quand je le demande.

## Plan des étapes
1. Squelette : serveur + 5 écrans en HTML/CSS, données fictives en dur, navigation.
2. Registre : géocodage + API Recherche d'entreprises (codes NAF, rayon), stockage SQLite.
3. Recherche des sites web (OpenStreetMap, puis Serper en option) + mesure du taux trouvé.
4. Lecture des sites : personnes, téléphones, e-mails, signaux (adaptés de Sellbird) + banc de tests.
5. Vérification des e-mails (Reoon, option).
6. Spécialités du CGP, cibles proposées, note de priorité, résumé « Situation ».
7. Écrans branchés : recherche en arrière-plan avec progression, tableau de bord, fiche.
8. Suivi, notes, export Excel, réglages.
9. .exe, GitHub Actions, mise en ligne.

## Où on en est
Dépôt créé et cloné (licence AGPL-3.0), maquette dans docs/maquette/maquette.pdf.
Étape 1 (squelette) faite : `python -m app` lance le serveur sur 127.0.0.1:8770 et ouvre le navigateur.
Si 8770 est pris, il essaie 8771 à 8779 et ouvre le navigateur sur le port utilisé ; si tout est pris, message clair en français. (8765 est réservé à l'Agent DER : les deux tournent en même temps.)
- app/main.py : une adresse par écran (/, /recherche-en-cours, /prescripteurs, /cabinet/{id}, /reglages), 404 si cabinet inconnu.
- app/donnees_fictives.py : les 5 cabinets de la maquette (domaines .test), à remplacer par la base SQLite quand les écrans seront branchés (étape 7).
- app/templates/ (Jinja2) + app/static/style.css : les 5 écrans, responsive sous 900 px (menu en haut, colonnes empilées, tableau en cartes).
- Alpine.js : spécialités, cibles, rayon et estimation, filtres et recherche, suivi et compteurs, notes. Tout est en mémoire (perdu au rechargement).
- Boutons pas encore branchés (Lire, Exporter, Arrêter, Sauvegarder, Supprimer…) : petit message « prochaine étape ».
- Polices et Alpine.js chargés par CDN : à copier dans le projet avant la livraison.
- tests/test_ecrans.py : chaque écran répond avec son titre, 404 si cabinet inconnu.
- tests/test_lancement.py : choix du port (premier libre, suivant si pris, aucun libre).

Étape 2 (registre) faite, sans toucher aux écrans :
- app/base.py : SQLite donnees/prospecteur.sqlite. Tables villes (mémoire du géocodage), recherches, cabinets (SIREN), etablissements (SIRET, adresse, GPS, distance), dirigeants (nom, prénoms, qualité seulement ; [PROTÉGÉ] → protege=1), recherche_cabinets. Source et date sur chaque ligne. Relancer n'ajoute que les nouveaux SIREN, sans rien modifier.
- app/registre/client.py : 6 requêtes/s, User-Agent honnête, reprise après 429 (Retry-After, 60 s max, 3 reprises) et après coupure (2 reprises). Adapté de Sellbird (voir NOTICE).
- app/registre/geocodage.py : IGN, type=municipality, coordonnées [longitude, latitude], « Lille (59000) » accepté.
- app/registre/entreprises.py : near_point, un code NAF par requête, per_page=25, pagination ; code refusé (erreur 400) ignoré avec un avertissement ; au-delà de 10 000 résultats, découpage en 7 cercles (3 niveaux au plus), sinon liste signalée incomplète. Établissement actif le plus proche gardé, dans le rayon.
- app/registre/metiers.py : codes NAF actuels et NAF 2025 (69.10Y, 69.20Y, 68.31Y, 66.19H, refusés par l'API au 8/12/2026). Classement des 69.10 : notaire / avocat / autre juridique / inconnu, par est_avocat, nature juridique, IDCC, puis nom, avec la raison. IDCC vérifiés (code.travail.gouv.fr, Légifrance) : 2205 notariat ; 3253, 1850, 1000 avocats ; 3250 commissaires de justice et ventes volontaires, 1921 huissiers, 2785 commissaires-priseurs, 3244 professions réglementées auprès des juridictions (administrateurs et mandataires judiciaires, greffiers des tribunaux de commerce, avocats au Conseil d'État), 2706 → autre juridique.
- Courtiers (66.19B) : tous gardés, « courtier probable » si le nom contient courtage, crédit, prêt ou financement. Plus tard : vérifier avec le registre ORIAS des intermédiaires.
- Refus de prospection (opposition_diffusion_commerciale) gardé et compté, pas filtré : décision à prendre plus tard.
- tests/test_registre.py + tests/donnees_api/ : réponses fictives (SIREN 9000000xx), sans réseau.
- scripts/test_registre_reel.py <ville> <rayon> [--metiers …] [--relancer] : test réel en lecture seule, base temporaire effacée à la fin.
- Limites connues : le registre ne distingue pas les avocats d'affaires (étapes 4 et 6) ; la date exacte du passage de l'API aux codes NAF 2025 est inconnue (les deux sont interrogés).
- Test réel Lille 10 km (8/12/2026) : 3 387 cabinets en 84 s et 278 requêtes. Notaires 84, avocats 923, autre juridique 41, inconnu 527, experts-comptables 518, agents immobiliers 1 013, courtiers 281 (dont 39 probables). Refus de prospection : 17 à 46 % selon le métier. Les codes NAF 2025 sont encore refusés par l'API.
  69.10 : 885 avocats sur 923 repérés par l'annuaire du CNB, 66 notaires sur 84 par l'IDCC 2205. Les « inconnu » sont surtout des entrepreneurs individuels (438 sur 527) sans autre indice. Écartés : unités cessées, ou seuls établissements fermés dans la zone.

Décisions du 8 décembre 2026, après le test réel :
- Volume : avant de chercher les sites, on SÉLECTIONNE. Seulement les métiers cochés ; pas les entrepreneurs individuels (nature 1000) sans salarié (tranche NN, 00 ou absente) ; puis les 150 plus pertinents, score sur 100 expliqué : taille (40), proximité (40), dirigeant nommé (20). Le CGP pourra demander « 150 de plus ».
- Refus de prospection : cachés par défaut (pas sélectionnés), option « afficher quand même » prévue à l'étape 7 ; toujours stockés et comptés. À FAIRE CONFIRMER PAR UN JURISTE.
- 69.10 « inconnu » : pas sélectionnés. Plus tard, montrés seulement si la lecture du site (étape 4) confirme notaire ou avocat.
- Vitesse : 8 cabinets en parallèle, mais toujours 1 à 2 s entre deux pages d'un même site.

Étape 3 (sites web) faite, sans toucher aux écrans :
- app/selection.py : candidats() et selectionner() (lots de 150, rappel = « 150 de plus » ; option afficher_refus). Table selections (rang, score, explication).
- app/sites/osm.py : une requête Overpass par zone (office=* et shop=estate_agent avec website ou contact:website, rayon + 1,5 km), 2 miroirs, reprise après 429/5xx ; rapprochement nom (mots distinctifs, sans formes juridiques ni « & associés ») + distance ≤ 1,5 km.
- app/sites/serper.py : seulement si une clé existe (coffre Windows : service « prospecteur-charlie », nom « serper », ou SERPER_API_KEY) ; « nom + ville » ; recherches comptées par mois (table utilisation_serper).
- app/sites/filtres.py : LA liste des domaines refusés (annuaires, réseaux sociaux, plateformes), en un seul endroit. *.notaires.fr et *.avocat.fr acceptés sauf leurs pages d'annuaire.
- app/sites/reseau.py : adresses publiques seulement, chaque redirection contrôlée (repris de Sellbird).
- app/sites/verification.py : robots.txt respecté, page d'accueil qui répond, nom ou ville du cabinet sur la page (sinon « douteux ») ; 1 à 2 s entre pages d'un même site.
- app/sites/recherche_sites.py : OSM puis Serper, chaque candidat vérifié ; table sites (statut trouvé / douteux / non trouvé, url, source, raison, date). Relancer ne refait pas les cabinets déjà traités.
- tests/test_sites.py, tests/sites_fictifs/, tests/donnees_api/overpass_* et serper_* : sans réseau.
- scripts/test_sites_reel.py <ville> <rayon> [--metiers …] [--max 150] [--details] : test réel, base temporaire effacée à la fin.
- Dépendance ajoutée : keyring.
- Test réel Lille 10 km (8/12/2026), sans Serper : 150 sélectionnés, 10 sites trouvés (7 %), 3 douteux, 137 non trouvés ; notaires 0/26, avocats 0/32, experts-comptables 4/49, agents immobiliers 6/39. Sites en 69 s.
  Cause : OpenStreetMap ne connaît presque pas ces cabinets (558 lieux avec un site dans la zone, dont 5 notaires et 2 avocats). Le rapprochement par nom n'est pas en cause. Serper sera nécessaire pour un vrai taux.
  Overpass : overpass-api.de souvent saturé (502) ; les miroirs kumi.systems et private.coffee renvoient 200 avec une page d'erreur (base absente). Corrigé : page d'erreur = essai suivant, attente doublée à chaque essai (5, 10, 20 s…), 3 tours.
  À revoir : le score de taille fait monter de grosses structures qui ne sont pas des prescripteurs (ex. Crédit Mutuel Caution Habitat, une association nationale d'assistance fiscale).
Prochaine étape : l'étape 4 (lecture des sites).
