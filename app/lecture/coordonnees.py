"""Téléphones et e-mails publiés sur le site d'un cabinet.

Adapté de Sellbird (sellbird/collectors/people.py : EMAIL_RE, emails_on_page
avec les adresses masquées ; sellbird/integrations/email_finder.py :
PATTERN_BUILDERS, build_email, infer_pattern_from_email, ROLE_LOCALS,
pattern_from_local, site_email_evidence). Modifié le 8 décembre 2026 :
numéros français, adresses générales françaises (accueil@, secretariat@…),
et décision du CGP : on ne devine l'adresse d'un décideur QUE si le site
montre déjà le format (ex. c.dupont@ publié → h.martin@). Sinon, rien de
deviné : l'adresse générale suffit. Les portables (06, 07) ne sont gardés que
parce qu'ils sont publiés sur le site du cabinet, avec l'étiquette « mobile ».
"""

import html as html_lib
import re
from dataclasses import dataclass
from urllib.parse import unquote

from app.lecture.texte import retirer_code, sans_accents

PUBLIEE, GENERALE, DEVINEE = "publiée", "générale", "deviné (même format)"
FIXE, MOBILE, SPECIAL = "fixe", "mobile", "numéro spécial"

# ---------- E-mails publiés ----------

EMAIL_RE = re.compile(
    r"(?<![a-z0-9._%+\-])[a-z0-9][a-z0-9._%+\-]{0,63}@"
    r"[a-z0-9](?:[a-z0-9\-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9\-]{0,61}[a-z0-9])?){0,6}\.[a-z]{2,24}"
    r"(?![a-z0-9\-])", re.I)
_DOMAINES_BIDON = ("example.com", "example.org", "domain.com", "email.com", "votredomaine.fr",
                   "sentry.io", "wixpress.com", "sentry-next.wixpress.com", "votresite.fr", "exemple.fr",
                   "mail.com", "test.com")
_EXTENSIONS_IMAGES = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".js", ".css")
_AT_DOT = re.compile(
    r"(?<![a-z0-9._%+\-])([a-z0-9][a-z0-9._%+\-]{0,63})\s{0,3}(?:\[\s{0,3}(?:at|arobase)\s{0,3}\]|"
    r"\(\s{0,3}(?:at|arobase)\s{0,3}\)|\{\s{0,3}at\s{0,3}\})\s{0,3}"
    r"([a-z0-9\-]{1,63}(?:\s{0,3}(?:\[\s{0,3}(?:dot|point)\s{0,3}\]|\(\s{0,3}(?:dot|point)\s{0,3}\)|\.)\s{0,3}"
    r"[a-z0-9\-]{1,63}){1,4})", re.I)
_EXTENSIONS_CONNUES = frozenset("com net org fr eu be ch lu mc re gp mq gf yt nc pf pm bzh paris alsace "
                                "corsica info biz pro io co me test avocat notaires law legal sante".split())


def _decoder_cloudflare(hexa: str) -> str:
    try:
        cle = int(hexa[:2], 16)
        return "".join(chr(int(hexa[i:i + 2], 16) ^ cle) for i in range(2, len(hexa) - 1, 2))
    except ValueError:
        return ""


def _nettoyer(adresse: str) -> str:
    adresse = unquote(html_lib.unescape(adresse or "")).strip().strip(".,;:<>()[]'\"").lower()
    adresse = adresse.removeprefix("mailto:").split("?")[0].strip()
    if not EMAIL_RE.fullmatch(adresse):
        return ""
    domaine = adresse.rpartition("@")[2]
    if domaine in _DOMAINES_BIDON or domaine.endswith(_EXTENSIONS_IMAGES) or re.search(r"@\d+x\.", adresse):
        return ""
    return adresse


