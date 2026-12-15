"""Site d'un entrepreneur individuel (cas réel de Toulouse, 15/12/2026, en données fictives).

Un avocat « MICHEL DIDIER-BALESTIER » (EI) a son site sur didier-balestier.fr, mais l'outil
n'essayait que michel-didier-balestier.fr… Ici : « PAUL TESTARD-VERNOUILLAC », avocat, site
testard-vernouillac.fr (« 12 place Verniguel », sans SIREN ; le registre écrit « 12 PL VERNIGUEL »). Même famille :
- JEAN TESTARD-VERNOUILLAC, médecin à une autre adresse : JAMAIS rattaché à ce site ;
- EMMA TESTARD-VERNOUILLAC, avocate, même rue : rattachée ;
- CLAIRE TESTARD-VERNOUILLAC, avocate, autre rue : pas rattachée.
Et : une nouvelle recherche réessaie les « non trouvé » des anciennes règles, sans toucher
aux trouvés, aux douteux, au suivi ni aux notes.
"""

import asyncio
from datetime import datetime

import httpx

from app.base import ouvrir_base
from app.registre.client import Rythme
from app.sites import domaines
from app.sites.recherche_sites import NON_TROUVE, REGLES_SITES, chercher_sites
from app.sites.reseau import TransportPublic
from app.sites.verification import Politesse
from tests.test_lot_a import APIVide
from tests.test_sites import FauxTemps, ajouter, creer_recherche

SITE = "testard-vernouillac.fr"
PAGE = ("<html><head><title>Maître Testard-Vernouillac, avocat</title></head><body>"
        "<h1>Cabinet Testard-Vernouillac</h1><p>Avocats au barreau d'Exempleville.</p>"
        "<p>12 place Verniguel, 99000 Exempleville</p>"
        "<p>contact@testard-vernouillac.fr — 05 00 00 00 12</p></body></html>")

FAMILLE = {   # siren : (prénom, catégorie, adresse)
    "900000901": ("PAUL", "avocat", "12 PL VERNIGUEL 99000 EXEMPLEVILLE"),
    "900000902": ("JEAN", "médecin", "40 RUE HENRI IMAGINAIRE 99000 EXEMPLEVILLE"),
    "900000903": ("EMMA", "avocat", "12 PL VERNIGUEL 99000 EXEMPLEVILLE"),
    "900000904": ("CLAIRE", "avocat", "3 AVENUE DU FAUX PLATANE 99000 EXEMPLEVILLE"),
}


def _base(tmp_path, sirens=FAMILLE):
    connexion = ouvrir_base(tmp_path / "b.sqlite")
    r = creer_recherche(connexion)
    maintenant = datetime.now().isoformat()
    for rang, siren in enumerate(sirens, 1):
        prenom, categorie, adresse = FAMILLE[siren]
        ajouter(connexion, r, siren, f"{prenom} TESTARD-VERNOUILLAC", categorie, 50.01,
                nature="1000", dirigeant=False)
        connexion.execute("UPDATE etablissements SET adresse = ? WHERE siren = ?", (adresse, siren))
        connexion.execute("INSERT INTO dirigeants (siren, type, nom, prenoms, qualite, source, lu_le) "
                          "VALUES (?, 'personne', 'TESTARD-VERNOUILLAC', ?, NULL, 'test', ?)",
                          (siren, prenom, maintenant))
        connexion.execute("INSERT INTO selections VALUES (?, ?, ?, 'test', ?)", (r, siren, rang, maintenant))
    connexion.commit()
    return connexion, r


def _lancer(connexion, r, demandes=None):
    async def resoudre(hote, port, delai):
        if hote in (SITE, "www." + SITE):
            return ["93.184.216.34"]
        raise OSError("nom inconnu")

    def repondre(requete):
        if demandes is not None:
            demandes.append(requete.headers["Host"])
        if requete.headers["Host"] == SITE and requete.url.path == "/":
            return httpx.Response(200, headers={"content-type": "text/html"}, text=PAGE)
        return httpx.Response(404)

    temps, temps_pages = FauxTemps(), FauxTemps()
    return asyncio.run(chercher_sites(
        connexion, r, cle_serper=None, transport_api=httpx.MockTransport(APIVide()),
        transport_sites=TransportPublic(resoudre=resoudre, interne=httpx.MockTransport(repondre)),
        politesse=Politesse(horloge=temps_pages.horloge, sommeil=temps_pages.sommeil),
        rythme=Rythme(5, horloge=temps.horloge, sommeil=temps.sommeil), sommeil=temps.sommeil))


def _site(connexion, siren):
    ligne = connexion.execute("SELECT statut, url, raison, regles FROM sites WHERE siren = ?", (siren,)).fetchone()
    return dict(ligne) if ligne else None


