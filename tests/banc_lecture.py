"""Banc de lecture : 8 sites fictifs (.test) et les bonnes réponses attendues.

Utilisé par tests/test_lecture.py (tout doit être juste) et par
scripts/banc_lecture.py (affiche le score et le temps). Aucun appel réseau :
les pages sont servies depuis tests/sites_fictifs/banc/.

Score d'un site = informations justes / (attendues + trouvées en trop).
"""

import asyncio
import tempfile
import time
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import httpx

from app.base import ouvrir_base
from app.lecture import coordonnees as C
from app.lecture.lecture_sites import lire_sites
from app.sites.reseau import TransportPublic
from app.sites.verification import Politesse

DOSSIER = Path(__file__).parent / "sites_fictifs" / "banc"
AUJOURDHUI = date(2026, 12, 8)
IP_PUBLIQUE = "93.184.215.14"

BANC = [
    {
        "site": "etude-alpha", "siren": "900000601", "nom": "SCP ALPHA", "categorie": "notaire",
        "creation": "1985-04-01", "dirigeants": [("DUPONT", "Claire")],
        "attendu": {
            "statut": "lu",
            "decideurs": {"Claire Dupont · Notaire associée · registre", "Hugo Martin · Notaire associé"},
            "telephones": {"03 20 11 22 33 (fixe)"},
            "emails": {"c.dupont@etude-alpha.test (publiée)", "h.martin@etude-alpha.test (deviné (même format))",
                       "accueil@etude-alpha.test (générale)"},
            "signaux": {"transmission", "succession", "donation", "patrimoine", "aucun conseiller en patrimoine cité"},
            "specialites": {"droit de la famille", "immobilier", "succession", "donation", "divorce", "droit rural",
                            "baux commerciaux", "entreprise"},
            "equipe": 12, "siren": True,
            "presentation": "L'office notarial Alpha accompagne depuis 1985",
        },
    },
    {
        "site": "avocats-beta", "siren": "900000602", "nom": "BETA AVOCATS", "categorie": "avocat",
        "creation": "2005-02-01", "dirigeants": [("LAMBERT", "Sarah")],
        "attendu": {
            "statut": "lu",
            "decideurs": {"Sarah Lambert · Avocate associée · registre"},
            "telephones": {"03 20 44 55 66 (fixe)", "06 12 34 56 78 (mobile)"},
            "emails": {"s.lambert@avocats-beta.test (publiée)", "contact@avocats-beta.test (générale)"},
            "signaux": {"transmission", "cession", "recrutement", "aucun conseiller en patrimoine cité"},
            "specialites": {"droit des sociétés", "droit fiscal"},
            "equipe": None, "siren": False,
            "presentation": "Fondé en 2005 par Maître Sarah LAMBERT",
        },
    },
    {
        "site": "compta-gamma", "siren": "900000603", "nom": "GAMMA EXPERTISE", "categorie": "expert-comptable",
        "creation": "2001-09-01", "dirigeants": [],
        "attendu": {
            "statut": "lu",
            "decideurs": {"Marc Lefèvre · Expert-comptable associé"},
            "telephones": {"03 20 77 88 99 (fixe)"},
            "emails": {"contact@compta-gamma.test (générale)"},   # aucun format visible : rien de deviné
            "signaux": {"transmission", "création d'entreprise", "patrimoine", "partenaires cités",
                        "conseiller en patrimoine cité"},
            "specialites": {"création d'entreprise", "transmission", "paie", "fiscalité", "patrimoine",
                            "professions libérales"},
            "equipe": 20, "siren": False,
            "presentation": "Gamma Expertise, cabinet d'expertise comptable",
        },
    },
    {
        "site": "dentaire-delta", "siren": "900000604", "nom": "MADAME INES MOREL", "categorie": "dentiste",
        "creation": "2024-03-01", "dirigeants": [],
        "attendu": {
            "statut": "lu",
            "decideurs": {"Inès Morel · Chirurgien-dentiste"},
            "telephones": {"03 20 55 66 77 (fixe)"},
            "emails": {"cabinet.delta@webmail.test (générale)"},
            "signaux": {"installation récente", "recherche d'associé ou de successeur", "création de SEL, SCM ou SELARL"},
            "specialites": {"orthodontie", "implantologie"},
            "equipe": None, "siren": False,
            "presentation": "Le Dr Inès Morel, chirurgien-dentiste",
        },
    },
    {
        "site": "pharmacie-epsilon", "siren": "900000605", "nom": "PHARMACIE EPSILON", "categorie": "pharmacie",
        "creation": "1992-06-01", "dirigeants": [("BERNARD", "Luc")],
        "attendu": {
            "statut": "lu",
            "decideurs": {"Luc Bernard · Pharmacien titulaire · registre"},
            "telephones": {"03 20 99 88 77 (fixe)"},
            "emails": {"pharmacie.epsilon@webmail.test (générale)"},
            "signaux": {"départ en retraite", "cession de patientèle ou de clientèle"},
            "specialites": {"orthopédie", "matériel médical", "vaccination", "homéopathie", "phytothérapie",
                            "préparations magistrales", "téléconsultation"},
            "equipe": None, "siren": False,
            "presentation": "La pharmacie Epsilon accueille ses patients",
        },
    },
    {
        "site": "ingenierie-zeta", "siren": "900000606", "nom": "ZETA INGENIERIE", "categorie": "ingénierie",
        "creation": "2010-01-01", "dirigeants": [("FAURE", "Julie")],
        "attendu": {
            "statut": "lu",
            "decideurs": {"Julie Faure · Présidente · registre"},
            "telephones": {"03 20 12 34 56 (fixe)"},
            "emails": {"j.faure@ingenierie-zeta.test (publiée)", "contact@ingenierie-zeta.test (générale)"},
            "signaux": {"recrutement"},
            "specialites": {"structure", "béton armé", "thermique", "fluides"},
            "equipe": 35, "siren": True,
            "presentation": "Zeta Ingénierie est un bureau d'études techniques",
        },
    },
    {
        "site": "site-protege", "siren": "900000607", "nom": "CABINET PROTEGE", "categorie": "avocat",
        "creation": "2000-01-01", "dirigeants": [], "statut_http": 403,
        "attendu": {"statut": "site protégé", "decideurs": set(), "telephones": set(), "emails": set(),
                    "signaux": set(), "specialites": set(), "equipe": None, "siren": False, "presentation": ""},
    },
    {
        "site": "medecin-eta", "siren": "900000608", "nom": "MONSIEUR PAUL HENRY", "categorie": "médecin",
        "creation": "2025-09-01", "dirigeants": [],
        "attendu": {
            "statut": "lu",
            "decideurs": {"Paul Henry · Médecin généraliste"},
            "telephones": {"03 20 33 44 55 (fixe)"},
            "emails": set(),
            "signaux": {"installation récente"},
            "specialites": {"médecine générale", "médecine du sport", "échographie"},
            "equipe": None, "siren": False,
            "presentation": "Le cabinet du Dr Henry accueille",
        },
    },
]


