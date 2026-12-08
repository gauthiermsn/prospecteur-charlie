# Étape 6 : spécialités du CGP, cibles proposées, fiche de contexte complète

1. **Site du CGP** (app/cgp.py, facultatif) : lu avec les mêmes règles que les cabinets
   (robots.txt, 6 pages au plus, 1 à 2 s entre pages). Spécialités repérées par
   mots-clés : Transmission, Chefs d'entreprise, Retraite, Immobilier, Professions
   libérales, Expatriés, Fiscalité, Prévoyance ; chacune avec la phrase et la page.
   Les témoignages sont ignorés.
2. **Cibles proposées** : table de correspondance spécialité → métiers, en deux groupes
   (Prescripteurs, Clients directs), chaque cible avec ses raisons. Sans spécialité :
   notaires et experts-comptables. Le CGP coche librement.
3. **Fiche de contexte complète** (app/contexte.py) : chaque information porte sa
   source, sa date et sa page (Info), plus les listes Décideurs (site), Dirigeants
   (registre, sauf protégés), Téléphones (site puis OpenStreetMap), E-mails (avec
   fiabilité), LinkedIn (adresse seulement), Signaux. « non publiée » si absent.
   resume_court() pour le tableau : « 28 ans · 10 à 19 salariés ».
4. Tests : faux site de CGP (.test), fiche complète sur le banc de l'étape 4.