def emails_de_la_page(html: str) -> list[str]:
    """Toutes les adresses publiées, y compris masquées : protection Cloudflare,
    attributs data-user/data-domain, « nom [at] domaine [point] fr »."""
    html = (html or "")[:1_500_000]
    trouves: list[str] = []

    def ajouter(a):
        a = _nettoyer(a)
        if a and a not in trouves:
            trouves.append(a)

    for m in re.finditer(r'(?i)href\s*=\s*["\']\s*mailto:([^"\'>]+)["\']', html):
        ajouter(m.group(1))
    for brut in re.findall(r'(?is)<script[^>]+application/ld\+json[^>]*>(.*?)</script>', html):
        for m in re.finditer(r'"email"\s*:\s*"([^"]+)"', brut):
            ajouter(m.group(1))
    for hexa in re.findall(r'(?i)data-cfemail\s*=\s*["\']([0-9a-f]{4,})["\']', html):
        ajouter(_decoder_cloudflare(hexa))
    for hexa in re.findall(r"(?i)/cdn-cgi/l/email-protection#([0-9a-f]{4,})", html):
        ajouter(_decoder_cloudflare(hexa))
    for balise in re.finditer(r"(?is)<[a-z][^>]*\bdata-[a-z\-]+\s*=[^>]*>", html):
        brute = balise.group(0)
        if not (re.match(r"(?i)<a\b", brute) or re.search(r"""(?i)\b(?:class|id|title)\s*=\s*["'][^"']*mail""", brute)):
            continue
        attributs = {k.lower(): v for k, v in re.findall(r'(?i)\b(data-[a-z\-]+)\s*=\s*["\']([^"\']*)["\']', brute)}
        local = next((attributs[k] for k in ("data-user", "data-front", "data-mailbox") if k in attributs), "")
        domaine = next((attributs[k] for k in ("data-domain", "data-back") if k in attributs), "")
        if local and domaine and re.fullmatch(r"[a-z0-9._%+\-]+", local, re.I) \
                and re.fullmatch(r"[a-z0-9\-]+(?:\.[a-z0-9\-]+)+", domaine, re.I):
            ajouter(f"{local}@{domaine}")
    texte = unquote(html_lib.unescape(retirer_code(html)))
    for m in EMAIL_RE.finditer(texte):
        ajouter(m.group(0))
    brut = re.sub(r"(?s)<[^>]+>", " ", texte)
    for m in _AT_DOT.finditer(brut):
        domaine = re.sub(r"\s*(?:\[\s*(?:dot|point)\s*\]|\(\s*(?:dot|point)\s*\))\s*", ".", m.group(2), flags=re.I)
        domaine = domaine.replace(" ", "").lower()
        if domaine.rpartition(".")[2] in _EXTENSIONS_CONNUES:
            ajouter(f"{m.group(1)}@{domaine}")
    return trouves


# ---------- Adresses générales ----------

ADRESSES_GENERALES = frozenset("""
contact contacts accueil info infos information informations secretariat secretaire office bureau
cabinet etude notaire notaires avocat avocats compta comptabilite administration admin direction
rh recrutement emploi emplois candidature candidatures rgpd dpo juridique standard reception rdv
rendezvous rendez-vous gestion location locations transaction transactions syndic vente ventes
immobilier agence pharmacie officine commande commandes cabinetmedical cabinetdentaire bonjour
hello support facturation paie social fiscal courrier mail email negociation negociateur
service services clients client team equipe noreply no-reply ne-pas-repondre webmaster postmaster
sales help billing jobs careers marketing communication presse partenariat partenaires devis
""".split())
# Messageries grand public : on n'y devine jamais d'adresse.
MESSAGERIES_PUBLIQUES = frozenset("""
gmail.com googlemail.com hotmail.com hotmail.fr outlook.com outlook.fr live.fr live.com msn.com
yahoo.fr yahoo.com orange.fr wanadoo.fr free.fr sfr.fr neuf.fr laposte.net aol.com icloud.com
me.com bbox.fr numericable.fr gmx.fr gmx.com protonmail.com proton.me
""".split())


def est_generale(adresse: str) -> bool:
    """contact@, accueil@, « cabinet.delta@ », « pharmacie.epsilon@ » : une fonction, pas une personne."""
    local = adresse.split("@", 1)[0].lower()
    premier = re.split(r"[._\-]", local)[0]
    return local in ADRESSES_GENERALES or re.sub(r"[^a-z]", "", local) in ADRESSES_GENERALES \
        or premier in ADRESSES_GENERALES


# ---------- Format des adresses (seulement s'il est visible sur le site) ----------

FORMATS = {
    "{p}.{n}": lambda p, n: f"{p}.{n}",
    "{p}{n}": lambda p, n: f"{p}{n}",
    "{i}{n}": lambda p, n: f"{p[0]}{n}",
    "{i}.{n}": lambda p, n: f"{p[0]}.{n}",
    "{p}": lambda p, n: p,
    "{p}_{n}": lambda p, n: f"{p}_{n}",
    "{p}-{n}": lambda p, n: f"{p}-{n}",
    "{n}": lambda p, n: n,
    "{n}.{p}": lambda p, n: f"{n}.{p}",
    "{n}{i}": lambda p, n: f"{n}{p[0]}",
}


def _partie_nom(valeur: str) -> str:
    return re.sub(r"[^a-z]", "", sans_accents(valeur or "").lower())


def construire(format_: str, prenom: str, nom: str, domaine: str) -> str:
    p, n = _partie_nom(prenom), _partie_nom(nom)
    if not p or not n or not domaine or format_ not in FORMATS:
        return ""
    return f"{FORMATS[format_](p, n)}@{domaine}"


def format_de(adresse: str, prenom: str, nom: str) -> str | None:
    local = adresse.split("@", 1)[0].lower()
    p, n = _partie_nom(prenom), _partie_nom(nom)
    if not p or not n:
        return None
    for format_, fabrique in FORMATS.items():
        if fabrique(p, n) == local:
            return format_
    return None


