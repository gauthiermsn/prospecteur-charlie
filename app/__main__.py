"""Lancement : `python -m app` démarre le serveur et ouvre le navigateur."""

import socket
import sys
import threading
import webbrowser

import uvicorn

HOTE = "127.0.0.1"  # uniquement cet ordinateur, jamais le réseau
PREMIER_PORT = 8770  # 8765 est utilisé par l'Agent DER
NOMBRE_ESSAIS = 10  # 8770 à 8779


def reserver_port(premier: int = PREMIER_PORT, essais: int = NOMBRE_ESSAIS):
    """Réserve le premier port libre et renvoie (prise, port), ou None si tout est pris.

    La prise reste ouverte et est donnée au serveur : aucun autre programme
    ne peut prendre le port entre le test et le démarrage.
    """
    for port in range(premier, premier + essais):
        prise = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            prise.bind((HOTE, port))
        except OSError:
            prise.close()
            continue
        return prise, port
    return None


def main() -> None:
    reservation = reserver_port()
    if reservation is None:
        dernier = PREMIER_PORT + NOMBRE_ESSAIS - 1
        print(
            f"Impossible de démarrer le Prospecteur Charlie : les ports {PREMIER_PORT} "
            f"à {dernier} sont tous occupés.\n"
            "Fermez une autre fenêtre du Prospecteur (ou un autre outil), puis relancez."
        )
        sys.exit(1)

    prise, port = reservation
    adresse = f"http://{HOTE}:{port}/"
    print(f"Prospecteur Charlie : {adresse}  (Ctrl+C pour arrêter)")
    # Ouvre le navigateur une seconde après, le temps que le serveur démarre
    threading.Timer(1.0, webbrowser.open, args=[adresse]).start()
    serveur = uvicorn.Server(uvicorn.Config("app.main:app", log_level="warning"))
    serveur.run(sockets=[prise])


if __name__ == "__main__":
    main()
