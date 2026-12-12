"""Étape 6 : spécialités du CGP, cibles proposées, fiche de contexte complète. Sans réseau."""

import asyncio
from pathlib import Path

import httpx
import pytest

from tests.banc_lecture import AUJOURDHUI, _TempsFactice, preparer_base, transport_banc

from app import cgp
from app.base import ouvrir_base
from app.contexte import NON_PUBLIE, fiche, resume_court
from app.lecture.lecture_sites import lire_sites
from app.sites.reseau import TransportPublic
from app.sites.verification import Politesse

PAGES_CGP = Path(__file__).parent / "sites_fictifs" / "cgp"


def transport_cgp(robots=None):
    pages = {f"/{f.stem}" if f.stem != "accueil" else "/": f.read_bytes() for f in PAGES_CGP.iterdir()}

    async def resoudre(*_):
        return ["93.184.215.14"]

    def repondre(requete):
        assert requete.headers["Host"] == "exemple-patrimoine.test"
        if requete.url.path == "/robots.txt":
            if robots:
                return httpx.Response(200, headers={"content-type": "text/plain"}, text=robots)
            return httpx.Response(404)
        if requete.url.path in pages:
            return httpx.Response(200, headers={"content-type": "text/html; charset=utf-8"},
                                  content=pages[requete.url.path])
        return httpx.Response(404)

    return TransportPublic(resoudre=resoudre, interne=httpx.MockTransport(repondre))


def lire(url, robots=None):
    temps = _TempsFactice()
    return asyncio.run(cgp.lire_site_cgp(url, transport=transport_cgp(robots),
                                         politesse=Politesse(horloge=temps.horloge, sommeil=temps.sommeil)))


def test_specialites_du_site_du_cgp():
    lecture = lire("exemple-patrimoine.test")
    assert lecture.statut == "lu" and lecture.url == "https://exemple-patrimoine.test/"
    noms = [s.nom for s in lecture.specialites]
    # « retraite » n'est que dans un témoignage : pas retenue
    assert noms == ["Transmission", "Chefs d'entreprise", "Immobilier", "Professions libérales"]
    transmission = lecture.specialites[0]
    assert transmission.source_url.endswith("/nos-expertises") or "cession" in transmission.extrait
    assert all(s.extrait and s.source_url.startswith("https://exemple-patrimoine.test/") for s in lecture.specialites)


def test_site_du_cgp_interdit_par_robots():
    lecture = lire("https://exemple-patrimoine.test/", robots="User-agent: *\nDisallow: /\n")
    assert lecture.statut == "robots.txt interdit" and lecture.specialites == []


def test_adresse_invalide():
    assert lire("pas une adresse").statut == "adresse invalide"


def test_cibles_proposees():
    cibles = {c.metier: c for c in cgp.cibles_proposees(["Transmission", "Professions libérales"])}
    assert cibles["notaires"].proposee and cibles["notaires"].raisons == ["transmission"]
    assert cibles["experts-comptables"].raisons == ["transmission", "professions libérales"]
    assert cibles["medecins"].proposee and cibles["medecins"].groupe == "Clients à démarcher"
    assert not cibles["agents-immobiliers"].proposee and cibles["agents-immobiliers"].groupe == "Partenaires qui vous envoient des clients"
    assert len(cibles) == 9                                          # toutes affichées, cochées ou non
    ordre = [c.groupe for c in cgp.cibles_proposees(["Transmission"])]
    assert ordre == sorted(ordre, key=lambda g: g != "Partenaires qui vous envoient des clients")  # partenaires d'abord


def test_sans_specialite_proposition_par_defaut():
    proposees = [c.metier for c in cgp.cibles_proposees([]) if c.proposee]
    assert proposees == ["notaires", "experts-comptables"]


def test_chaque_specialite_propose_au_moins_une_cible():
    for nom in cgp.NOMS_SPECIALITES:
        assert cgp.CORRESPONDANCE[nom]
        assert all(m in cgp.LIBELLES_CIBLES for m in cgp.CORRESPONDANCE[nom])