def format_sans_proprietaire(local: str) -> str | None:
    """« j.martin » ou « jean.martin » sans personne nommée : le format se voit quand même.
    Une adresse sans séparateur (« jmartin ») est ambiguë : rien."""
    local = (local or "").lower()
    if local in ADRESSES_GENERALES or re.search(r"\d", local):
        return None
    m = re.fullmatch(r"([a-z]+)([._-])([a-z]+)", local)
    if not m:
        return None
    premier, separateur, second = m.groups()
    if premier in ADRESSES_GENERALES or second in ADRESSES_GENERALES:
        return None
    if separateur == "." and len(premier) == 1 and len(second) >= 2:
        return "{i}.{n}"
    if len(premier) >= 2 and len(second) >= 2:
        return {".": "{p}.{n}", "_": "{p}_{n}", "-": "{p}-{n}"}[separateur]
    return None


@dataclass
class Email:
    adresse: str
    statut: str                 # publiée, générale, deviné (même format)
    personne: tuple[str, str] | None   # (prénom, nom) si l'adresse est à quelqu'un
    source_url: str
    raison: str


def classer_emails(adresses: list[tuple[str, str]], personnes: list[tuple[str, str]],
                   decideurs: list[tuple[str, str]]) -> list[Email]:
    """Adresses publiées (avec leur page) → publiées / générales, puis adresses
    devinées pour les décideurs qui n'en ont pas, si un format est visible."""
    resultat, votes, deja = [], {}, set()
    for adresse, url in adresses:
        if adresse in deja:
            continue
        deja.add(adresse)
        domaine = adresse.rpartition("@")[2]
        if est_generale(adresse):
            resultat.append(Email(adresse, GENERALE, None, url, "adresse générale publiée sur le site"))
            continue
        proprietaires = [(p, n, f) for p, n in personnes if (f := format_de(adresse, p, n))]
        if len(proprietaires) == 1:
            p, n, f = proprietaires[0]
            resultat.append(Email(adresse, PUBLIEE, (p, n), url, "publiée sur le site"))
            if domaine not in MESSAGERIES_PUBLIQUES:
                votes[(f, domaine)] = votes.get((f, domaine), 0) + 2
            continue
        resultat.append(Email(adresse, PUBLIEE, None, url, "publiée sur le site"))
        f = format_sans_proprietaire(adresse.split("@")[0])
        if f and domaine not in MESSAGERIES_PUBLIQUES:
            votes[(f, domaine)] = votes.get((f, domaine), 0) + 1
    if not votes:
        return resultat
    (format_, domaine), _ = max(votes.items(), key=lambda kv: kv[1])
    exemple = next(e.adresse for e in resultat if e.adresse.endswith("@" + domaine) and e.statut == PUBLIEE)
    ont_une_adresse = {e.personne for e in resultat if e.personne}
    for prenom, nom in decideurs:
        if (prenom, nom) in ont_une_adresse:
            continue
        adresse = construire(format_, prenom, nom, domaine)
        if adresse and adresse not in deja:
            resultat.append(Email(adresse, DEVINEE, (prenom, nom), "",
                                  f"même format que {exemple}, publiée sur le site"))
    return resultat


# ---------- Téléphones ----------

_TEL = re.compile(r"(?<![\d+])(?:(?:\+|00)\s?33\s?(?:\(0\)\s?)?|0)([1-9])(?:[\s.\-]?(\d{2})){4}(?!\d)")
_FAX = re.compile(r"(?i)(?:fax|t[ée]l[ée]copie)\s*[:.]?\s*$")


def _format_tel(chiffres: str) -> str:
    return " ".join(chiffres[i:i + 2] for i in range(0, 10, 2))


def type_de_numero(numero: str) -> str:
    return MOBILE if numero[:2] in ("06", "07") else SPECIAL if numero[:2] == "08" else FIXE


def normaliser_numero(brut: str) -> str | None:
    """« +33 (0)3 20 11 22 33 », « 03.20.11.22.33 » → « 03 20 11 22 33 » ; None si ce n'est pas un numéro français."""
    chiffres = re.sub(r"\D", "", brut or "")
    if (brut or "").strip().startswith(("+", "00")):  # +33 3…, 0033 3…, +33 (0)6… → 03…, 06…
        reste = chiffres.removeprefix("00").removeprefix("33")
        chiffres = "0" + reste.removeprefix("0")
    if len(chiffres) != 10 or not chiffres.startswith("0") or chiffres[1] == "0":
        return None
    return _format_tel(chiffres)


def telephones_de_la_page(html: str) -> list[str]:
    """Numéros français (liens tel: compris), au format « 03 20 00 00 00 ». Les fax sont ignorés."""
    trouves: list[str] = []

    def ajouter(brut: str, avant: str = ""):
        if _FAX.search(avant[-25:]):
            return
        numero = normaliser_numero(brut)
        if numero and numero not in trouves:
            trouves.append(numero)

    html = html or ""
    for m in re.finditer(r'(?i)href\s*=\s*["\']\s*tel:([^"\'>]+)["\']', html):
        ajouter(unquote(m.group(1)), html[max(0, m.start() - 200):m.start()])
    texte = html_lib.unescape(re.sub(r"(?s)<[^>]+>", " ", retirer_code(html))).replace("\xa0", " ")
    for m in _TEL.finditer(texte):
        ajouter(m.group(0), texte[max(0, m.start() - 25):m.start()])
    return trouves
