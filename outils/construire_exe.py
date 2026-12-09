"""Construit le Prospecteur Charlie en dossier .exe (PyInstaller, version « dossier »).

Lancer : .venv\Scripts\python outils\construire_exe.py
Résultat : dist\Prospecteur Charlie\Prospecteur Charlie.exe  (dist/ et build/ sont ignorés par git)
Vérifier : "dist\Prospecteur Charlie\Prospecteur Charlie.exe" --auto-test

Utilisé aussi par GitHub Actions (.github/workflows/construire.yml).
"""

import sys
from pathlib import Path

import PyInstaller.__main__

RACINE = Path(__file__).resolve().parent.parent
SEP = ";" if sys.platform == "win32" else ":"
NOM = "Prospecteur Charlie"

# Modules inutiles ici : programme plus léger et plus rapide à ouvrir
EXCLUS = ["tkinter", "unittest", "pydoc", "test", "smtplib", "pytest"]

DONNEES = [
    ("app/templates", "app/templates"),
    ("app/static", "app/static"),
    ("LICENSE", "."),
    ("NOTICE", "."),
    ("docs/licences", "licences"),
]


def main() -> None:
    args = [
        str(RACINE / "lancer.py"),
        "--name", NOM,
        "--onedir",
        "--console",  # une fenêtre noire : la fermer arrête l'application
        "--noconfirm", "--clean",
        "--distpath", str(RACINE / "dist"),
        "--workpath", str(RACINE / "build"),
        "--specpath", str(RACINE / "build"),
        "--collect-submodules", "uvicorn",
        "--collect-submodules", "app",
        "--collect-submodules", "keyring",
        "--hidden-import", "win32timezone",
        "--copy-metadata", "keyring",
    ]
    for source, cible in DONNEES:
        args += ["--add-data", f"{RACINE / source}{SEP}{cible}"]
    for module in EXCLUS:
        args += ["--exclude-module", module]
    PyInstaller.__main__.run(args)


if __name__ == "__main__":
    main()
