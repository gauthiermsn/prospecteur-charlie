"""Les clés du CGP (Serper, Reoon) : jamais dans le code, jamais dans la base.

Rangées dans le coffre Windows (keyring, service « prospecteur-charlie »), ou
lues dans une variable d'environnement (SERPER_API_KEY, REOON_API_KEY).
L'écran Réglages les enregistre et les efface ; il ne les affiche jamais en clair.
"""

import os

SERVICE_COFFRE = "prospecteur-charlie"
VARIABLES = {"serper": "SERPER_API_KEY", "reoon": "REOON_API_KEY"}


def lire_cle(nom: str) -> str | None:
    """La clé, ou None. Aucune erreur si le coffre est indisponible."""
    try:
        import keyring
        cle = keyring.get_password(SERVICE_COFFRE, nom)
    except Exception:  # coffre absent ou verrouillé : on fait sans
        cle = None
    cle = cle or os.environ.get(VARIABLES.get(nom, ""), "")
    return cle.strip() if cle and cle.strip() else None


def enregistrer_cle(nom: str, valeur: str) -> None:
    """Range la clé dans le coffre Windows. Lève RuntimeError si le coffre refuse."""
    valeur = (valeur or "").strip()
    if not valeur:
        raise ValueError("La clé est vide.")
    try:
        import keyring
        keyring.set_password(SERVICE_COFFRE, nom, valeur)
    except Exception as erreur:
        raise RuntimeError("Le coffre Windows n'a pas accepté la clé.") from erreur


def effacer_cle(nom: str) -> None:
    try:
        import keyring
        keyring.delete_password(SERVICE_COFFRE, nom)
    except Exception:  # déjà absente : rien à faire
        pass


def masquer(cle: str | None) -> str:
    """Ce qu'on peut montrer d'une clé : « enregistrée (…a1b2) » ou « aucune »."""
    if not cle:
        return "aucune"
    return f"enregistrée (…{cle[-4:]})" if len(cle) >= 12 else "enregistrée"
