"""Petits écrans et nettoyage du 13/12/2026. Sans réseau.

La vérification visuelle complète (320, 375 et 768 px, les 5 écrans) se fait avec
`node outils/verifier_affichage.mjs http://127.0.0.1:8770` pendant que l'application tourne.
Ces tests gardent les règles qui ont corrigé les débordements trouvés.
"""

import re
from pathlib import Path

from tests.test_ecrans import client  # noqa: F401  (fixture)

RACINE = Path(__file__).resolve().parent.parent
CSS = (RACINE / "app" / "static" / "style.css").read_text(encoding="utf-8")


def test_ecran_adapte_au_telephone(client):
    assert 'name="viewport" content="width=device-width, initial-scale=1"' in client.get("/").text


def test_chemin_du_dossier_coupe_a_la_ligne(client):
    """Un long chemin sans espace (C:\\Users\\…) dépassait de 130 px sur Réglages."""
    reglages = client.get("/reglages").text
    assert re.search(r'<p class="aide chemin-long" x-text="r\.cabinets', reglages)
    assert re.search(r"\.chemin-long \{ overflow-wrap: anywhere; \}", CSS)


def test_raisons_des_cibles_sous_le_metier_sur_telephone():
    """Écran 1 en 320 px : les raisons d'« Experts-comptables » dépassaient de 2 px."""
    bloc = CSS[CSS.index("@media (max-width: 480px)"):]
    assert ".cible { flex-wrap: wrap;" in bloc and ".cible small { flex: 1 1 100%; text-align: left; }" in bloc
    assert "overflow-wrap: anywhere" in CSS[CSS.index(".cible small {"):].split("}")[0]


def test_fichiers_inutiles_retires():
    assert not (RACINE / "app" / "officiel" / "gestion.py").exists()
    assert ".liste-sources" not in CSS
    assert "officiel.sqlite" not in (RACINE / "app" / "officiel" / "__init__.py").read_text(encoding="utf-8")