def pages_web() -> dict:
    """(hôte, chemin) → réponse, pour tous les sites du banc."""
    pages = {}
    for cas in BANC:
        hote = f"{cas['site']}.test"
        for fichier in (DOSSIER / cas["site"]).iterdir():
            if fichier.suffix == ".txt":
                pages[(hote, "/robots.txt")] = httpx.Response(
                    200, headers={"content-type": "text/plain"}, text=fichier.read_text(encoding="utf-8"))
                continue
            chemin = "/" if fichier.stem == "accueil" else f"/{fichier.stem}"
            pages[(hote, chemin)] = httpx.Response(
                cas.get("statut_http", 200), headers={"content-type": "text/html; charset=utf-8"},
                content=fichier.read_bytes())
    return pages


def transport_banc() -> TransportPublic:
    pages = pages_web()

    async def resoudre(hote, port, delai):
        return [IP_PUBLIQUE]

    def repondre(requete):
        return pages.get((requete.headers["Host"], requete.url.path), httpx.Response(404, text="introuvable"))

    return TransportPublic(resoudre=resoudre, interne=httpx.MockTransport(repondre))


class _TempsFactice:
    def __init__(self):
        self.t = 0.0

    def horloge(self):
        return self.t

    async def sommeil(self, s):
        self.t += s


def preparer_base(connexion):
    """Une recherche, les 8 cabinets sélectionnés, leur site « trouvé »."""
    r = connexion.execute(
        """INSERT INTO recherches (ville, code_insee, latitude, longitude, rayon_km, metiers, lancee_le, source)
           VALUES ('Exempleville', '99001', 50.0, 3.0, 10, '[]', '2026-12-08', 'banc')""").lastrowid
    for rang, cas in enumerate(BANC, 1):
        s = cas["siren"]
        connexion.execute(
            """INSERT INTO cabinets (siren, nom, categorie, raison_categorie, date_creation, source, source_url, lu_le)
               VALUES (?, ?, ?, 'banc', ?, 'banc', 'https://registre.example', '2026-12-08')""",
            (s, cas["nom"], cas["categorie"], cas["creation"]))
        for nom, prenoms in cas["dirigeants"]:
            connexion.execute("INSERT INTO dirigeants (siren, type, nom, prenoms, qualite, source, lu_le) "
                              "VALUES (?, 'personne', ?, ?, 'Gérant', 'banc', '2026-12-08')", (s, nom, prenoms))
        connexion.execute("INSERT INTO recherche_cabinets VALUES (?, ?, NULL, 1.0)", (r, s))
        connexion.execute("INSERT INTO selections VALUES (?, ?, ?, '1,0 km', '2026-12-08')", (r, s, rang))
        connexion.execute("INSERT INTO sites (siren, statut, url, domaine, source, raison, lu_le) VALUES (?, 'trouvé', ?, ?, 'banc', 'banc', '2026-12-08')",
                          (s, f"https://{cas['site']}.test/", f"{cas['site']}.test"))
    connexion.commit()
    return r


