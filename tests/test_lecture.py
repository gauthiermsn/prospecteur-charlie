"""Étape 4 : lecture des sites, sans réseau (banc de 8 sites fictifs + cas unitaires)."""

import asyncio
from datetime import date

import httpx
import pytest

from tests.banc_lecture import BANC, AUJOURDHUI, executer, preparer_base, transport_banc, _TempsFactice

from app.base import ouvrir_base
from app.contexte import NON_PUBLIE, fiche
from app.lecture import coordonnees as C
from app.lecture.analyse import PRESENTATION_MAX, analyser, couper, presentation
from app.lecture.lecture_sites import INTERDIT, lire_sites, lire_un_site
from app.lecture.personnes import (decouper_nom, depuis_les_phrases, est_un_titre, liens_du_menu, rang,
                                   trouver_personnes)
from app.sites.reseau import TransportPublic, client_sites
from app.sites.verification import Politesse


@pytest.fixture(scope="module")
def banc():
    resultats, bilan, connexion = executer()
    yield resultats, bilan, connexion
    connexion.close()


# ---------- Le banc : tout doit être juste ----------

@pytest.mark.parametrize("site", [c["site"] for c in BANC])
def test_banc_site_entierement_juste(banc, site):
    resultat = next(r for r in banc[0] if r.site == site)
    assert resultat.erreurs == [], resultat.erreurs
    assert resultat.justes == resultat.total


def test_banc_bilan_et_politesse(banc):
    _, bilan, connexion = banc
    assert bilan.categories["avocat"].proteges == 1          # site protégé : jamais contourné
    assert bilan.categories["notaire"].siren_confirme == 1
    # 6 pages au plus par cabinet ; l'article, le PDF et le lien vers notaires.fr ne sont pas suivis
    pages = [r[0] for r in connexion.execute("SELECT COUNT(*) FROM pages_lues GROUP BY siren")]
    assert max(pages) <= 6
    urls = {r[0] for r in connexion.execute("SELECT url FROM pages_lues")}
    assert not any("actualites" in u or u.endswith(".pdf") or "notaires.fr" in u for u in urls)
    assert bilan.attente_politesse >= 5  # 1 à 2 s entre deux pages d'un même site
    for table in ("personnes", "telephones", "signaux", "specialites", "pages_lues"):
        assert connexion.execute(f"SELECT COUNT(*) FROM {table} WHERE lu_le IS NULL").fetchone()[0] == 0
    assert connexion.execute("SELECT COUNT(*) FROM personnes WHERE source_url = ''").fetchone()[0] == 0


def test_minimisation_seuls_les_decideurs_sont_gardes(banc):
    connexion = banc[2]
    noms = {r[0] for r in connexion.execute("SELECT nom FROM personnes")}
    assert "Leroy" not in noms and "Petit" not in noms and "Roux" not in noms and "Benali" not in noms
    adresses = {r[0] for r in connexion.execute("SELECT adresse FROM emails")}
    assert "s.leroy@etude-alpha.test" not in adresses and "k.benali@ingenierie-zeta.test" not in adresses
    # Ni le client du témoignage, ni le nom caché dans un script, ni l'associé honoraire
    assert not noms & {"Roy", "Dubois", "Martin Claire", "Durand"} and "Dupont" in noms
    assert connexion.execute("SELECT COUNT(*) FROM personnes WHERE prenom = 'Jean'").fetchone()[0] == 0


def test_fiche_de_contexte_avec_le_site(banc):
    connexion = banc[2]
    f = fiche(connexion, "900000601")
    assert f.valeur("Présentation (site)").startswith("« L'office notarial Alpha")
    assert "succession" in f.valeur("Spécialités (site)")
    assert f.valeur("Équipe (site)") == "12 (« Notre équipe de 12 collaborateurs vous reçoit sur rendez-vous. »)"
    assert ("Présentation", "https://etude-alpha.test/l-etude") in f.sources_site
    protege = fiche(connexion, "900000607")
    assert protege.valeur("Présentation (site)") == protege.valeur("Équipe (site)") == NON_PUBLIE


def test_relance_ne_relit_rien(tmp_path):
    connexion = ouvrir_base(tmp_path / "b.sqlite")
    r = preparer_base(connexion)
    temps = _TempsFactice()
    politesse = Politesse(horloge=temps.horloge, sommeil=temps.sommeil)
    asyncio.run(lire_sites(connexion, r, transport_sites=transport_banc(), politesse=politesse, aujourdhui=AUJOURDHUI))
    appels = []

    def compter(requete):
        appels.append(requete)
        return httpx.Response(500)

    async def resoudre(*_):
        return ["93.184.215.14"]

    bilan = asyncio.run(lire_sites(connexion, r, politesse=politesse,
                                   transport_sites=TransportPublic(resoudre=resoudre, interne=httpx.MockTransport(compter))))
    assert bilan.deja_lus == len(BANC) and appels == []
    connexion.close()


