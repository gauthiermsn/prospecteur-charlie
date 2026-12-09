"""Étape 5 : vérification des e-mails par Reoon, avec des réponses fictives. Sans réseau."""

import asyncio
import logging

import httpx
import pytest

from tests.banc_lecture import AUJOURDHUI, _TempsFactice, preparer_base, transport_banc

from app import cles
from app.base import ouvrir_base
from app.emails import reoon
from app.emails.verification import fiabilite, verifier_emails
from app.lecture.lecture_sites import lire_sites
from app.registre.client import Rythme
from app.sites.verification import Politesse

CLE = "cle-reoon-de-test-123456"

REPONSES = {
    "h.martin@etude-alpha.test": {"status": "safe", "is_catch_all": False},
    "c.dupont@etude-alpha.test": {"status": "invalid"},
    "accueil@etude-alpha.test": {"status": "role_account", "is_deliverable": True},
    "s.lambert@avocats-beta.test": {"status": "catch_all", "is_catch_all": True},
    "contact@avocats-beta.test": {"status": "invalid"},
    "j.faure@ingenierie-zeta.test": {"status": "unknown"},
}


class FauxReoon:
    def __init__(self, statut_http=200, corps=None):
        self.adresses, self.statut_http, self.corps = [], statut_http, corps

    def __call__(self, requete):
        assert requete.url.host == "emailverifier.reoon.com"
        assert requete.url.params["key"] == CLE and requete.url.params["mode"] == "power"
        adresse = requete.url.params["email"]
        self.adresses.append(adresse)
        if self.statut_http != 200 or self.corps is not None:
            return httpx.Response(self.statut_http, json=self.corps or {})
        return httpx.Response(200, json=REPONSES.get(adresse, {"status": "safe"}))


@pytest.fixture
def base_lue(tmp_path):
    """Le banc de l'étape 4 lu : des adresses publiées, générales et déduites en base."""
    connexion = ouvrir_base(tmp_path / "b.sqlite")
    r = preparer_base(connexion)
    temps = _TempsFactice()
    asyncio.run(lire_sites(connexion, r, transport_sites=transport_banc(), aujourdhui=AUJOURDHUI,
                           politesse=Politesse(horloge=temps.horloge, sommeil=temps.sommeil)))
    yield connexion, r
    connexion.close()


def lancer(connexion, r, api, cle=CLE, **options):
    temps = _TempsFactice()
    return asyncio.run(verifier_emails(connexion, r, cle=cle, transport_api=httpx.MockTransport(api),
                                       rythme=Rythme(2, horloge=temps.horloge, sommeil=temps.sommeil), **options))


def test_traduction_des_verdicts():
    assert reoon.traduire({"status": "safe"}).resultat == reoon.VERIFIEE
    assert reoon.traduire({"status": "valid", "is_catch_all": True}).resultat == reoon.RISQUEE
    assert reoon.traduire({"status": "catch_all"}).resultat == reoon.RISQUEE
    for s in ("invalid", "disabled", "disposable", "spamtrap"):
        assert reoon.traduire({"status": s}).resultat == reoon.INVALIDE
    assert reoon.traduire({"status": "role_account", "is_deliverable": True}).resultat == reoon.VERIFIEE
    assert reoon.traduire({"status": "role_account"}).resultat == reoon.NON_CONCLUANTE
    assert reoon.traduire({"status": "inbox_full"}).resultat == reoon.NON_CONCLUANTE
    assert reoon.traduire({}).resultat == reoon.NON_CONCLUANTE


def test_verification_complete(base_lue):
    connexion, r = base_lue
    api = FauxReoon()
    bilan = lancer(connexion, r, api)
    total = connexion.execute("SELECT COUNT(*) FROM emails WHERE statut != 'générale'").fetchone()[0]
    assert bilan.verifiees == total == len(api.adresses)
    assert not any(a.startswith(("contact@", "accueil@")) for a in api.adresses)   # pas les générales
    assert api.adresses[0] == "h.martin@etude-alpha.test"          # la déduite d'abord
    lignes = {e["adresse"]: dict(e) for e in connexion.execute("SELECT * FROM emails")}
    assert lignes["h.martin@etude-alpha.test"]["verification"] == reoon.VERIFIEE
    assert lignes["s.lambert@avocats-beta.test"]["verification"] == reoon.RISQUEE
    assert lignes["c.dupont@etude-alpha.test"]["verification"] == reoon.INVALIDE
    assert lignes["contact@avocats-beta.test"]["verification"] is None
    assert lignes["j.faure@ingenierie-zeta.test"]["verification"] == reoon.NON_CONCLUANTE
    assert all(l["verifie_le"] and l["verifie_par"] == "Reoon" for l in lignes.values() if l["verification"])
    assert connexion.execute("SELECT SUM(verifications) FROM utilisation_reoon").fetchone()[0] == total
    # La clé n'est jamais écrite en base
    for table in ("emails", "utilisation_reoon", "sites", "lectures"):
        for ligne in connexion.execute(f"SELECT * FROM {table}"):
            assert CLE not in " ".join(str(v) for v in ligne)
    # Relance : rien n'est revérifié
    api2 = FauxReoon()
    bilan2 = lancer(connexion, r, api2)
    assert api2.adresses == [] and bilan2.deja_verifiees == total


