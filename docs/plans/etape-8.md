# Étape 8 : suivi, notes, export Excel, réglages

1. **Suivi** (tables suivi et notes, app/prospects.py) : À contacter, Contacté, RDV pris
   (avec date et heure), Pas intéressé ; notes datées, effaçables. Jamais touchés par
   une relance (tables à part).
2. **Export Excel** (app/export.py, openpyxl) : onglet Prospects (une ligne par cabinet,
   suivi et notes compris), onglet Contacts (chaque personne, téléphone, e-mail, lien,
   signal, site avec sa source, sa page et sa date), onglet Lisez-moi (sources et rappel
   RGPD). Les valeurs qui commencent par = + - @ sont neutralisées (pas de formule
   exécutée à l'ouverture).
3. **Réglages** (app/reglages.py) : clés Serper et Reoon saisies à l'écran et rangées dans
   le coffre Windows, jamais réaffichées (« enregistrée (…a1b2) ») ; ville et site du
   cabinet ; dossier de données (copie, l'ancien fichier est gardé ; retenu dans
   %APPDATA%\ProspecteurCharlie\config.json) ; sauvegarde datée (dossier sauvegardes/) ;
   suppression des contacts sans suite depuis 6 mois, avec confirmation.
4. **Plus de CDN** : Alpine.js 3.14.9 et les polices Inter et Instrument Serif copiés dans
   app/static (licences dans NOTICE).
