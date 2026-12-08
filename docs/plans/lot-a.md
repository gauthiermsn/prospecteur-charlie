# Lot A : OpenStreetMap pour tous les métiers, lien LinkedIn, domaine deviné

Consigne de nuit du 8 décembre 2026.

1. **OpenStreetMap** (app/sites/osm.py) : en plus des bureaux (office=*, qui couvre aussi
   office=engineer) et des agences immobilières, on cherche les pharmacies
   (amenity=pharmacy), médecins (amenity=doctors), dentistes (amenity=dentist) et
   healthcare=*. Les lieux SANS site sont gardés s'ils ont un téléphone
   (phone / contact:phone). Même rapprochement nom + distance (1,5 km).
   Le téléphone est enregistré dans `telephones` avec la source « OpenStreetMap »,
   le lien vers l'objet OSM et la date. Prudence : seulement les fixes (un portable
   n'est gardé que s'il est publié sur le site du cabinet, décision de l'étape 4).
2. **Domaine deviné** (app/sites/domaines.py), gratuit, en dernier recours : 4 candidats
   au plus (ex. etude-dupont.fr, dupont-notaires.fr, dupont.fr), chacun vérifié par
   la vérification existante, mais plus sévère : TOUS les mots distinctifs du nom
   doivent être sur la page (la ville seule ou le nom dans l'adresse ne suffisent
   pas). Source « nom de domaine deviné puis vérifié ». La lecture (étape 4)
   confirme ensuite le SIREN dans les mentions légales.
3. **LinkedIn** (app/sites/linkedin.py), seulement avec une clé Serper : pour chaque
   décideur (site, sinon dirigeant du registre non protégé), recherche
   « "Prénom Nom" métier ville site:linkedin.com/in ». On garde le lien seulement si
   c'est une page linkedin.com/in/ et que le prénom ET le nom sont dans le titre.
   On stocke UNIQUEMENT l'URL (source Serper, date). On n'ouvre jamais la page.
   Chaque recherche est comptée dans utilisation_serper. Pas refait à la relance.
4. **Base** : colonne `source` ajoutée à `telephones` (petite mise à niveau des bases
   existantes), table `liens_linkedin`.
5. Tests hors ligne : Overpass, Serper et sites simulés.
