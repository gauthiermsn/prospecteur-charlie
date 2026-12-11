"""« Qui est qui » : une fiche par personne d'un cabinet, sans doublon.

Une personne peut venir de plusieurs sources : registre officiel (dirigeants), site du
cabinet (décideurs), Annuaire Santé ou annuaire des avocats (professionnels). On les
fusionne par nom + premier prénom (sans accents ni majuscules). Chaque information garde
sa source et sa date. Décideurs d'abord. Dirigeants protégés : jamais affichés.
"""

import sqlite3
from dataclasses import dataclass, field

from app.registre.autres_societes import cle_personne, normaliser
from app.registre.metiers import est_role_de_controle

SOURCE_SITE = "site du cabinet"

# Rôle de l'Annuaire Santé → rôle clair (la profession est ajoutée devant)
ROLES_SANTE = {
    "titulaire d'officine": ("titulaire", True),
    "titulaire de cabinet": ("titulaire du cabinet", True),
    "associé dans une société d'exercice ou scp": ("associé", True),
    "adjoint": ("adjoint", False),
    "collaborateur": ("collaborateur", False),
    "salarié en poste fixe": ("salarié", False),
    "remplaçant": ("remplaçant", False),
}
PROFESSIONS_COURTES = {"Chirurgien-Dentiste": "chirurgien-dentiste", "Médecin": "médecin",
                       "Pharmacien": "pharmacien"}
MOTS_NON_DECIDEURS = ("collaborat", "salari", "adjoint", "assistant", "stagiaire", "clerc", "secrétaire")


@dataclass
class Info:
    valeur: str
    source: str
    date: str
    url: str | None = None


@dataclass
class Personne:
    prenom: str
    nom: str
    roles: list[Info] = field(default_factory=list)
    details: list[Info] = field(default_factory=list)     # spécialité, serment, mode d'exercice…
    decideur: bool = False
    rang: int = 0
    autres_societes: list[dict] = field(default_factory=list)
    linkedin: Info | None = None

    @property
    def nom_affiche(self) -> str:
        prenom = " ".join(m.capitalize() for m in self.prenom.replace("-", "- ").split()).replace("- ", "-")
        return f"{prenom} {self.nom.upper()}".strip()

    @property
    def cle(self) -> str:
        return cle_personne(self.nom, self.prenom)

    @property
    def role_principal(self) -> str:
        return self.roles[0].valeur if self.roles else "rôle non publié"

    @property
    def resume_autres(self) -> str:
        """« 2 SCI et une holding » (pour la phrase de contexte)."""
        return resume_societes(self.autres_societes)


def resume_societes(societes: list[dict]) -> str:
    if not societes:
        return ""
    compte: dict[str, int] = {}
    for s in societes:
        compte[s["libelle"]] = compte.get(s["libelle"], 0) + 1
    morceaux = []
    for libelle, n in sorted(compte.items(), key=lambda x: (-x[1], x[0])):
        if libelle == "SCI":
            morceaux.append(f"{n} SCI" if n > 1 else "une SCI")
        elif libelle.startswith("holding"):
            morceaux.append(f"{n} holdings" if n > 1 else "une holding")
        else:
            morceaux.append(f"{n} sociétés ({libelle})" if n > 1 else f"une société ({libelle})")
    return morceaux[0] if len(morceaux) == 1 else ", ".join(morceaux[:-1]) + " et " + morceaux[-1]


def _role_sante(p) -> tuple[str, bool]:
    profession = PROFESSIONS_COURTES.get(p["profession"] or "", (p["profession"] or "").lower())
    role, decideur = ROLES_SANTE.get((p["role"] or "").strip().lower(), ("", False))
    texte = f"{profession} {role}".strip() if role else profession
    if p["specialite"] and profession == "médecin":
        texte += f" ({p['specialite'].replace('Spécialiste en ', '').replace('Qualifié en ', '')})"
    return texte, decideur


