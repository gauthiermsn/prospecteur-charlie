"""Choix du port au lancement : le Prospecteur ne gêne pas l'Agent DER (port 8765)."""

import socket

from app.__main__ import HOTE, reserver_port

# Ports de test, loin de ceux de l'application
PREMIER = 18770


def occuper(port):
    prise = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    prise.bind((HOTE, port))
    return prise


def test_premier_port_libre_choisi():
    prise, port = reserver_port(PREMIER, 3)
    prise.close()
    assert port == PREMIER


def test_port_suivant_si_le_premier_est_pris():
    occupe = occuper(PREMIER)
    try:
        prise, port = reserver_port(PREMIER, 3)
        prise.close()
        assert port == PREMIER + 1
    finally:
        occupe.close()


def test_aucun_port_libre_donne_none():
    occupes = [occuper(PREMIER + i) for i in range(3)]
    try:
        assert reserver_port(PREMIER, 3) is None
    finally:
        for prise in occupes:
            prise.close()
