"""Données fictives de la maquette (étape 1).

Toutes les adresses sont sur des domaines .test : rien de réel.
Elles seront remplacées par la base SQLite à l'étape 7.
Pas de note de priorité : chaque cabinet a une fiche de contexte (« non publiée »
quand l'information manque) et un type, prescripteur ou client direct.
"""

# Fiabilité d'un e-mail : texte affiché et couleur (vert = sûr, jaune = à vérifier)
FIABILITES = {
    "verifie": ("vérifié", "ok"),
    "devine": ("deviné", "attention"),
    "devine_format": ("deviné (même format)", "attention"),
    "generale": ("adresse générale", "attention"),
    "publiee": ("publiée sur le site", "ok"),
    "invalide": ("invalide", "danger"),
}

ADRESSES = {
    1: "12 rue Exemple, 59700 Marcq-en-Barœul · à 6 km",
    2: "4 avenue Exemple, 59650 Villeneuve-d'Ascq · à 11 km",
    3: "30 rue Exemple, 59000 Lille · à 2 km",
    4: "8 place Exemple, 59000 Lille · à 3 km",
    5: "21 boulevard Exemple, 59100 Roubaix · à 13 km",
    6: "5 place Exemple, 59800 Lille · à 1 km",
}

STATUTS = ["À contacter", "Contacté", "RDV pris", "Pas intéressé"]