def test_inconnu_reclasse_par_son_site(tmp_path):
    connexion = ouvrir_base(tmp_path / "b.sqlite")
    r = preparer_base(connexion)
    connexion.execute("UPDATE cabinets SET categorie = 'inconnu' WHERE siren = '900000601'")
    connexion.commit()
    temps = _TempsFactice()
    bilan = asyncio.run(lire_sites(connexion, r, transport_sites=transport_banc(), aujourdhui=AUJOURDHUI,
                                   politesse=Politesse(horloge=temps.horloge, sommeil=temps.sommeil)))
    categorie, raison = connexion.execute(
        "SELECT categorie, raison_categorie FROM cabinets WHERE siren = '900000601'").fetchone()
    assert categorie == "notaire" and raison.startswith("confirmé par son site")
    assert bilan.categories["inconnu"].reclasses == 1
    connexion.close()


def test_robots_interdit_tout_le_site():
    pages = {("ferme.test", "/robots.txt"): httpx.Response(200, headers={"content-type": "text/plain"},
                                                            text="User-agent: *\nDisallow: /\n")}
    vues = []

    def repondre(requete):
        vues.append(requete.url.path)
        return pages.get((requete.headers["Host"], requete.url.path), httpx.Response(200, text="<p>page</p>"))

    async def resoudre(*_):
        return ["93.184.215.14"]

    async def lire():
        temps = _TempsFactice()
        async with client_sites("test", TransportPublic(resoudre=resoudre, interne=httpx.MockTransport(repondre))) as client:
            return await lire_un_site(client, Politesse(horloge=temps.horloge, sommeil=temps.sommeil),
                                      "https://ferme.test/")

    statut, lues, _ = asyncio.run(lire())
    assert statut == INTERDIT and lues == [] and vues == ["/robots.txt"]


# ---------- Noms et titres (cas repris des tests français de Sellbird, adaptés) ----------

@pytest.mark.parametrize("texte, attendu", [
    ("Hélène Côté", ("Hélène", "Côté")),
    ("Jean-François Bélanger", ("Jean-François", "Bélanger")),
    ("Julie Dubé-Lavoie", ("Julie", "Dubé-Lavoie")),
    ("Me Claire DUPONT", ("Claire", "Dupont")),
    ("Maître Sarah LAMBERT", ("Sarah", "Lambert")),
    ("Dr Inès Morel", ("Inès", "Morel")),
    ("Docteur Paul HENRY", ("Paul", "Henry")),
    ("Mme Annie Pelletier", ("Annie", "Pelletier")),
    ("Claire DUPONT-MARTIN", ("Claire", "Dupont-Martin")),
    ("Anne de la Tour", ("Anne", "de la Tour")),
])
def test_noms_francais(texte, attendu):
    assert decouper_nom(texte) == attendu


@pytest.mark.parametrize("texte", ["Notre Équipe", "Nous Joindre", "Mentions Légales", "Office Notarial",
                                   "Droit Immobilier", "Prendre Rendez-vous", "Le Cabinet", "Étude Notariale Alpha",
                                   "Paul DURAND Notaire", "CLAIRE DUPONT"])
def test_rubriques_qui_ne_sont_pas_des_personnes(texte):
    assert decouper_nom(texte) is None


def test_rang_des_titres():
    assert rang("Pharmacien titulaire") == rang("Gérante") == rang("Présidente") == 100
    assert rang("Notaire associée") > rang("Chirurgien-dentiste") > rang("Directeur technique") > rang("Clerc principal")
    assert rang("Avocat collaborateur") == rang("Pharmacienne adjointe") == rang("Associé aux ventes") == 10
    assert rang("Notaire honoraire") == rang("Ancien associé") == rang("Fondateur (1960-1998)") == -1
    assert est_un_titre("Avocate associée") and not est_un_titre("Nous accompagnons les familles depuis 1985.")


@pytest.mark.parametrize("html, attendu", [
    ("<p>Fondée en 1987 par Me Gérald LEFEBVRE, l'étude dessert la métropole.</p>", ("Gérald Lefebvre", "Fondateur")),
    ("<p>Le cabinet est dirigé par Maître Annie Pelletier depuis 2010.</p>", ("Annie Pelletier", "Dirigeant")),
    ("<p>Me Luc Fortier, notaire associé, vous reçoit.</p>", ("Luc Fortier", "Notaire associé")),
    ("<p>Votre pharmacien titulaire, Luc Bernard, vous conseille.</p>", ("Luc Bernard", "Pharmacien titulaire")),
])
def test_phrases_francaises(html, attendu):
    assert [(p.nom_complet, p.titre) for p in depuis_les_phrases(html, "https://x.test/")] == [attendu]


def test_quelqu_un_d_ailleurs_ou_parti():
    assert depuis_les_phrases("<p>Marie Gagné, gérante de Quillnest, recommande l'étude.</p>",
                              "https://alpha.test/", "alpha.test", "Office Alpha") == []
    html = ("<div><h3>Hélène Côté</h3><p>Notaire associée</p></div>"
            "<div><h3>Gérald Lefebvre</h3><p>Notaire associé</p></div><p>Gérald Lefebvre est décédé en 2019.</p>")
    assert [p.nom_complet for p in trouver_personnes([("https://alpha.test/", html)])] == ["Hélène Côté"]


