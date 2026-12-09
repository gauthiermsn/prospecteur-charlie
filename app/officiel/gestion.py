"""Téléchargements des fichiers officiels lancés depuis Réglages, en arrière-plan.

Un seul téléchargement par source à la fois ; l'écran demande l'état régulièrement.
"""

import asyncio
import threading
from dataclasses import dataclass
from pathlib import Path

import httpx

from app.officiel.fichiers import SOURCES, SourceIndisponible, importer


@dataclass
class Telechargement:
    cle: str
    etat: str = "en cours"         # en cours, fait, échec
    octets: int = 0
    lignes: int = 0
    message: str = ""


class Gestionnaire:
    def __init__(self):
        self.verrou = threading.Lock()
        self.telechargements: dict[str, Telechargement] = {}
        self.fils: dict[str, threading.Thread] = {}

    def lancer(self, cle: str, chemin: Path | str, transport: httpx.AsyncBaseTransport | None = None) -> Telechargement:
        if cle not in SOURCES:
            raise ValueError("Source inconnue.")
        with self.verrou:
            actuel = self.telechargements.get(cle)
            if actuel and actuel.etat == "en cours":
                return actuel
            t = Telechargement(cle)
            self.telechargements[cle] = t
        fil = threading.Thread(target=self._executer, args=(t, Path(chemin), transport), daemon=True,
                               name=f"officiel-{cle}")
        self.fils[cle] = fil
        fil.start()
        return t

    def _executer(self, t: Telechargement, chemin: Path, transport) -> None:
        def progres(octets):
            t.octets = octets
        try:
            bilan = asyncio.run(importer(t.cle, chemin, transport=transport, progres=progres))
            t.etat, t.lignes = "fait", bilan.lignes
            t.message = f"{bilan.lignes:,} lignes gardées".replace(",", " ")
        except SourceIndisponible:
            t.etat = "échec"
            t.message = "Téléchargement impossible pour l'instant, réessayez plus tard."
        except Exception:   # disque plein, coupure… : l'ancienne version reste
            t.etat = "échec"
            t.message = "Téléchargement interrompu ; l'ancienne version est gardée."

    def attendre(self, cle: str, delai: float = 30) -> None:
        fil = self.fils.get(cle)
        if fil:
            fil.join(delai)

    def etat(self) -> dict:
        return {cle: {"etat": t.etat, "mo": round(t.octets / 1_000_000), "message": t.message}
                for cle, t in self.telechargements.items()}