def test_nom_de_famille_seul_en_premier_pour_un_entrepreneur_individuel():
    essais = domaines.candidats("PAUL TESTARD-VERNOUILLAC", "avocat", ["Exempleville"],
                                dirigeants=[("TESTARD-VERNOUILLAC", "PAUL")], entrepreneur_individuel=True)
    assert essais[0] == "https://testard-vernouillac.fr/"
    assert "https://maitre-testard-vernouillac.fr/" in essais
    assert "https://testard-vernouillac-avocat.fr/" in essais
    assert len(essais) <= domaines.MAX_CANDIDATS
    # Société (pas une EI) : rien ne change
    societe = domaines.candidats("PAUL TESTARD-VERNOUILLAC", "avocat", ["Exempleville"],
                                 dirigeants=[("TESTARD-VERNOUILLAC", "PAUL")])
    assert societe[0] == "https://paul-testard-vernouillac.fr/"
    # Nom très répandu : aucun domaine
    assert domaines.candidats("JEAN MARTIN", "avocat", dirigeants=[("MARTIN", "JEAN")],
                              entrepreneur_individuel=True) == []


def test_site_trouve_pour_l_avocat_et_la_meme_rue_seulement(tmp_path):
    connexion, r = _base(tmp_path)
    _lancer(connexion, r)
    paul = _site(connexion, "900000901")
    assert paul["statut"] == "trouvé" and paul["url"] == f"https://{SITE}/"
    assert "rue" in paul["raison"]
    assert _site(connexion, "900000903")["statut"] == "trouvé"          # Emma : même rue
    jean = _site(connexion, "900000902")                                  # médecin, autre adresse
    assert jean["statut"] == NON_TROUVE and jean["url"] is None
    assert _site(connexion, "900000904")["statut"] == NON_TROUVE         # Claire : autre rue


def test_non_trouve_des_anciennes_regles_reessaye_sans_toucher_au_reste(tmp_path):
    connexion, r = _base(tmp_path, ["900000901", "900000902", "900000903", "900000904"])
    ancien = "2026-12-09T09:13:28"
    lignes = [   # (siren, statut, url, regles)
        ("900000901", NON_TROUVE, None, None),                        # anciennes règles : réessayé
        ("900000902", NON_TROUVE, None, REGLES_SITES),                # règles actuelles : pas réessayé
        ("900000903", "douteux", "https://autre.test/", None),        # douteux : jamais touché
        ("900000904", "trouvé", "https://claire.test/", None),        # trouvé : jamais touché
    ]
    for siren, statut, url, regles in lignes:
        connexion.execute("INSERT INTO sites (siren, statut, url, domaine, source, raison, lu_le, regles) "
                          "VALUES (?, ?, ?, NULL, NULL, 'ancien', ?, ?)", (siren, statut, url, ancien, regles))
    connexion.execute("INSERT INTO suivi VALUES ('900000901', 'Contacté', NULL, ?)", (ancien,))
    connexion.execute("INSERT INTO notes (siren, texte, cree_le) VALUES ('900000901', 'Rappeler lundi', ?)",
                      (ancien,))
    connexion.commit()

    demandes = []
    bilan = _lancer(connexion, r, demandes)
    paul = _site(connexion, "900000901")
    assert paul["statut"] == "trouvé" and paul["regles"] == REGLES_SITES
    assert _site(connexion, "900000902")["raison"] == "ancien"
    assert _site(connexion, "900000903") == {"statut": "douteux", "url": "https://autre.test/",
                                             "raison": "ancien", "regles": None}
    assert _site(connexion, "900000904")["url"] == "https://claire.test/"
    assert bilan.deja_traites == 3
    assert tuple(connexion.execute("SELECT statut, modifie_le FROM suivi WHERE siren = '900000901'").fetchone()) \
        == ("Contacté", ancien)
    assert connexion.execute("SELECT texte FROM notes WHERE siren = '900000901'").fetchone()[0] == "Rappeler lundi"

    # Deuxième passage : plus rien à réessayer, aucune requête
    demandes.clear()
    _lancer(connexion, r, demandes)
    assert demandes == []


def test_voie_abregee_du_registre_reconnue():
    """« 11 PL ESQUIROL » (registre) = « 11 place Esquirol » (site) : l'abréviation n'était pas lue."""
    from app.sites.preuve import Identite, chercher_preuve
    idt = Identite(siren="900000901", nom="PAUL TESTARD-VERNOUILLAC", categorie="avocat",
                   adresses=("12 PL VERNIGUEL 99000 EXEMPLEVILLE",), communes=("EXEMPLEVILLE",))
    assert chercher_preuve(idt, [("https://x.test/", PAGE)], exigeant=True).startswith("nom (testard, vernouillac) et rue")
    idt.adresses = ("4 AV VERNIGUEL 99000 EXEMPLEVILLE",)   # autre type de voie : pas la même adresse
    assert chercher_preuve(idt, [("https://x.test/", PAGE)], exigeant=True) is None
