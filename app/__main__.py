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


def auto_test(prise: socket.socket, port: int) -> int:
    """Vérifie que l'application démarre et répond, puis s'arrête (après la construction du .exe).

    N'ouvre aucune fenêtre, n'appelle aucun service extérieur, utilise une base temporaire.
    """
    import tempfile
    import time
    import urllib.request

    from app.main import app

    dossier = tempfile.mkdtemp(prefix="prospecteur-auto-test-")
    app.state.chemin_base = f"{dossier}/auto-test.sqlite"
    serveur = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    fil = threading.Thread(target=serveur.run, kwargs={"sockets": [prise]}, daemon=True)
    fil.start()
    erreurs = []
    for chemin in ("/", "/prospects", "/reglages", "/static/style.css", "/static/js/alpine.min.js"):
        for _ in range(50):
            try:
                with urllib.request.urlopen(f"http://{HOTE}:{port}{chemin}", timeout=2) as reponse:
                    if reponse.status != 200:
                        erreurs.append(f"{chemin} : {reponse.status}")
                break
            except OSError:
                time.sleep(0.2)
        else:
            erreurs.append(f"{chemin} : ne répond pas")
    serveur.should_exit = True
    fil.join(10)
    print("Auto-test : " + ("OK" if not erreurs else "ÉCHEC " + " ; ".join(erreurs)))
    return 1 if erreurs else 0


def main(argv: list[str] | None = None) -> None:
    argv = sys.argv[1:] if argv is None else argv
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
    if "--auto-test" in argv:
        sys.exit(auto_test(prise, port))

    from app.main import app  # objet importé directement : marche aussi dans le .exe

    adresse = f"http://{HOTE}:{port}/"
    print(f"Prospecteur Charlie : {adresse}  (fermez cette fenêtre ou Ctrl+C pour arrêter)")
    # Ouvre le navigateur une seconde après, le temps que le serveur démarre
    threading.Timer(1.0, webbrowser.open, args=[adresse]).start()
    serveur = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    serveur.run(sockets=[prise])


if __name__ == "__main__":
    main()
