"""Sources gratuites (11/12/2026) : devinette de domaine élargie, domaines inexistants jamais ouverts,
OpenStreetMap en rectangle avec instances de secours. Données fictives, sans réseau."""

import asyncio

import httpx

from app.base import ouvrir_base
from app.registre.client import Rythme
from app.registre.recherche import _noms_commerciaux
from app.selection import selectionner
from app.sites import domaines
from app.sites.recherche_sites import chercher_sites
from app.sites.reseau import TransportPublic
from app.sites.verification import Politesse
from tests.test_lot_a import APIVide
from tests.test_sites import FauxTemps, ajouter, creer_recherche


def test_enseigne_nom_commercial_et_dirigeants():
    liste = domaines.candidats("SELARL ZORBALEX", "avocat", ("TOULOUSE",), autres_noms=["Quintavo Conseil"],
                               dirigeants=[("ZORBALEX", "Paul Jean"), ("MARTIN", "Jean")])
    assert liste[:4] == ["https://zorbalex.fr/", "https://zorbalex-avocats.fr/", "https://cabinet-zorbalex.fr/",
                         "https://zorbalex-avocat.fr/"]
    assert "https://quintavo.fr/" in liste[:6]                      # l'enseigne passe tôt
    assert "https://zorbalex-avocats.com/" in liste and "https://zorbalex.avocat.fr/" in liste
    assert len(liste) <= domaines.MAX_CANDIDATS
    # dirigeant au nom distinctif : oui ; au nom très répandu (MARTIN) : jamais (homonymes)
    plus = domaines.candidats("SELARL QX", "avocat", dirigeants=[("ZORBALEX", "Paul"), ("MARTIN", "Jean")])
    assert "https://maitre-zorbalex.fr/" in plus and "https://paul-zorbalex-avocat.fr/" in plus
    assert not any("martin" in u for u in plus)
    # pas de dirigeant pour les agences immobilières
    assert not any("maitre" in u for u in domaines.candidats("AGENCE QUINTAVO", "agent immobilier",
                                                                 dirigeants=[("ZORBALEX", "Paul")]))


def test_noms_commerciaux_du_registre():
    etab = {"liste_enseignes": ["QUINTAVO", "Quintavo"], "nom_commercial": "Zorbalex Conseil"}
    siege = {"liste_enseignes": None, "nom_commercial": "ZORBALEX CONSEIL"}
    assert _noms_commerciaux(etab, siege) == [("enseigne", "QUINTAVO"), ("nom commercial", "Zorbalex Conseil")]
    assert _noms_commerciaux(None, {}) == []


def test_domaine_inexistant_jamais_ouvert(tmp_path):
    """Seul etude-durandal.fr existe (DNS) : aucune requête web vers les autres domaines devinés."""
    connexion = ouvrir_base(tmp_path / "b.sqlite")
    r = creer_recherche(connexion)
    ajouter(connexion, r, "900000703", "SCP DURANDAL", "notaire", 50.05)
    selectionner(connexion, r, ["notaires"])
    demandes = []

    async def resoudre(hote, port, delai):
        if hote in ("etude-durandal.fr", "www.etude-durandal.fr"):
            return ["93.184.216.34"]
        raise OSError("nom inconnu")

    def repondre(requete):
        demandes.append(requete.headers["Host"])
        if requete.url.path == "/":
            return httpx.Response(200, headers={"content-type": "text/html"},
                                  text="<html><body>Étude Durandal, notaires — RCS 900 000 703</body></html>")
        return httpx.Response(404)

    temps, temps_pages = FauxTemps(), FauxTemps()
    bilan = asyncio.run(chercher_sites(
        connexion, r, cle_serper=None, transport_api=httpx.MockTransport(APIVide()),
        transport_sites=TransportPublic(resoudre=resoudre, interne=httpx.MockTransport(repondre)),
        politesse=Politesse(horloge=temps_pages.horloge, sommeil=temps_pages.sommeil),
        rythme=Rythme(5, horloge=temps.horloge, sommeil=temps.sommeil), sommeil=temps.sommeil))
    site = connexion.execute("SELECT statut, url FROM sites WHERE siren = '900000703'").fetchone()
    assert tuple(site) == ("trouvé", "https://etude-durandal.fr/")
    assert set(demandes) == {"etude-durandal.fr"}
    assert bilan is not None


def test_osm_instances_de_secours_dans_l_ordre():
    """overpass-api.de saturé puis instance de secours qui calcule trop longtemps : la 3e répond."""
    from app.sites import osm
    assert osm.MIROIRS == ("https://overpass-api.de/api/interpreter", "https://ovp.dresel.systems/api/interpreter",
                           "https://overpass.private.coffee/api/interpreter")
    appels = []
    lieu = {"type": "node", "id": 1, "lat": 50.0, "lon": 3.0,
            "tags": {"name": "Étude Zorbalex", "office": "notary", "phone": "+33 3 20 00 00 01"}}

    def repondre(requete):
        appels.append(requete.url.host)
        if requete.url.host == "overpass-api.de":
            return httpx.Response(504)
        if requete.url.host == "ovp.dresel.systems":
            return httpx.Response(200, json={"elements": [], "remark": "runtime error: Query timed out"})
        return httpx.Response(200, json={"elements": [lieu]})

    temps = FauxTemps()

    async def lire():
        async with httpx.AsyncClient(transport=httpx.MockTransport(repondre)) as client:
            return await osm.lieux_de_la_zone(client, 50.0, 3.0, 10, temps.sommeil)
    lieux = asyncio.run(lire())
    assert appels == ["overpass-api.de", "ovp.dresel.systems", "overpass.private.coffee"]
    assert [l.nom for l in lieux] == ["Étude Zorbalex"] and lieux[0].telephone == "03 20 00 00 01"
