"""Garde-fous communs à tous les tests : rien n'est écrit hors du dossier temporaire,
aucune vraie clé n'est lue, l'Explorateur Windows n'est jamais ouvert."""

import pytest


@pytest.fixture(autouse=True)
def _isoler(tmp_path, monkeypatch):
    monkeypatch.setenv("PROSPECTEUR_CONFIG", str(tmp_path / "config" / "config.json"))
    monkeypatch.setenv("PROSPECTEUR_SANS_EXPLORATEUR", "1")
    monkeypatch.delenv("SERPER_API_KEY", raising=False)
    monkeypatch.delenv("REOON_API_KEY", raising=False)
    import keyring
    coffre = {}
    monkeypatch.setattr(keyring, "get_password", lambda service, nom: coffre.get((service, nom)))
    monkeypatch.setattr(keyring, "set_password", lambda service, nom, valeur: coffre.__setitem__((service, nom), valeur))
    monkeypatch.setattr(keyring, "delete_password", lambda service, nom: coffre.pop((service, nom), None))
    yield coffre
    # Métiers ajoutés par le CGP : rangés dans des tables du module, oubliés après chaque test
    from app.registre import metiers
    metiers.oublier_perso()