CABINETS = [
    {
        "id": 1,
        "nom": "Étude notariale Exemple",
        "metier": "Notaires",
        "ville": "Marcq-en-Barœul",
        "distance_km": 6,
        "type": "Prescripteur",
        "contexte": [
            ["Activité", "notaire · activités juridiques"],
            ["Où", ADRESSES[1]],
            ["Depuis", "créé le 1er mars 2009 (17 ans)"],
            ["Effectif", "10 à 19 salariés (2024)"],
            ["Établissements", "1 ouvert"],
            ["Chiffre d'affaires", "non publiée"],
            ["Résultat net", "non publiée"],
        ],
        "signaux": ["transmission", "succession"],
        "etiquettes": ["transmission", "succession", "recrute"],
        "etiquette_neutre": "aucun partenaire patrimonial cité",
        "decideur": "Me Claire Exemple",
        "decideur_titre": "notaire associée",
        "telephone": "03 20 00 00 00",
        "email": "c.exemple@etude-exemple.test",
        "email_fiabilite": "verifie",
        "suivi": "RDV pris",
        "date_rdv": "15 décembre 2026, 9 h 30",
        "date_rdv_courte": "15/12",
        "presentation": (
            "Étude de 3 notaires associés et environ 12 collaborateurs, créée en 2009. "
            "Le site met en avant la transmission d'entreprise, les successions et les "
            "donations. Elle recrute un notaire assistant. Aucun conseiller en gestion "
            "de patrimoine n'est cité comme partenaire."
        ),
        "personnes": [
            {
                "nom": "Me Claire Exemple",
                "titre": "notaire associée · décideuse",
                "email": "c.exemple@etude-exemple.test",
                "fiabilite": "verifie",
                "telephone": "03 20 00 00 00",
            },
            {
                "nom": "Me Hugo Exemple",
                "titre": "notaire associé",
                "email": "h.exemple@etude-exemple.test",
                "fiabilite": "devine_format",
                "telephone": "03 20 00 00 00",
            },
            {
                "nom": "Accueil de l'étude",
                "titre": "adresse générale",
                "email": "accueil@etude-exemple.test",
                "fiabilite": "publiee",
                "telephone": "",
            },
        ],
        "sources": [
            {"texte": "Fiche au registre officiel (annuaire des entreprises)", "url": "https://registre.example/etude-exemple"},
            {"texte": "etude-exemple.test · page « Notre équipe »", "url": "https://etude-exemple.test/equipe"},
            {"texte": "etude-exemple.test · page « Transmission d'entreprise »", "url": "https://etude-exemple.test/transmission"},
        ],
        "lu_le": "8 décembre 2026",
        "adresse": "12 rue Exemple, 59700 Marcq-en-Barœul",
        "notes": [
            {
                "date": "9 déc. 2026 · appel",
                "texte": "Me Exemple intéressée, plusieurs dossiers de cession en 2027. Café le 15/12.",
            }
        ],
    },
    {
        "id": 2,
        "nom": "Office Notarial du Parc",
        "metier": "Notaires",
        "ville": "Villeneuve-d'Ascq",
        "distance_km": 11,
        "type": "Prescripteur",
        "contexte": [
            ["Activité", "notaire · activités juridiques"],
            ["Où", ADRESSES[2]],
            ["Depuis", "créé le 12 juin 1987 (39 ans)"],
            ["Effectif", "6 à 9 salariés (2024)"],
            ["Établissements", "1 ouvert"],
            ["Chiffre d'affaires", "non publiée"],
            ["Résultat net", "non publiée"],
        ],
        "signaux": ["transmission"],
        "etiquettes": ["transmission"],
        "etiquette_neutre": "",
        "decideur": "Me Louis Exemple",
        "decideur_titre": "notaire",
        "telephone": "03 20 00 00 02",
        "email": "",
        "email_fiabilite": "",
        "suivi": "À contacter",
        "date_rdv": "",
        "date_rdv_courte": "",
        "presentation": (
            "Office de 2 notaires. Le site présente la transmission d'entreprise et "
            "le conseil aux familles. Aucune adresse e-mail publiée."
        ),
        "personnes": [
            {
                "nom": "Me Louis Exemple",
                "titre": "notaire · décideur",
                "email": "",
                "fiabilite": "",
                "telephone": "03 20 00 00 02",
            }
        ],
        "sources": [
            {"texte": "Fiche au registre officiel (annuaire des entreprises)", "url": "https://registre.example/office-du-parc"},
            {"texte": "notaires-du-parc.test · page « L'office »", "url": "https://notaires-du-parc.test/office"},
        ],
        "lu_le": "8 décembre 2026",
        "adresse": "4 avenue Exemple, 59650 Villeneuve-d'Ascq",
        "notes": [],
    },
    {
        "id": 3,
        "nom": "Cabinet Compta Exemple",
        "metier": "Experts-comptables",
        "ville": "Lille",
        "distance_km": 2,
        "type": "Prescripteur",
        "contexte": [
            ["Activité", "expert-comptable · activités comptables"],
            ["Où", ADRESSES[3]],
            ["Depuis", "créé le 4 avril 2015 (11 ans)"],
            ["Effectif", "6 à 9 salariés (2024)"],
            ["Établissements", "1 ouvert"],
            ["Chiffre d'affaires", "640 k€ (2024)"],
            ["Résultat net", "58 k€ (2024)"],
        ],
        "signaux": ["création", "cession"],
        "etiquettes": ["création", "cession"],
        "etiquette_neutre": "",
        "decideur": "Paul Exemple",
        "decideur_titre": "gérant (registre)",
        "telephone": "03 20 00 00 01",
        "email": "p.exemple@compta-exemple.test",
        "email_fiabilite": "devine",
        "suivi": "Contacté",
        "date_rdv": "",
        "date_rdv_courte": "",
        "presentation": (
            "Cabinet d'expertise comptable d'environ 8 personnes. Le site parle de "
            "création et de cession d'entreprise. Le gérant est connu par le registre."
        ),
        "personnes": [
            {
                "nom": "Paul Exemple",
                "titre": "gérant (registre) · décideur",
                "email": "p.exemple@compta-exemple.test",
                "fiabilite": "devine",
                "telephone": "03 20 00 00 01",
            }
        ],
        "sources": [
            {"texte": "Fiche au registre officiel (annuaire des entreprises)", "url": "https://registre.example/compta-exemple"},
            {"texte": "compta-exemple.test · page « Nos missions »", "url": "https://compta-exemple.test/missions"},
        ],
        "lu_le": "8 décembre 2026",
        "adresse": "30 rue Exemple, 59000 Lille",
        "notes": [],
    },
    {
        "id": 4,
        "nom": "Exemple Avocats Associés",
        "metier": "Avocats d'affaires",
        "ville": "Lille",
        "distance_km": 3,
        "type": "Prescripteur",
        "contexte": [
            ["Activité", "avocat · activités juridiques"],
            ["Où", ADRESSES[4]],
            ["Depuis", "créé le 20 janvier 2011 (15 ans)"],
            ["Effectif", "3 à 5 salariés (2024)"],
            ["Établissements", "1 ouvert"],
            ["Chiffre d'affaires", "non publiée"],
            ["Résultat net", "non publiée"],
        ],
        "signaux": ["droit des sociétés"],
        "etiquettes": ["droit des sociétés"],
        "etiquette_neutre": "",
        "decideur": "Me Sarah Exemple",
        "decideur_titre": "avocate associée",
        "telephone": "03 20 00 00 03",
        "email": "s.exemple@avocats-exemple.test",
        "email_fiabilite": "verifie",
        "suivi": "À contacter",
        "date_rdv": "",
        "date_rdv_courte": "",
        "presentation": (
            "Cabinet de 4 avocats en droit des affaires. Le site met en avant le "
            "droit des sociétés et les opérations de cession."
        ),
        "personnes": [
            {
                "nom": "Me Sarah Exemple",
                "titre": "avocate associée · décideuse",
                "email": "s.exemple@avocats-exemple.test",
                "fiabilite": "verifie",
                "telephone": "03 20 00 00 03",
            }
        ],
        "sources": [
            {"texte": "Fiche au registre officiel (annuaire des entreprises)", "url": "https://registre.example/avocats-exemple"},
            {"texte": "avocats-exemple.test · page « Le cabinet »", "url": "https://avocats-exemple.test/cabinet"},
        ],
        "lu_le": "8 décembre 2026",
        "adresse": "8 place Exemple, 59000 Lille",
        "notes": [],
    },
    {
        "id": 5,
        "nom": "Audit Conseil Exemple",
        "metier": "Experts-comptables",
        "ville": "Roubaix",
        "distance_km": 13,
        "type": "Prescripteur",
        "contexte": [
            ["Activité", "expert-comptable · activités comptables"],
            ["Où", ADRESSES[5]],
            ["Depuis", "créé le 2 octobre 2001 (25 ans)"],
            ["Effectif", "20 à 49 salariés (2024)"],
            ["Établissements", "2 ouverts (3 au total)"],
            ["Chiffre d'affaires", "2,4 M€ (2024)"],
            ["Résultat net", "180 k€ (2024)"],
        ],
        "signaux": ["recrute"],
        "etiquettes": ["recrute"],
        "etiquette_neutre": "",
        "decideur": "Marc Exemple",
        "decideur_titre": "expert-comptable associé",
        "telephone": "03 20 00 00 04",
        "email": "contact@audit-exemple.test",
        "email_fiabilite": "generale",
        "suivi": "Pas intéressé",
        "date_rdv": "",
        "date_rdv_courte": "",
        "presentation": (
            "Cabinet d'audit et d'expertise comptable. Le site indique qu'il recrute. "
            "Seule une adresse générale est publiée."
        ),
        "personnes": [
            {
                "nom": "Marc Exemple",
                "titre": "expert-comptable associé · décideur",
                "email": "contact@audit-exemple.test",
                "fiabilite": "generale",
                "telephone": "03 20 00 00 04",
            }
        ],
        "sources": [
            {"texte": "Fiche au registre officiel (annuaire des entreprises)", "url": "https://registre.example/audit-exemple"},
            {"texte": "audit-exemple.test · page « Recrutement »", "url": "https://audit-exemple.test/recrutement"},
        ],
        "lu_le": "8 décembre 2026",
        "adresse": "21 boulevard Exemple, 59100 Roubaix",
        "notes": [],
    },
    {
        "id": 6,
        "nom": "Cabinet dentaire Exemple",
        "metier": "Dentistes",
        "ville": "Lille",
        "distance_km": 1,
        "type": "Client direct",
        "contexte": [
            ["Activité", "dentiste · chirurgie dentaire"],
            ["Où", ADRESSES[6]],
            ["Depuis", "créé le 15 septembre 2018 (8 ans)"],
            ["Effectif", "non publiée"],
            ["Établissements", "1 ouvert"],
            ["Chiffre d'affaires", "non publiée"],
            ["Résultat net", "non publiée"],
        ],
        "signaux": [],
        "etiquettes": [],
        "etiquette_neutre": "",
        "decideur": "Dr Inès Exemple",
        "decideur_titre": "chirurgien-dentiste (registre)",
        "telephone": "03 20 00 00 06",
        "email": "",
        "email_fiabilite": "",
        "suivi": "À contacter",
        "date_rdv": "",
        "date_rdv_courte": "",
        "presentation": "",
        "personnes": [
            {
                "nom": "Dr Inès Exemple",
                "titre": "chirurgien-dentiste · registre",
                "email": "",
                "fiabilite": "",
                "telephone": "03 20 00 00 06",
            }
        ],
        "sources": [
            {"texte": "Fiche au registre officiel (annuaire des entreprises)", "url": "https://registre.example/dentaire-exemple"},
        ],
        "lu_le": "8 décembre 2026",
        "adresse": "5 place Exemple, 59800 Lille",
        "notes": [],
    },
]


def trouver_cabinet(cabinet_id: int):
    """Renvoie le cabinet qui a cet identifiant, ou None s'il n'existe pas."""
    for cabinet in CABINETS:
        if cabinet["id"] == cabinet_id:
            return cabinet
    return None


def contexte_court(cabinet) -> str:
    """Pour le tableau : ancienneté et effectif en quelques mots."""
    lignes = dict(cabinet["contexte"])
    depuis = lignes["Depuis"]
    annee = depuis.split(" (")[0].rsplit(" ", 1)[-1] if depuis != "non publiée" else ""
    effectif = lignes["Effectif"].split(" (")[0]
    morceaux = [f"créé en {annee}" if annee else "création non publiée",
                "effectif non publié" if effectif == "non publiée" else effectif]
    return " · ".join(morceaux)


for _c in CABINETS:
    _c["contexte_court"] = contexte_court(_c)
    _c["annee"] = _c["contexte_court"][9:13] if _c["contexte_court"].startswith("créé en") else "9999"

# Même ordre que la vraie sélection : tranches de 1 km, puis le plus ancien d'abord
CABINETS.sort(key=lambda c: (int(c["distance_km"]), c["annee"]))