# ---------- Fiche complète : registre + site + OpenStreetMap + LinkedIn ----------

@pytest.fixture
def base_complete(tmp_path):
    connexion = ouvrir_base(tmp_path / "b.sqlite")
    r = preparer_base(connexion)
    temps = _TempsFactice()
    asyncio.run(lire_sites(connexion, r, transport_sites=transport_banc(), aujourdhui=AUJOURDHUI,
                           politesse=Politesse(horloge=temps.horloge, sommeil=temps.sommeil)))
    connexion.execute("INSERT INTO telephones (siren, numero, type, source_url, lu_le, source) VALUES "
                      "('900000601', '03 20 99 99 99', 'fixe', 'https://www.openstreetmap.org/node/7', "
                      "'2026-12-08T10:00:00', 'OpenStreetMap')")
    connexion.execute("INSERT INTO liens_linkedin VALUES ('900000601', 'Claire', 'Dupont', "
                      "'https://fr.linkedin.com/in/claire-dupont-exemple', 'moteur de recherche (Serper)', '2026-12-08')")
    connexion.execute("UPDATE emails SET verification = 'vérifiée', verifie_par = 'Reoon', "
                      "verifie_le = '2026-12-08T11:00:00' WHERE adresse = 'h.martin@etude-alpha.test'")
    connexion.commit()
    yield connexion
    connexion.close()


def test_fiche_complete_avec_sources_et_dates(base_complete):
    f = fiche(base_complete, "900000601", aujourdhui=AUJOURDHUI)
    # Registre
    depuis = f.info("Depuis")
    assert depuis.valeur.startswith("créé le 1er avril 1985") and depuis.source == "banc" and depuis.date
    # Site
    assert f.site.valeur == "https://etude-alpha.test/" and f.site.source == "banc"
    pres = f.info("Présentation (site)")
    assert pres.source == "site du cabinet" and pres.url.endswith("/l-etude") and pres.date
    # Personnes : décideurs du site, dirigeants du registre
    assert [d.valeur for d in f.decideurs] == ["Claire Dupont", "Hugo Martin"]
    assert "confirmé par le registre" in f.decideurs[0].detail
    assert f.dirigeants[0].valeur == "Claire Dupont" and f.dirigeants[0].detail == "Gérant"
    # Téléphones : site d'abord, OpenStreetMap ensuite, chacun avec sa source
    assert [(t.valeur, t.source) for t in f.telephones] == [
        ("03 20 11 22 33", "site du cabinet"), ("03 20 99 99 99", "OpenStreetMap")]
    # E-mails : fiabilité affichée, adresse déduite sans page source
    emails = {e.valeur: e for e in f.emails}
    assert emails["h.martin@etude-alpha.test"].detail.startswith("vérifiée")
    assert "vérifiée par Reoon le 2026-12-08" in emails["h.martin@etude-alpha.test"].source
    assert emails["accueil@etude-alpha.test"].detail == "générale"
    assert emails["c.dupont@etude-alpha.test"].url.startswith("https://etude-alpha.test/")
    # LinkedIn : seulement l'adresse
    assert [(l.valeur, l.detail) for l in f.linkedin] == [
        ("https://fr.linkedin.com/in/claire-dupont-exemple", "Claire Dupont")]
    # Signaux avec extrait et page
    assert {s.valeur for s in f.signaux} >= {"succession", "donation"}
    assert all(s.url and s.date for s in f.signaux if s.source == "site du cabinet")
    # Chaque information publiée a une source et une date ; les autres n'en ont pas
    for info in f.infos:
        assert bool(info.source and info.date) == info.publiee, info


def test_fiche_d_un_site_protege(base_complete):
    f = fiche(base_complete, "900000607", aujourdhui=AUJOURDHUI)
    assert "site protégé" in f.site.valeur
    assert f.valeur("Présentation (site)") == NON_PUBLIE and f.decideurs == [] and f.emails == []


def test_resume_court(base_complete):
    f = fiche(base_complete, "900000601", aujourdhui=AUJOURDHUI)
    assert resume_court(f) == "créé en 1985 · effectif non publié"
