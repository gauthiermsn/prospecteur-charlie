# Projet : Prospecteur Charlie (Charlie Club)

## Le but
Application locale pour CGP (conseillers en gestion de patrimoine), distribuée aux membres de Charlie Club. Le CGP choisit des métiers prescripteurs (notaires, experts-comptables, avocats d'affaires, agents immobiliers, courtiers…) et/ou des clients directs (professions libérales : médecins, dentistes, pharmacies, ingénierie), une ville et un rayon. L'application trouve les cabinets autour de lui, lit leur site, trouve les décideurs, leurs téléphones et e-mails, et prépare une FICHE DE CONTEXTE par cabinet (ce qu'il fait, où, depuis quand, combien ils sont, chiffre d'affaires si publié). Pas de note de priorité. Le CGP contacte lui-même et suit chaque cabinet dans un tableau de bord.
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
- (Abandonné le 8/12/2026 : la note de pertinence de sellbird/fit.py et scout.py n'est plus reprise, remplacée par la fiche de contexte.)
On RETIRE : écriture et envoi de mails, relances, gestion des réponses, chauffe de boîte mail, automatisation LinkedIn (LinkedIn : lien vers le profil autorisé ; lecture des profils et messages interdits), SMS, réseaux sociaux, veille de marque, webhooks, connexion à Claude ou Codex (brain.py, writer, handler, sender, trainer, humanize, offer), et toute dépendance à un abonnement IA.

## Ce qu'on ajoute pour la France et les CGP
- Source principale des cabinets : l'API Recherche d'entreprises de l'État (recherche-entreprises.api.gouv.fr), gratuite et sans clé : recherche par code NAF (69.10Z activités juridiques, 69.20Z activités comptables, 68.31Z agences immobilières, 66.19B intermédiaires en crédit…), autour d'un point GPS dans un rayon (50 km maximum), avec les dirigeants officiels. Respecter ses limites de requêtes.
- Géocodage de la ville : service de l'IGN data.geopf.fr/geocodage (gratuit ; remplace l'ancienne api-adresse.data.gouv.fr).
- Recherche du site web de chaque cabinet (le registre ne le donne pas) : OpenStreetMap d'abord, puis, si le CGP a mis une clé Serper, un moteur de recherche. Mesurer le taux de sites trouvés.
- Lecture du site du CGP lui-même (facultatif) pour repérer ses spécialités par mots-clés : transmission, chefs d'entreprise, retraite, immobilier, professions libérales, expatriés…
- Correspondance spécialités → cibles proposées (ex. transmission → notaires, avocats d'affaires ; chefs d'entreprise → experts-comptables ; immobilier → agents immobiliers, courtiers).
- Signaux CGP sur les sites des cabinets, par mots-clés et règles : transmission, cession, succession, donation, création d'entreprise, patrimoine, recrutement, partenaires cités (et absence de partenaire CGP), taille de l'équipe.
- Fiche de contexte par cabinet, construite SANS IA avec ce qui est publié : activité, lieu et distance, ancienneté, effectif (et son année), établissements, chiffre d'affaires et résultat (dernière année publiée) ; puis, à l'étape 4, la présentation, les spécialités et la taille de l'équipe lues sur le site. Une information absente s'affiche « non publiée » : ne jamais inventer.
- Pas de note de priorité visible : la liste est triée par distance (tranches de 1 km), puis le plus ancien d'abord.
- Tableau de bord : filtres, recherche, suivi manuel (À contacter, Contacté, RDV pris, Pas intéressé), date de RDV, notes, sources cliquables, export Excel.
- Relancer une recherche ajoute seulement les nouveaux cabinets, sans toucher au suivi ni aux notes.

## Les 5 écrans (fidèles à docs/maquette/maquette.pdf)
1. Nouvelle recherche : 1 · Votre cabinet (site facultatif + spécialités), 2 · Vos cibles (proposées, modifiables ; deux groupes : Prescripteurs et Clients directs), 3 · La zone (ville, rayon 10/20/30/50 km, estimation du nombre de cabinets), bouton Chercher.
2. Recherche en cours : barre de progression et 5 étapes (lister, trouver les sites, lire les sites, vérifier les e-mails, préparer les fiches), bouton « Voir les premiers résultats », bouton Arrêter.
3. Mes prospects (adresse /prospects) : compteurs par statut, filtres (métier, Prescripteurs / Clients directs, e-mail vérifié), tableau (cabinet + type + signaux, décideur, téléphone + e-mail avec fiabilité, contexte court : ancienneté · effectif, suivi), export Excel. Trié par distance puis ancienneté.
4. Fiche d'un cabinet : fiche de contexte (« non publiée » si absent), ce que dit son site, personnes, sources, suivi, notes, suppression du cabinet. Plus de priorité ni de « pourquoi il est en tête ».
Ces écrans 1 à 4 s'écartent de la maquette sur ces points (décision du 8 décembre 2026).
5. Réglages : clé Reoon (option), clé Serper (option), ville et site du cabinet, dossier de données, sauvegarde, suppression des contacts sans suite depuis 6 mois.
Style Charlie Club : fond #07100c, panneaux #0d1c15, bordures #1f3b2d, texte #eef5f1, secondaire #a9bdb3, accent #3ec088, police Inter, titres en accent Instrument Serif italique. Champs alignés, peu de texte, rien de coupé sur petit écran.

## Choix techniques
- Python 3.13, FastAPI sur localhost, ouvert automatiquement dans le navigateur. Interface HTML/CSS + Alpine.js.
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
6. Spécialités du CGP, cibles proposées (prescripteurs et clients directs), fiche de contexte complète (registre + site). Pas de note de priorité.
7. Écrans branchés : recherche en arrière-plan avec progression, tableau de bord, fiche.
8. Suivi, notes, export Excel, réglages.
9. .exe, GitHub Actions, mise en ligne.

## Où on en est
Dépôt créé et cloné (licence AGPL-3.0), maquette dans docs/maquette/maquette.pdf.
Étape 1 (squelette) faite : `python -m app` lance le serveur sur 127.0.0.1:8770 et ouvre le navigateur.
Si 8770 est pris, il essaie 8771 à 8779 et ouvre le navigateur sur le port utilisé ; si tout est pris, message clair en français. (8765 est réservé à l'Agent DER : les deux tournent en même temps.)
- app/main.py : une adresse par écran (/, /recherche-en-cours, /prescripteurs, /cabinet/{id}, /reglages), 404 si cabinet inconnu.
- app/donnees_fictives.py : les 5 cabinets de la maquette (supprimé le 9/12/2026, remplacé par la base SQLite à l'étape 7).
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
- Volume : avant de chercher les sites, on SÉLECTIONNE. Seulement les métiers cochés ; pas les entrepreneurs individuels (nature 1000) sans salarié (tranche NN, 00 ou absente) ; puis les 150 plus pertinents, score sur 100 expliqué : taille (40), proximité (40), dirigeant nommé (20) — score REMPLACÉ le même jour par le tri distance puis ancienneté (voir plus bas). Le CGP pourra demander « 150 de plus ».
- Refus de prospection : cachés par défaut (pas sélectionnés), option « afficher quand même » prévue à l'étape 7 ; toujours stockés et comptés. À FAIRE CONFIRMER PAR UN JURISTE.
- 69.10 « inconnu » : pas sélectionnés. Plus tard, montrés seulement si la lecture du site (étape 4) confirme notaire ou avocat.
- Vitesse : 8 cabinets en parallèle, mais toujours 1 à 2 s entre deux pages d'un même site.

Étape 3 (sites web) faite, sans toucher aux écrans :
- app/selection.py : candidats() et selectionner() (lots de 150, rappel = « 150 de plus » ; option afficher_refus). Table selections (rang, raison).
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
  Le score de taille faisait monter de grosses structures qui ne sont pas des prescripteurs (Crédit Mutuel Caution Habitat, une association nationale d'assistance fiscale) : réglé par le changement de cap (associations et GE écartés, plus de score).

Décisions du 8 décembre 2026 (changement de cap produit) :
- Plus de note de priorité visible. Une FICHE DE CONTEXTE par cabinet : ce qu'il fait, où, depuis combien de temps, combien ils sont, chiffre d'affaires si publié. Sélection des 150 par filtres + distance : tranches de 1 km, puis le plus ancien d'abord. Aucun score affiché ni stocké.
- Nouvelles cibles « clients directs » (professions libérales), à côté des prescripteurs : médecins (86.21Z, 86.22A/B/C), dentistes (86.23Z), pharmacies (47.73Z), ingénierie (71.12B). Codes vérifiés auprès de l'API le 8/12/2026 ; équivalents NAF 2025 lus dans l'API : 86.21Y, 86.22Y, 86.23Y, 47.73Y, 71.12Y (encore refusés ; 71.12Y regroupera aussi les géomètres). Pour ces métiers, les entrepreneurs individuels sans salarié sont GARDÉS. Toujours des professionnels, jamais de particuliers.
- Stockés en plus (source et date) : date de création, nombre d'établissements (tous et ouverts), tranche d'effectif + son année, catégorie d'entreprise + son année, finances publiées (table finances : CA et résultat net par année ; l'API n'en donne qu'une année, et pas toujours).
- Écartés avant sélection, toujours stockés et comptés avec la raison : associations et fondations (nature 9xxx), grandes entreprises (GE), entrepreneurs individuels sans salarié (prescripteurs seulement), refus de prospection, 69.10 « inconnu ».
- Mois et année de naissance des dirigeants : NE PAS stocker pour l'instant (donnée personnelle, en attente d'avis juridique). Un test vérifie qu'ils n'arrivent jamais dans la base.
- Ne jamais inventer : une information absente s'affiche « non publiée ». La date 1900-01-01 de l'INSEE (date inconnue) compte comme non publiée.
- L'écran 3 s'appelle « Mes prospects ».

Changement de cap fait :
- app/registre/metiers.py : familles médecins, dentaire, pharmacie, ingénierie ; type_cible() (prescripteur / client direct) ; libellés NAF ; libellés exacts des tranches d'effectif.
- app/base.py : colonnes annee_categorie_entreprise, nombre_etablissements, nombre_etablissements_ouverts ; table finances ; selections sans score (rang + raison, ex. « 1,2 km · créé en 1998 »).
- app/selection.py : trier() renvoie les choix ET les écartés comptés par raison ; candidats(), selectionner() (lots de 150).
- app/contexte.py : fiche(connexion, siren) → lignes Activité, Où, Depuis, Effectif, Établissements, Chiffre d'affaires, Résultat net ; « non publiée » si absent.
- Écrans (encore fictifs) : menu et titre « Mes prospects », /prospects, filtre Prescripteurs / Clients directs, colonne Contexte, fiche de contexte sur l'écran 4, cibles en deux groupes sur l'écran 1, un 6e cabinet fictif client direct (dentiste).
- tests/test_selection.py, tests/test_contexte.py, tests/donnees_api/sante_86.21Z.json ; tests du registre et des écrans mis à jour.

Décisions de l'étape 4 (8 décembre 2026) :
- E-mails devinés : SEULEMENT si le site montre déjà le format (ex. c.dupont@ publié → h.martin@ « deviné (même format) »). Sinon rien de deviné, l'adresse générale suffit. Jamais sur une messagerie grand public (gmail, orange…).
- Portables (06, 07) : gardés seulement s'ils sont publiés sur le site du cabinet, avec l'étiquette « mobile ». Fax ignorés.
- Présentation : extrait recopié de 300 caractères au plus, avec l'adresse de la page.
- Signaux clients directs : installation récente (site, ou registre si créé il y a 3 ans au plus), recherche d'associé ou de successeur, cession de patientèle/clientèle, départ en retraite, création de SEL/SCM/SELARL, recrutement.
- Annuaires de santé refusés (Doctolib, Ameli, sante.fr, ordres des médecins, dentistes et pharmaciens, Maiia, Keldoc…) et d'ingénierie (Syntec, Cinov), dans app/sites/filtres.py.
- Minimisation (RGPD) : des personnes du site, on ne garde que les décideurs (2 au plus) et leurs adresses ; les adresses générales et les téléphones du cabinet sont gardés. Pas les salariés.
- Sites protégés contre les robots : notés « site protégé », jamais contournés.

Étape 4 (lecture des sites) faite, sans toucher aux écrans :
- app/lecture/texte.py : texte visible, lignes, phrases, retrait des témoignages et des scripts, pages anti-robots.
- app/lecture/personnes.py : noms français (Me, Dr, NOMS EN MAJUSCULES), titres et rang (titulaire/gérant/président 100, associé 95, praticien 80, directeur 40, collaborateur/adjoint/clerc 10, honoraire/ancien écarté), cartes, schema.org, phrases (« fondé par », « Me X, notaire associé »), personnes parties ou décédées retirées, 2 décideurs, confirmation par le registre ; liens du menu (équipe ×2, mentions légales, contact, recrutement/compétences).
- app/lecture/coordonnees.py : e-mails publiés (y compris masqués), adresses générales, format déduit, téléphones français.
- app/lecture/analyse.py : signaux (prescripteurs : transmission, cession, succession, donation, création d'entreprise, patrimoine, recrutement, partenaires, CGP cité ou non), spécialités par métier, taille de l'équipe, présentation, SIREN sur le site, notaire/avocat lu sur le site pour les 69.10 « inconnu » (reclassés).
- app/lecture/lecture_sites.py : robots.txt, 6 pages au plus, 1 à 2 s entre pages d'un site, 8 cabinets en parallèle ; tables lectures, pages_lues, personnes, telephones, emails, signaux, specialites (source et date partout). Relancer ne relit rien.
- app/contexte.py : la fiche ajoute Présentation (site), Spécialités (site), Équipe (site), « non publiée » sinon, avec la page source.
- Banc : tests/sites_fictifs/banc/ (8 sites : notaire, avocat, expert-comptable, dentiste, pharmacie, ingénierie, site protégé, médecin) + tests/banc_lecture.py (bonnes réponses). scripts/banc_lecture.py affiche le score et le temps : 111/111 au 8/12/2026.
- tests/test_lecture.py (banc, politesse, relance, minimisation, cas unitaires) ; annuaires de santé ajoutés à tests/test_sites.py.
- scripts/test_lecture_reel.py <ville> <rayon> [--metiers …] [--max 150] [--details] : test réel, base temporaire, à lancer seulement sur demande.
- Limites connues : les 69.10 « inconnu » ne sont pas sélectionnés, donc pas encore lus (la reclassification est prête, il faudra décider quand les lire) ; les signaux et spécialités sont des mots-clés (un mot présent dans un menu ou une phrase générale compte) ; la taille d'équipe n'est trouvée que si le site la dit en chiffres ou nomme au moins 3 personnes.

Nuit du 8 au 9 décembre 2026 : consigne de nuit (toutes les étapes enchaînées sans validation, exception d'une nuit). Plans dans docs/plans/, choix prudents à valider dans docs/QUESTIONS-DEMAIN.md, bilan dans docs/RAPPORT-NUIT.md.

Lot A (OpenStreetMap pour tous les métiers, LinkedIn, domaine deviné) fait :
- LinkedIn : lien vers le profil autorisé ; lecture des profils et messages interdits. On ne stocke que l'URL (table liens_linkedin, source Serper, date) ; la page n'est jamais ouverte.
- app/sites/osm.py : bureaux (office=*, dont engineer), agences immobilières, pharmacies, médecins, dentistes, healthcare=* ; lieux sans site gardés s'ils ont un téléphone. Téléphone fixe d'OSM enregistré (source « OpenStreetMap », lien vers l'objet OSM, date) ; portables OSM ignorés. Un numéro aussi publié sur le site prend la source « site ».
- app/sites/domaines.py : 4 domaines devinés au plus (etude-dupont.fr…), après OSM et Serper ; gardé seulement si TOUS les mots distinctifs du nom sont sur la page (verifier(exigeant=True)). Source « nom de domaine deviné puis vérifié ».
- app/sites/linkedin.py : chercher_linkedin() avec clé Serper seulement ; décideurs du site, sinon dirigeants du registre non protégés ; 2 par cabinet ; lien gardé si linkedin.com/in/ et prénom + nom dans le titre ; compté dans utilisation_serper ; relance sans nouvelle recherche. Sera appelé par la recherche en arrière-plan (étape 7).
- app/base.py : colonne telephones.source (mise à niveau automatique des bases existantes : COLONNES_AJOUTEES), table liens_linkedin.
- tests/test_lot_a.py, tests/donnees_api/overpass_sante.json et serper_linkedin.json.

Étape 5 (vérification des e-mails, Reoon en option) faite :
- app/cles.py : lire / enregistrer / effacer une clé (coffre Windows, service « prospecteur-charlie », noms « serper » et « reoon » ; ou SERPER_API_KEY / REOON_API_KEY) ; masquer() pour l'affichage. Serper l'utilise aussi.
- app/emails/reoon.py : adapté de verify_reoon de Sellbird (mode power) ; verdicts vérifiée / risquée (accepte tout) / invalide / non concluante ; clé refusée (401/403) ou crédits épuisés (402 ou message) → arrêt propre ; httpx tenu à WARNING (la clé passe dans l'adresse de la requête).
- app/emails/verification.py : verifier_emails() pour les cabinets sélectionnés ; déduites d'abord, puis publiées, puis générales ; 4 en parallèle, 2/s ; résultat + détail + service + date sur la ligne (colonnes emails.verification, verification_detail, verifie_par, verifie_le) ; utilisation_reoon par mois ; relance sans revérifier. Sans clé : rien n'est envoyé. fiabilite() = libellé affiché (vérifiée, risquée, invalide, sinon publiée / générale / déduite).
- tests/test_verification_emails.py (réponses Reoon fictives).

Étape 6 (spécialités du CGP, cibles proposées, fiche complète) faite :
- app/cgp.py : lire_site_cgp(url) (facultatif, mêmes règles de politesse, témoignages ignorés) → spécialités (Transmission, Chefs d'entreprise, Retraite, Immobilier, Professions libérales, Expatriés, Fiscalité, Prévoyance) avec extrait et page ; cibles_proposees(spécialités) → les 9 cibles en deux groupes, proposées cochées avec leurs raisons (CORRESPONDANCE) ; sans spécialité : notaires + experts-comptables.
- app/contexte.py : Fiche avec infos (Info : libellé, valeur, source, date, page), site, decideurs, dirigeants (registre, protégés exclus), telephones (site puis OSM), emails (fiabilité Reoon ou origine), linkedin, signaux (Element). Une info « non publiée » n'a ni source ni date. resume_court() pour le tableau.
- tests/test_cgp_et_fiche.py + tests/sites_fictifs/cgp/.

Étape 7 (écrans branchés) faite :
- app/moteur.py : Moteur.lancer() → Travail dans un fil à part (sa propre boucle asyncio et sa connexion) : lister + sélectionner, sites, lecture, vérification (si clé Reoon), fiches (+ LinkedIn si clé Serper). avancement() lit les vrais comptes en base. Arrêter = annulation propre. Une recherche à la fois. Dependances remplaçables (transports, politesse, rythme, clés).
- app/main.py : écrans sur la base + adresses /api (recherches, arrêt, « 150 de plus », estimation, site du CGP, spécialités, suivi, notes, suppression, réglages, export). Middleware : Host local seulement, Origin local, JSON obligatoire pour modifier. app.state.chemin_base / dependances / moteur remplaçables (tests).
- app/prospects.py : liste() (tous les cabinets sélectionnés, tri distance puis ancienneté, décideur du site sinon du registre, meilleur e-mail non invalide), suivi, notes, supprimer_cabinet() (toutes les données effacées, SIREN gardé dans exclusions pour qu'une relance ne le remette pas), sans_suite().
- app/registre/recherche.py : estimer() (une requête par code, per_page=1, total_results) pour l'écran 1.
- Tables suivi, notes, exclusions, reglages ; selection ignore les exclusions.
- Écrans : 1 (site du CGP, spécialités → cibles, estimation, option refus, Chercher), 2 (5 étapes en direct, premiers résultats, Arrêter), 3 (vraies données, suivi enregistré, « 150 de plus »), 4 (fiche complète, sources et dates, rappel RGPD, notes, suppression).
- tests/test_ecrans.py (écrans, suivi, suppression, sécurité, recherche complète en arrière-plan, arrêt, « 150 de plus »), tests/conftest.py (coffre et configuration isolés dans chaque test).

Étape 8 (suivi, notes, export, réglages) faite :
- Suivi et notes en base (tables suivi, notes), jamais touchés par une relance ; RDV avec date et heure.
- app/export.py : /export.xlsx, onglets Prospects, Contacts (source, page et date de chaque information), Lisez-moi ; formules neutralisées.
- app/reglages.py : clés dans le coffre Windows (jamais réaffichées), ville et site du cabinet, dossier de données (config dans %APPDATA%\ProspecteurCharlie\config.json ; PROSPECTEUR_CONFIG pour les tests ; .exe : %LOCALAPPDATA%\ProspecteurCharlie par défaut), sauvegarde datée, contacts sans suite depuis 6 mois (pas de RDV, rien de changé ni de note depuis 6 mois) supprimés avec confirmation.
- Alpine.js 3.14.9 et polices copiés dans app/static (plus de CDN) ; licences dans NOTICE. Dépendance ajoutée : openpyxl.
- tests/test_suivi_export_reglages.py.

Étape 9 (partielle) : construction du .exe faite, PAS de mise en ligne :
- lancer.py + `--auto-test` (app/__main__.py : base temporaire, 5 adresses vérifiées, arrêt).
- outils/construire_exe.py (PyInstaller 6.16.0, --onedir, console) et requirements-construction.txt. Résultat : dist/Prospecteur Charlie/Prospecteur Charlie.exe (ignoré par git). Construit et auto-testé ici le 9/12/2026.
- .github/workflows/construire.yml : tests, construction, auto-test, artifact « Prospecteur-Charlie-windows » (30 jours) dans l'onglet Actions. Python 3.13.
Reste pour l'étape 9 : page de téléchargement Charlie Club (rien n'est publié sans accord). Pas de signature du .exe pour l'instant.
Réponses de Gauthier aux questions de la nuit (9 décembre 2026), appliquées :
- OpenStreetMap : seulement les fixes. LinkedIn : protégés exclus (à valider par un juriste). PAS de recherche LinkedIn automatique : Dependances.linkedin_auto = False (code Serper LinkedIn gardé) ; un bouton « Voir sur LinkedIn » sur la fiche viendra dans une prochaine consigne. Domaine deviné activé par défaut.
- Reoon : seulement les adresses nominatives et déduites (jamais les générales), plafond par recherche réglable dans Réglages (100 par défaut, reglage « plafond_reoon »). Adresse invalide gardée, marquée invalide, affichée en dernier.
- Table spécialités → cibles gardée (Gauthier la relira). Liste d'exclusion OK. Estimation affichée « environ X cabinets avant tri ».
- app/donnees_fictives.py supprimé. Une recherche à la fois. Écrans vérifiés à l'œil le 9/12 (un défaut, dans la prochaine consigne).
- Sans suite depuis 6 mois : la liste des cabinets concernés est affichée avant de confirmer ; seuls les cabinets montrés sont supprimés.
- Licences OFL 1.1 officielles dans docs/licences/ (embarquées dans le .exe). Python 3.13. Fenêtre console suffisante. Pas de signature pour l'instant. Gauthier testera lui-même le coffre Windows depuis Réglages.
Lot B (9 décembre 2026, consigne lot-b.md ; plan dans docs/plans/lot-b.md) :
Partie 5 (corrections du test de Toulouse, 10 049 cabinets, 7 sites sur 150) faite :
- app/selection.py : repartir() = 150 places à parts égales entre les métiers cochés, places non remplies données aux autres ; dans chaque métier tranches de 1 km puis ancienneté ; ordre final distance puis ancienneté. Faux courtiers 66.19B écartés par le nom (bourse, change, or, numismatique, monnaies, métaux précieux, devises, lingots, transfert d'argent), raison « pas un courtier en crédit ».
- app/journal.py : messages techniques (code NAF refusé, traces, erreurs HTTP) dans journal.txt du dossier de données ; pour_le_cgp() ne montre que l'utile (« Carte OpenStreetMap indisponible, réessayez plus tard. », zone trop dense…).
- Étape « Lister » : nombre de cabinets trouvés en direct et barre qui avance (rappel progres() de lancer_recherche, par code NAF).
- OpenStreetMap surchargé : reessayer_osm() après la lecture des sites (cabinets sans site sûr), puis lecture des nouveaux sites.
- Boutons : un long libellé passe à la ligne. Captures d'écran possibles hors ligne avec Edge sans fenêtre (msedge --headless=new --screenshot=… sur un serveur de démo).
- tests/test_lot_b_corrections.py, tests/test_selection.py (répartition, faux courtiers).
Partie 1 (sources officielles ouvertes) faite :
- Vérifié sur data.gouv.fr le 9/12/2026 (Licence Ouverte 2.0) : Annuaire Santé RPPS (ANS, quotidien, ps-libreacces-personne-activite.txt ≈ 835 Mo, 56 colonnes, séparateur |) ; FINESS « Structures » nouvelle génération (ANS, quotidien, JSON .gz ≈ 52 Mo, 767 Mo décompressé ; l'ancien CSV FINESS est arrêté depuis mai 2026) ; Annuaire des avocats du CNB (mensuel, CSV cp1252 ≈ 9,5 Mo, 14 colonnes, pas de téléphone). Aucun annuaire ouvert pour les notaires ni les experts-comptables.
- app/officiel/fichiers.py : SOURCES, fichier trouvé par l'API data.gouv.fr (adresse data.gouv.fr seulement), lu en continu (LecteurJSON pour FINESS), import en une transaction dans officiel.sqlite (dossier de données) ; colonnes gardées : santé 20, officines 9, avocats 10. Santé : professions 10/40/21, hôpitaux et cliniques écartés. etat_des_sources() (mise à jour conseillée après 30 jours).
- Chiffres réels (fichiers du 8/12/2026, import local) : santé 339 558 lignes gardées (médecins 217 786, dentistes 57 027, pharmaciens 64 745) en ~35 s ; officines ouvertes 19 869 (17 111 avec téléphone) ; avocats 81 476 (71 191 avec SIREN). officiel.sqlite : 116 Mo.
- app/officiel/rattachement.py : lien sûr seulement (SIREN/SIRET ; FINESS pour les pharmaciens ; sinon même code postal + même nom de structure ou, pour un EI, même nom + prénom, et une seule correspondance). Téléphones FIXES seulement (source « Annuaire Santé » ou « FINESS », page data.gouv.fr, date du fichier) ; table professionnels (profession, spécialité/savoir-faire, rôle, mode ou barreau).
- Moteur : à l'étape « Préparer les fiches », téléchargement au premier besoin (Dependances.officiel_auto, transport_officiel) puis rattachement. Réglages : panneau « Annuaires officiels » (télécharger / mettre à jour, progression ; app/officiel/gestion.py ; /api/officiel).
- tests/test_officiel.py + tests/donnees_officielles/ (en-tête réel, lignes fictives).
Partie 2 (« qui est qui ») faite :
- app/personnes.py : personnes_du_cabinet() fusionne registre (dirigeants non protégés), site (décideurs) et annuaires officiels (professionnels) par nom + premier prénom normalisés ; rôles clairs (« pharmacien titulaire », « médecin titulaire du cabinet (Médecine Générale) », « avocat » + spécialités + serment), source + date sur chaque ligne ; décideurs d'abord.
- app/registre/autres_societes.py : API Recherche d'entreprises /search (nom_personne, prenoms_personne = premier prénom, type_personne=dirigeant, departement) pour 2 dirigeants par cabinet ; gardé seulement si même nom + même premier prénom d'une personne physique ET siège dans le même département, société active, pas le cabinet lui-même. Tables autres_societes (libellé SCI / holding / activité) et autres_societes_cherchees (pas de relance). Aucune date de naissance lue ni gardée. Appelé à l'étape « Préparer les fiches » (Dependances.autres_societes).
- Fiche : bloc « Les personnes » (rôles et détails avec source, « Dirige aussi », profil LinkedIn s'il existe).
- tests/test_personnes.py, tests/donnees_api/dirigeant_autres_societes.json.
Partie 3 (contexte en phrases) faite :
- app/contexte.py : phrase_contexte() (phrases types, sans IA) → Fiche.phrase : « Cabinet d'avocats créé en 1981 (45 ans), 1 ou 2 salariés, à 1 km. Dirigé par …, qui dirige aussi 2 SCI et une holding. Chiffre d'affaires 2023 : 310 k€ (années précédentes non publiées). Spécialités lues sur le site : … » ; « non publié(e) » pour tout ce qui manque.
- Affichée en tête du panneau Contexte de la fiche ; export Excel : colonne « Contexte en phrases », lignes « Professionnel » et « Autre société » dans l'onglet Contacts.
- tests/test_phrase_contexte.py.
Partie 4 (boutons « Voir sur… », saisie à la main) faite :
- app/liens.py : liens_voir() → Google, LinkedIn (recherche), et Doctolib (recherche Google site:doctolib.fr) pour médecins et dentistes ; nom + métier + ville (ou la personne). Liens ouverts par le CGP (target _blank, noopener) ; l'application ne lit jamais ces pages.
- Fiche : boutons sous le titre, liens LinkedIn / Doctolib par personne ; tableau : petits liens par ligne.
- Table saisies (téléphone, e-mail, site ; une valeur par champ) : PUT /api/cabinets/{siren}/saisie, validée (numéro français, e-mail, adresse de site), vide = effacer ; source « saisi par vous » + date ; passe en premier sur la fiche, dans le tableau et l'export ; jamais touchée par une relance.
- Tableau : décideur = première personne décideur de personnes_du_cabinet() (« Prénom NOM », rôle + origine courte).
- Corrigé : boutons « Télécharger » de Réglages désactivés par erreur (:disabled avec undefined).
- tests/test_voir_et_saisie.py.
Lot B terminé ; bilan dans docs/RAPPORT-NUIT.md (section « Lot B »).

Annuaires officiels EN LIGNE (consigne en-ligne.md, 9 décembre 2026) : plus aucun fichier téléchargé chez le CGP.
- Vérifié le 9/12/2026 : API tabulaire de data.gouv.fr (tabular-api.data.gouv.fr), gratuite, sans clé ; 100 requêtes/s annoncées, 200 lignes par page au plus, réponses de 0,1 à 5 s, service « bêta ». Interrogeables : Annuaire Santé (code postal + code profession), avocats CNB (code postal). FINESS de l'ANS (JSON .gz) NON interrogeable ; API FHIR de l'ANS : clé obligatoire (403), écartée.
- Pharmacies (choix 2 de Gauthier) : FINESS d'Atlasanté (ARS, jeu 5dad52986f44413aca65df95, « t-finess.csv » du 19/05/2026, Licence Ouverte 1.0, sans mise à jour prévue) pour relier l'officine par SIREN/SIRET ; Annuaire Santé seul en secours (FINESS ou nom, pharmacies récentes).
- app/officiel/en_ligne.py : charger(cabinets) → codes postaux des cabinets choisis, par paquets de 5, métiers utiles seulement ; première page puis les autres en parallèle (4 au plus, 8 requêtes/s), reprises 429 / coupure (client du registre) ; plus de 10 000 lignes pour un paquet = source abandonnée (lien pas sûr). Lignes rangées dans une base SQLite EN MÉMOIRE ; une source en panne n'empêche pas les autres (tout ou rien par source).
- app/officiel/rattachement.py inchangé sur le fond (lien sûr, fixes seulement) ; accepte la base en mémoire ; à la relance, ne remplace que les professionnels des sources reçues.
- Moteur : étape « Préparer les fiches » → « annuaires officiels en ligne » puis rattachement ; panne → « Annuaire Santé indisponible pour l'instant, réessayez plus tard. », détail dans journal.txt.
- Réglages : panneau « Annuaires officiels » et adresses /api/officiel retirés. app/officiel/fichiers.py ne télécharge plus rien (description des sources, conversion des lignes).
- Fichiers devenus inutiles (app/officiel/gestion.py, styles .liste-sources, officiel.sqlite du dossier de données) : supprimés le 13/12/2026 avec l'accord de Gauthier.
- Mesure réelle (un code postal, 59000, médecins + pharmacies + avocats) : 14 requêtes, 9 s ; 1 668 lignes santé, 42 officines, 460 avocats lues (en mémoire).
- tests/test_officiel.py réécrit (faux service : filtres, pages, 429, panne).

Corrections du 2e test de Toulouse (11 décembre 2026, plan docs/plans/corrections-toulouse-2.md, accord de Gauthier : a, b et c oui) :
- app/sites/preuve.py : un site n'est « trouvé » qu'avec une PREUVE FORTE sur une même page (accueil, puis mentions légales et contact) : SIREN/SIRET du cabinet, OU mots forts du nom + code postal ou rue, OU mots forts + métier (pas pour un domaine deviné). Pages de parking refusées. Même règle pour OSM, Serper et domaine deviné (la ville seule ne suffit plus).
- app/sites/filtres.py : mots_forts() (sans lieux, mots courants, noms et prénoms très répandus) ; parkings et hébergeurs (vosdomaines, sedo, ovh…), régions, sites publics (*.gouv.fr, mairie, métropole…) et domaines au nom d'une ville refusés.
- Domaine deviné : aucun sans mot fort ; redirection vers un autre domaine refusée (sauf www. et https).
- E-mails : seulement ceux du domaine du site, d'une messagerie grand public ou de l'ordre (notaires.fr, avocat.fr, mssante.fr) ; adresses d'exemple refusées.
- Téléphones : colonne telephones.douteux. Un fixe d'une autre zone (01 à 05) que le cabinet est caché du tableau, visible sur la fiche avec « douteux ».
- Décideurs : commissaires aux comptes, contrôleurs, liquidateurs, membres du conseil de surveillance exclus (metiers.est_role_de_controle) partout (fiche, tableau, autres sociétés, LinkedIn, confirmation par le registre).
- Ancienneté : « créé en 1954 » (tableau, phrase, export) ; « (72 ans d'existence) » sur la fiche.
- Anciennes sélections : les règles actuelles (faux courtiers…) s'appliquent à l'affichage ; cachés et comptés sur « Mes prospects », pas supprimés.
- Annuaire Santé : entrepreneur individuel rattaché par nom de naissance OU d'usage + premier(s) prénom(s) ; s'il est absent de son code postal, lecture de TOUT son département (plage de codes postaux « __greater » / « __strictly_less », vérifiée le 11/12/2026) et rattachement si une seule personne correspond. Département de plus de 10 000 lignes : abandonné.
- app/nettoyage.py + scripts/reverifier_sites.py (simulation par défaut, sur une copie ; --appliquer fait une sauvegarde datée). app/mesure.py + scripts/mesurer_base.py (taux par métier, sur une copie).
- Base de Gauthier (11/12/2026) : 15 sites revérifiés, 12 retirés, 3 gardés. APPLIQUÉ avec son accord (sauvegarde donnees/sauvegardes/prospecteur-2026-12-11-160826.sqlite). Un 1er essai avait retiré à tort un 13e site (SIRET puis SIREN du cabinet collés dans le texte : SIREN non reconnu) : règle corrigée, test ajouté, base remise depuis la sauvegarde puis nettoyée à nouveau.
- Mesure Toulouse après nettoyage simulé : médecins rattachés 61/80 (8 avant). Détail dans docs/RAPPORT-VILLES.md.
- tests/test_corrections_toulouse_2.py (42 tests, cas réels en données fictives).
Partie 6 (tests réels, 11 décembre 2026) : 1er passage fait dans les 5 villes (Bordeaux 10, Lyon 5, Nantes 10, Angers 10, Vannes 20), sans Serper ni Reoon ; 20 cabinets relus à la source par ville. Bilan anonyme dans docs/RAPPORT-VILLES.md.
- scripts/test_ville_reel.py <ville> <rayon> [--garder DOSSIER] : recherche complète en lecture seule, requêtes par service, tableau par métier, échantillon de contrôle (app/mesure.py, décideurs du site compris).
- Faux trouvés et corrigés (un test fictif chacun dans tests/test_corrections_toulouse_2.py) : lien Annuaire Santé par le nom seulement avec un libéral (pas un salarié) ; élèves, étudiants, stagiaires, remplaçants jamais décideurs ; fondateur cité avec une année de plus de 45 ans écarté ; adresse devinée seulement si le format est confirmé par l'adresse d'une personne nommée ; fax écrit dans le texte d'un lien tel: ignoré ; une adresse ou une phrase n'est jamais un titre ; numéro de l'agence web ou de l'hébergeur ignoré ; site à plusieurs agences : seuls les numéros de l'agence du cabinet ; SIREN d'une autre société sur les mentions légales = pas le site du cabinet (preuve par le nom contre-vérifiée sur les mentions légales).
- 2e passage : Bordeaux fait, aucune information fausse sur 20 cabinets. Lyon, Nantes, Angers, Vannes à relancer (interrompu : mémoire de l'ordinateur presque pleine).
- Nettoyage de la base de Gauthier : appliqué le 11/12/2026 (12 sites retirés).
- Limites : sans Serper et avec OpenStreetMap surchargé, 2 à 6 % de sites trouvés ; départements de plus de 10 000 médecins (33, 69) : pas de recherche départementale.

Sources gratuites + « Voir sur Google » (11 décembre 2026, consignes sources-gratuites.md et voir-sur-google.md ; bilan de la partie 1 dans docs/plans/sources-gratuites.md) :
- Décision de Gauthier : AUCUNE solution payante ni clé (pas de Serper, pas de moteur, pas d'Exa) ; PAS l'AFNIC (aucun téléchargement). Annuaires des ordres (notaires.fr, experts-comptables, ORIAS, CCI, OPQIBI) écartés : CGU, robots.txt ou pas d'open data.
- Faux corrigés : téléphone OpenStreetMap gardé seulement si le lieu est SÛR (tous les mots forts du nom dans le nom OSM et moins de 300 m : osm.lieu_sur) ou si son site est prouvé ; domaine deviné prouvé par le SIREN ou le nom + la RUE (le code postal seul ne suffit plus).
- Devinette élargie (app/sites/domaines.py) : 12 essais au plus ; les 4 d'origine d'abord, puis enseigne / nom commercial / sigle (table noms_commerciaux, source registre), tous les modèles en .fr et .com, nom.notaires.fr, nom.avocat.fr, noms des dirigeants (notaires, avocats, experts-comptables ; jamais un nom très répandu). Domaine inexistant (DNS, TransportPublic.nom_existe) : jamais ouvert.
- OpenStreetMap : requête en RECTANGLE (la requête « around » dépassait la limite de temps), instances overpass-api.de puis ovp.dresel.systems et overpass.private.coffee (autorisées, wiki OSM) ; 2 tours ; mention « © les contributeurs d'OpenStreetMap » (ODbL) sur la fiche et dans l'export.
- « Voir sur Google » = l'outil pour compléter : boutons Google (nom + métier + ville) et Google Maps (nom + adresse) en premier, sur le tableau et la fiche (nouvel onglet, jamais lus par l'application). Saisie rapide dans chaque ligne du tableau : on colle un téléphone, un e-mail ou un site, Entrée (POST /api/cabinets/{siren}/saisie-rapide devine le champ ; numéro nettoyé : +33, points, espaces, tirets). Site collé : lu aussitôt (POST /api/cabinets/{siren}/lire-site, lecture_sites.lire_site_indique : robots.txt, 6 pages, politesse), source « site indiqué par vous », sans preuve forte ; SIREN d'une autre société sur le site → avertissement (tableau et fiche). Bouton « Relire le site » sur la fiche. Filtre « Sans téléphone » (liste figée au clic).
- tests/test_google_et_saisie_rapide.py, tests/test_sources_gratuites.py ; tests du domaine deviné et d'OSM mis à jour.
- Mesure du gain (11/12/2026, docs/RAPPORT-VILLES.md) : Toulouse 10 km sites sûrs 1 % → 4 %, téléphones 22 % → 17 % (autre tirage) ; Bordeaux 10 km sites 5 % → 8 %, téléphones 19 % → 21 % ; 6 min par ville au lieu de 12 à 15. Contrôle à la source : 2 téléphones OSM faux, corrigés (osm.lieu_sur : noms dans les deux sens + type OSM compatible avec le métier, GENRES).

Spécialités et métiers ajoutés par le CGP, groupes renommés, options payantes (12 décembre 2026, consigne de Gauthier, points 3, 4, 2, 1) :
- Groupes renommés partout (écrans, filtres, fiche, export) : « Partenaires qui vous envoient des clients » (court : « Partenaire ») et « Clients à démarcher », une phrase d'explication sous chaque titre ; libellés en un seul endroit : metiers.GROUPES, GROUPES_COURTS, EXPLICATIONS. Export : colonne « Groupe ». Les valeurs internes restent « prescripteur » / « client direct ».
- Réglages : clés Reoon et Serper dans « Options avancées (payantes) » (<details>, fermé par défaut), une phrase par clé.
- Métiers ajoutés (app/metiers_perso.py, table metiers_perso) : mot tapé → activités officielles lues dans app/registre/naf2008.json (NAF rév. 2 de l'INSEE, 732 codes, copiée une fois ; aucune requête internet) + MOTS_COURANTS (kiné, ostéo, véto…). Le CGP coche, nomme, choisit partenaire ou client à démarcher. Rangé dans les tables de metiers.py (enregistrer_perso : FAMILLES, METIERS, CATEGORIE_DIRECTE, type_cible) → registre, sélection (EI sans salarié gardés seulement pour un client à démarcher), sites, lecture et fiches sans cas particulier. Chargé à chaque ouverture de base par main.base() et par le moteur. Jamais de particuliers : codes 97, 98, 99 exclus. Un code déjà couvert (cible fixe ou autre métier ajouté) est grisé. Supprimer = supprime_le rempli : retiré des choix, mais les cabinets déjà trouvés gardent métier et groupe ; ajouté à nouveau sous le même nom = même catégorie. Limites : pas d'annuaire officiel, pas de signaux ni de spécialités propres à ces métiers ; OSM ne cherche que les types de lieux déjà connus.
- Spécialités ajoutées (app/specialites_perso.py, table specialites_perso) : nom libre + cibles cochées par le CGP (fixes ou métiers ajoutés) ; fusionnées avec CORRESPONDANCE (specialites_perso.correspondance, cgp.cibles_proposees(…, correspondance)) ; jamais repérées sur le site du CGP ; supprimables. Adresses /api/activites, /api/metiers, /api/mes-specialites.
- tests/test_groupes_et_reglages.py, tests/test_metiers_perso.py (dont une recherche complète avec des vétérinaires fictifs), tests/test_specialites_perso.py. Parcours vérifié dans Edge piloté (ajout, rechargement, suppression puis ajout à nouveau).

Petits écrans et nettoyage (13 décembre 2026) :
- Le « bord droit coupé » de l'écran 1 venait surtout de la méthode de capture : Edge sans fenêtre ne descend pas sous ~500 px avec --window-size, l'image était rognée. Mesuré pour de vrai (largeur émulée), deux vrais débordements trouvés et corrigés : Réglages, chemin du dossier de données (long, sans espace : +130 px) → classe .chemin-long (overflow-wrap) ; écran 1 en 320 px, raisons d'une cible (+2 px) → sous 480 px, les raisons passent sous le nom du métier.
- outils/verifier_affichage.mjs <adresse> [dossier] (Node 22 + Edge, protocole DevTools) : écrans 1 à 5 en 320, 375 et 768 px, formulaires « Ajouter… » ouverts ; signale ce qui dépasse, enregistre les captures. Tout OK le 13/12/2026 (écran 2 vérifié pendant une recherche simulée).
- tests/test_affichage_telephone.py (règles des corrections, fichiers inutiles retirés).
- Supprimés : app/officiel/gestion.py, styles .liste-sources, donnees/officiel.sqlite (116 Mo). Docstring de app/officiel/__init__.py mise à jour (sources en ligne).

Site d'un entrepreneur individuel (15 décembre 2026, cas réel de Toulouse : un avocat EI dont le site porte son seul nom de famille) :
- app/sites/domaines.py : pour une EI (nature 1000), le NOM de famille du registre (dirigeant = la personne) est essayé en premier : nom.fr, nomcollé.fr, puis MODELES_EI (maitre-, -avocat, avocat-, cabinet-, -notaire, etude-, docteur-, dr-, cabinet-dentaire-…) et nom.avocat.fr / nom.notaires.fr ; 12 essais au plus ; jamais un nom très répandu. Preuve inchangée (SIREN, ou tous les mots forts du nom + la rue).
- app/sites/preuve.py : les voies abrégées du registre sont lues (PL, AV, BD, CHE, IMP, ALL, RTE, QUA, CRS, ESP, PAS, PROM, RES, RPT…). Avant, « 11 PL ESQUIROL » ne donnait aucune rue : la preuve par la rue échouait pour toutes ces adresses.
- app/sites/recherche_sites.py : REGLES_SITES (version des règles, à changer à chaque amélioration de la recherche des sites) ; colonne sites.regles. Une nouvelle recherche réessaie les cabinets « non trouvé » de ses 150 cherchés avec des règles plus anciennes ; trouvés, douteux, suivi et notes jamais touchés ; un site trouvé ainsi est lu à l'étape suivante. Pas de bouton.
- tests/test_entrepreneur_individuel_site.py : famille fictive TESTARD-VERNOUILLAC (avocat trouvé ; médecin à une autre adresse jamais rattaché ; avocate à la même rue rattachée ; autre rue non) ; nouvel essai des « non trouvé ».
- Vérifié en réel (lecture seule, copie de la base, 15/12/2026) : l'avocat trouvé sur son site (nom + place) ; le médecin du même nom (autre rue) non rattaché ; une avocate du même nom à la même adresse NON rattachée, car son prénom n'est pas sur le site (règle prudente gardée).
- Limite : seuls les cabinets de nouveau sélectionnés par une recherche sont réessayés (la sélection étant la même pour la même zone et les mêmes métiers, c'est le cas habituel).