def ce_qui_a_ete_lu(connexion, siren: str) -> dict:
    lecture = connexion.execute("SELECT * FROM lectures WHERE siren = ?", (siren,)).fetchone()
    q = lambda sql: connexion.execute(sql, (siren,)).fetchall()  # noqa: E731
    return {
        "statut": lecture["statut"] if lecture else None,
        "decideurs": {f"{p['prenom']} {p['nom']} · {p['titre']}" + (" · registre" if p["confirme_registre"] else "")
                      for p in q("SELECT * FROM personnes WHERE siren = ?")},
        "telephones": {f"{t['numero']} ({t['type']})" for t in q("SELECT * FROM telephones WHERE siren = ?")},
        "emails": {f"{e['adresse']} ({e['statut']})" for e in q("SELECT * FROM emails WHERE siren = ?")},
        "signaux": {s["signal"] for s in q("SELECT * FROM signaux WHERE siren = ?")},
        "specialites": {s["specialite"] for s in q("SELECT * FROM specialites WHERE siren = ?")},
        "equipe": lecture["taille_equipe"] if lecture else None,
        "siren": bool(lecture and lecture["siren_confirme"]),
        "presentation": (lecture["presentation"] or "") if lecture else "",
        "presentation_url": (lecture["presentation_url"] or "") if lecture else "",
    }


@dataclass
class Resultat:
    site: str
    justes: int = 0
    total: int = 0
    erreurs: list[str] = field(default_factory=list)


def comparer(cas, lu) -> Resultat:
    res, attendu = Resultat(cas["site"]), cas["attendu"]
    for cle in ("decideurs", "telephones", "emails", "signaux", "specialites"):
        a, t = set(attendu[cle]), set(lu[cle])
        res.justes += len(a & t)
        res.total += len(a | t)
        res.erreurs += [f"{cle} manquant : {x}" for x in sorted(a - t)]
        res.erreurs += [f"{cle} en trop : {x}" for x in sorted(t - a)]
    for cle in ("statut", "equipe", "siren"):
        res.total += 1
        if attendu[cle] == lu[cle]:
            res.justes += 1
        else:
            res.erreurs.append(f"{cle} : attendu {attendu[cle]!r}, lu {lu[cle]!r}")
    res.total += 1
    bon = lu["presentation"].startswith(attendu["presentation"]) if attendu["presentation"] else not lu["presentation"]
    bon = bon and len(lu["presentation"]) <= 300 and (bool(lu["presentation_url"]) == bool(lu["presentation"]))
    if bon:
        res.justes += 1
    else:
        res.erreurs.append(f"présentation : {lu['presentation'][:80]!r}")
    return res


def executer(chemin_base: Path | None = None):
    """Lit les 8 sites du banc ; renvoie (résultats par site, bilan de lecture, connexion)."""
    if chemin_base is None:
        chemin_base = Path(tempfile.mkdtemp(prefix="banc-")) / "banc.sqlite"
    connexion = ouvrir_base(chemin_base)
    r = preparer_base(connexion)
    temps = _TempsFactice()
    debut = time.perf_counter()
    # webmail.test joue le rôle d'une messagerie grand public (données fictives uniquement)
    ancien = C.MESSAGERIES_PUBLIQUES
    C.MESSAGERIES_PUBLIQUES = ancien | {"webmail.test"}
    try:
        bilan = asyncio.run(lire_sites(connexion, r, transport_sites=transport_banc(),
                                       politesse=Politesse(horloge=temps.horloge, sommeil=temps.sommeil),
                                       aujourdhui=AUJOURDHUI))
    finally:
        C.MESSAGERIES_PUBLIQUES = ancien
    bilan.duree = time.perf_counter() - debut
    bilan.attente_politesse = temps.t
    resultats = [comparer(cas, ce_qui_a_ete_lu(connexion, cas["siren"])) for cas in BANC]
    return resultats, bilan, connexion