def test_sans_cle_rien_n_est_envoye(base_lue):
    connexion, r = base_lue
    api = FauxReoon()
    bilan = lancer(connexion, r, api, cle=None)
    assert bilan.sans_cle and api.adresses == [] and bilan.a_verifier > 0
    assert connexion.execute("SELECT COUNT(*) FROM emails WHERE verification IS NOT NULL").fetchone()[0] == 0


@pytest.mark.parametrize("statut, corps, message", [
    (401, None, "clé Reoon est refusée"),
    (402, None, "Plus de crédits"),
    (200, {"status": "error", "reason": "Not enough credits remaining"}, "Plus de crédits"),
])
def test_arret_propre(base_lue, statut, corps, message):
    connexion, r = base_lue
    api = FauxReoon(statut, corps)
    bilan = lancer(connexion, r, api)
    assert bilan.verifiees == 0 and any(message in a for a in bilan.avertissements)
    assert len(api.adresses) <= 4                                   # pas d'acharnement
    assert all(CLE not in a for a in bilan.avertissements)
    assert connexion.execute("SELECT COUNT(*) FROM emails WHERE verification IS NOT NULL").fetchone()[0] == 0


def test_maximum(base_lue):
    connexion, r = base_lue
    bilan = lancer(connexion, r, FauxReoon(), maximum=2)
    assert bilan.verifiees == 2


def test_fiabilite_affichee():
    assert fiabilite("publiée", None) == "publiée"
    assert fiabilite("générale", None) == "générale"
    assert fiabilite("deviné (même format)", None) == "déduite"
    assert fiabilite("deviné (même format)", reoon.VERIFIEE) == "vérifiée"
    assert fiabilite("publiée", reoon.NON_CONCLUANTE) == "publiée (vérification non concluante)"
    assert fiabilite("publiée", reoon.INVALIDE) == "invalide"


def test_cles_coffre_puis_variable(monkeypatch):
    import keyring
    coffre = {}
    monkeypatch.setattr(keyring, "get_password", lambda s, n: coffre.get((s, n)))
    monkeypatch.setattr(keyring, "set_password", lambda s, n, v: coffre.__setitem__((s, n), v))
    monkeypatch.setattr(keyring, "delete_password", lambda s, n: coffre.pop((s, n)))
    monkeypatch.delenv("REOON_API_KEY", raising=False)
    assert cles.lire_cle("reoon") is None
    monkeypatch.setenv("REOON_API_KEY", " depuis-variable ")
    assert cles.lire_cle("reoon") == "depuis-variable"
    cles.enregistrer_cle("reoon", "depuis-le-coffre-abcd")
    assert coffre[("prospecteur-charlie", "reoon")] == "depuis-le-coffre-abcd"
    assert cles.lire_cle("reoon") == "depuis-le-coffre-abcd"
    assert cles.masquer("depuis-le-coffre-abcd") == "enregistrée (…abcd)" and cles.masquer(None) == "aucune"
    cles.effacer_cle("reoon")
    cles.effacer_cle("reoon")                                       # déjà effacée : pas d'erreur
    assert cles.lire_cle("reoon") == "depuis-variable"
    with pytest.raises(ValueError):
        cles.enregistrer_cle("reoon", "  ")


def test_httpx_n_ecrit_pas_les_adresses_appelees():
    assert logging.getLogger("httpx").getEffectiveLevel() >= logging.WARNING


def test_plafond_par_recherche(base_lue):
    connexion, r = base_lue
    api = FauxReoon()
    bilan = lancer(connexion, r, api, maximum=2)
    assert bilan.verifiees == 2 and len(api.adresses) == 2


def test_invalide_gardee_et_affichee_en_dernier(base_lue):
    from app.contexte import fiche
    connexion, r = base_lue
    lancer(connexion, r, FauxReoon())
    f = fiche(connexion, "900000601")
    assert f.emails[-1].valeur == "c.dupont@etude-alpha.test" and "invalide" in f.emails[-1].detail


def test_linkedin_automatique_desactive_par_defaut():
    from app.moteur import Dependances
    assert Dependances().linkedin_auto is False
