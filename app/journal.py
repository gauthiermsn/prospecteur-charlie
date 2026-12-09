"""Journal technique et messages pour le CGP.

Les messages techniques (codes refusés par le registre, erreurs HTTP, traces) vont dans
le journal (fichier journal.txt du dossier de données), jamais à l'écran. Le CGP ne voit
que ce qui l'aide (lot B, test de Toulouse).
"""

import logging
from datetime import datetime
from pathlib import Path

_journal = logging.getLogger("prospecteur.journal")

OSM_INDISPONIBLE = "Carte OpenStreetMap indisponible pour l'instant, réessayez plus tard."

# (début ou morceau du message technique, message montré ; None = caché)
TRADUCTIONS = [
    ("Le registre refuse le code", None),
    ("Traceback", None),
    ("OpenStreetMap", OSM_INDISPONIBLE),
    ("Overpass", OSM_INDISPONIBLE),
]


def noter(chemin_base: Path | str | None, messages: list[str]) -> None:
    """Ajoute les messages au journal (fichier à côté de la base). Ne lève jamais d'erreur."""
    if not chemin_base or not messages:
        return
    try:
        fichier = Path(chemin_base).parent / "journal.txt"
        with fichier.open("a", encoding="utf-8") as f:
            for m in messages:
                f.write(f"{datetime.now().isoformat(timespec='seconds')}  {m.strip()}\n")
    except OSError:
        _journal.warning("journal impossible à écrire")


SOURCES_OFFICIELLES = ("Annuaire Santé", "FINESS", "Annuaire des avocats (CNB)")


def pour_le_cgp(messages: list[str]) -> list[str]:
    """Les messages à montrer, traduits et sans doublon."""
    montres: list[str] = []
    for m in messages:
        texte = m
        source = next((s for s in SOURCES_OFFICIELLES if m.startswith(s + " :")), None)
        if source:      # détail technique du téléchargement : au journal seulement
            texte = f"{source} indisponible pour l'instant, réessayez plus tard (Réglages)."
            if texte not in montres:
                montres.append(texte)
            continue
        for morceau, traduction in TRADUCTIONS:
            if morceau in m:
                texte = traduction
                break
        if texte and texte not in montres:
            montres.append(texte)
    return montres