def test_liens_du_menu_francais():
    nav = ('<a href="/l-etude">L\'étude</a><a href="/notre-equipe">Notre équipe</a><a href="/contact">Contact</a>'
           '<a href="/mentions-legales">Mentions légales</a><a href="/recrutement">Recrutement</a>'
           '<a href="/actualites/2025/01/x">Actu</a><a href="/doc.pdf">PDF</a><a href="https://autre.test/equipe">x</a>'
           '<a href="/%C3%A9quipe-medicale">Équipe</a>')
    liens = liens_du_menu(nav, "https://alpha.test/")
    assert liens == ["https://alpha.test/l-etude", "https://alpha.test/notre-equipe",
                     "https://alpha.test/mentions-legales", "https://alpha.test/contact",
                     "https://alpha.test/recrutement"]


# ---------- Coordonnées ----------

def test_emails_masques():
    cle = 0x42
    cf = f"{cle:02x}" + "".join(f"{ord(c) ^ cle:02x}" for c in "a.b@cab.test")
    html = (f'<span data-cfemail="{cf}"></span> <a href="mailto:Contact@Cab.test">x</a> '
            'dupont [at] cab [point] test <a class="mail" data-user="m.durand" data-domain="cab.test">@</a> '
            '<img src="logo@2x.png"> exemple@example.com')
    assert sorted(C.emails_de_la_page(html)) == ["a.b@cab.test", "contact@cab.test", "dupont@cab.test", "m.durand@cab.test"]


def test_telephones():
    html = ('<a href="tel:+33320112233">appeler</a> 03.20.44.55.66 · +33 (0)6 12 34 56 78 · '
            'Fax : 03 20 11 22 34 · 0800 123 456 · SIRET 900 000 601 00018')
    assert C.telephones_de_la_page(html) == ["03 20 11 22 33", "03 20 44 55 66", "06 12 34 56 78"]
    assert (C.type_de_numero("06 12 34 56 78"), C.type_de_numero("03 20 11 22 33"),
            C.type_de_numero("08 00 12 34 56")) == (C.MOBILE, C.FIXE, C.SPECIAL)


def test_emails_devines_seulement_si_le_format_est_visible(monkeypatch):
    # webmail.test joue le rôle d'une messagerie grand public (données fictives uniquement)
    monkeypatch.setattr(C, "MESSAGERIES_PUBLIQUES", C.MESSAGERIES_PUBLIQUES | {"webmail.test"})
    personnes = [("Claire", "Dupont"), ("Hugo", "Martin")]
    avec_format = C.classer_emails([("c.dupont@alpha.test", "u1"), ("accueil@alpha.test", "u2")], personnes, personnes)
    assert {(e.adresse, e.statut) for e in avec_format} == {
        ("c.dupont@alpha.test", C.PUBLIEE), ("accueil@alpha.test", C.GENERALE), ("h.martin@alpha.test", C.DEVINEE)}
    devinee = next(e for e in avec_format if e.statut == C.DEVINEE)
    assert "c.dupont@alpha.test" in devinee.raison
    # Seulement une adresse générale : rien de deviné
    assert {e.statut for e in C.classer_emails([("contact@alpha.test", "u")], personnes, personnes)} == {C.GENERALE}
    # Format vu sur une messagerie grand public : rien de deviné non plus
    webmail = C.classer_emails([("claire.dupont@webmail.test", "u")], personnes, personnes)
    assert [e.statut for e in webmail] == [C.PUBLIEE]
    assert C.est_generale("cabinet.delta@webmail.test") and C.est_generale("secretariat@x.test")
    assert not C.est_generale("c.dupont@x.test")


# ---------- Présentation et signaux ----------

def test_presentation_300_caracteres_avec_sa_page():
    long = "Le cabinet accompagne les entreprises. " * 20
    texte, url = presentation([("https://x.test/", "<p>court</p>"), ("https://x.test/le-cabinet", f"<p>{long}</p>")])
    assert url == "https://x.test/le-cabinet" and len(texte) <= PRESENTATION_MAX and texte.endswith("…")
    assert couper("mot " * 100, 20) == "mot mot mot mot mot…"


def test_installation_recente_par_le_registre():
    lecture = analyser([("https://x.test/", "<p>Cabinet de médecine générale.</p>")], siren="900000999",
                       nom="DR X", categorie="médecin", domaine="x.test", date_creation="2024-05-01",
                       aujourdhui=date(2026, 12, 8))
    assert [(s.signal, s.source) for s in lecture.signaux] == [("installation récente", "registre")]
    ancien = analyser([("https://x.test/", "<p>Cabinet.</p>")], siren="900000999", nom="DR X", categorie="médecin",
                      domaine="x.test", date_creation="1990-05-01", aujourdhui=date(2026, 12, 8))
    assert ancien.signaux == []