def personnes_du_cabinet(connexion: sqlite3.Connection, siren: str) -> list[Personne]:
    q = lambda sql: connexion.execute(sql, (siren,)).fetchall()  # noqa: E731
    cabinet = connexion.execute("SELECT source_url FROM cabinets WHERE siren = ?", (siren,)).fetchone()
    url_registre = cabinet["source_url"] if cabinet else None
    par_cle: dict[str, Personne] = {}

    def personne(prenom: str, nom: str) -> Personne:
        cle = cle_personne(nom, prenom)
        if cle not in par_cle:
            par_cle[cle] = Personne(prenom=(prenom or "").split(" ")[0] if " " in (prenom or "") else (prenom or ""),
                                    nom=nom or "")
        return par_cle[cle]

    # 1. Registre officiel : les dirigeants (décideurs)
    for d in q("SELECT * FROM dirigeants WHERE siren = ? AND type = 'personne' AND protege = 0 ORDER BY id"):
        if not d["nom"] or est_role_de_controle(d["qualite"]):
            continue   # commissaire aux comptes, liquidateur… : pas un décideur
        p = personne(d["prenoms"] or "", d["nom"])
        p.roles.append(Info((d["qualite"] or "dirigeant").lower(), d["source"], d["lu_le"], url_registre))
        p.decideur, p.rang = True, max(p.rang, 100)

    # 2. Site du cabinet : les décideurs lus (2 au plus)
    for s in q("SELECT * FROM personnes WHERE siren = ? ORDER BY rang DESC, id"):
        p = personne(s["prenom"], s["nom"])
        if s["titre"]:
            p.roles.append(Info(s["titre"].lower(), SOURCE_SITE, s["lu_le"], s["source_url"]))
        if s["decideur"]:
            p.decideur, p.rang = True, max(p.rang, s["rang"] or 0)

    # 3. Annuaires officiels : Annuaire Santé, avocats (CNB)
    for pro in q("SELECT * FROM professionnels WHERE siren = ? ORDER BY id"):
        p = personne(pro["prenom"] or "", pro["nom"] or "")
        if pro["profession"] == "Avocat":
            p.roles.append(Info("avocat", pro["source"], pro["lu_le"], pro["source_url"]))
            if pro["specialite"]:
                p.details.append(Info(f"spécialités : {pro['specialite'].replace(' ; ', ', ')}",
                                      pro["source"], pro["lu_le"], pro["source_url"]))
            if pro["role"] and "serment" in pro["role"]:
                p.details.append(Info(pro["role"].replace("Avocat, ", ""), pro["source"], pro["lu_le"], pro["source_url"]))
            p.rang = max(p.rang, 60)
        else:
            texte, decideur = _role_sante(pro)
            p.roles.append(Info(texte, pro["source"], pro["lu_le"], pro["source_url"]))
            if pro["specialite"] and not texte.endswith(")"):
                p.details.append(Info(pro["specialite"], pro["source"], pro["lu_le"], pro["source_url"]))
            if decideur:
                p.decideur, p.rang = True, max(p.rang, 90)
            else:
                p.rang = max(p.rang, 20)

    # Liens LinkedIn déjà trouvés (ancienne recherche automatique)
    for l in q("SELECT * FROM liens_linkedin WHERE siren = ? AND url IS NOT NULL"):
        cle = cle_personne(l["nom"], l["prenom"])
        if cle in par_cle:
            par_cle[cle].linkedin = Info(l["url"], l["source"], l["lu_le"], l["url"])

    # Autres sociétés (correspondance sûre)
    for s in q("SELECT * FROM autres_societes WHERE siren_cabinet = ? ORDER BY date_creation"):
        if s["cle_personne"] in par_cle:
            par_cle[s["cle_personne"]].autres_societes.append(dict(s))

    for p in par_cle.values():
        # un rôle « collaborateur » seul n'en fait pas un décideur, même lu sur le site
        if p.decideur and p.roles and all(any(m in r.valeur for m in MOTS_NON_DECIDEURS) for r in p.roles):
            p.decideur = False
        # rôles sans doublon (même texte venant de deux sources : le premier gardé)
        vus, roles = set(), []
        for r in p.roles:
            if normaliser(r.valeur) not in vus:
                vus.add(normaliser(r.valeur))
                roles.append(r)
        p.roles = roles

    return sorted(par_cle.values(), key=lambda p: (not p.decideur, -p.rang, p.nom, p.prenom))
