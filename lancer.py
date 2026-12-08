"""Point d'entrée du .exe (PyInstaller) : même chose que « python -m app ».

    python lancer.py               -> ouvre l'application
    python lancer.py --auto-test   -> vérifie que l'application démarre et répond, puis s'arrête
"""

from app.__main__ import main

if __name__ == "__main__":
    main()
