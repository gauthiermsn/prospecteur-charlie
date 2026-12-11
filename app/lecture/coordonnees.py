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
_DOMAINES_BIDON = ("example.com", "example.org", "example.fr", "domain.com", "email.com", "votredomaine.fr",
                   "sentry.io", "wixpress.com", "sentry-next.wixpress.com", "votresite.fr", "exemple.fr",
                   "exemple.com", "mail.com", "test.com", "yoursite.com", "yourdomain.com", "yourcompany.com",
                   "votre-domaine.fr", "votre-domaine.com", "votredomaine.com", "votresite.com", "monsite.fr",
                   "monsite.com", "mondomaine.fr", "mondomaine.com", "nomdedomaine.fr", "nomdedomaine.com",
                   "website.com", "company.com", "domaine.fr", "domaine.com", "site.com", "site.fr",
                   "votreentreprise.fr", "entreprise.com")
# Parties locales d'exemple (« votre.email@… », « prenom.nom@… »)
_LOCAUX_BIDON = re.compile(r"^(?:votre|your|you|prenom|firstname|name|nom|user|username|exemple|example|test|"
                           r"john\.?doe|jean\.?dupont|xxx+|email|e-mail|mail|adresse)(?:[._\-]?(?:nom|name|email|mail|"
                           r"prenom|lastname|adresse))?$")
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
    if _LOCAUX_BIDON.match(adresse.split("@", 1)[0]) or re.match(r"(?:example|exemple|your|votre)", domaine):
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


# Messageries professionnelles des ordres (le cabinet peut y avoir son adresse).
MESSAGERIES_PRO = ("notaires.fr", "avocat.fr", "mssante.fr", "medecin.mssante.fr", "pharmacien.mssante.fr")


def email_du_cabinet(adresse: str, domaine_site: str) -> bool:
    """Une adresse lue sur le site n'est gardée que si elle est sur le domaine du site
    (ou un sous-domaine), sur une messagerie grand public, ou sur la messagerie
    de l'ordre (notaires.fr, avocat.fr…). Test de Toulouse : direction.education@
    mairie-toulouse.fr ou support@ovh.com lus sur un site qui n'était pas le bon."""
    domaine = adresse.rpartition("@")[2].lower()
    site = (domaine_site or "").lower().removeprefix("www.")
    if not domaine:
        return False
    if site and (domaine == site or domaine.endswith("." + site) or site.endswith("." + domaine)):
        return True
    racine_site = site.rsplit(".", 1)[0] if site else ""
    if racine_site and domaine.rsplit(".", 1)[0] == racine_site:
        return True                       # etude-x.fr ↔ etude-x.com
    if domaine in MESSAGERIES_PUBLIQUES:
        return True
    return any(domaine == m or domaine.endswith("." + m) for m in MESSAGERIES_PRO)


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
    vus_avec_proprietaire = set()   # formats vus sur l'adresse d'une personne nommée du site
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
                vus_avec_proprietaire.add((f, domaine))
            continue
        resultat.append(Email(adresse, PUBLIEE, None, url, "publiée sur le site"))
        f = format_sans_proprietaire(adresse.split("@")[0])
        if f and domaine not in MESSAGERIES_PUBLIQUES:
            votes[(f, domaine)] = votes.get((f, domaine), 0) + 1
    # Format seulement s'il est CONFIRMÉ par l'adresse d'une personne nommée : une adresse seule
    # est ambiguë (test de Lyon : « vmarmey-ravau@ » = initiale + nom composé, pas « prénom-nom »).
    votes = {cle: n for cle, n in votes.items() if cle in vus_avec_proprietaire}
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


# Mentions légales : le numéro de l'agence web ou de l'hébergeur n'est pas celui du cabinet
# (test de Nantes, 11/12/2026 : agence de Reims, hébergeur de Cannes).
_PRESTATAIRE = re.compile(
    r"\b(?:hebergeu?r|hebergement du site|heberge par|"
    r"conception\s*(?:&|et)?\s*(?:developpement|realisation|graphique)|conception (?:du site|web)|"
    r"realisation (?:du site|web|graphique)|realise par|developpement (?:du site|web)|developpe par|"
    r"webmaster|agence web|creation du site|site cree par|site realise|design(?:e)? par|"
    r"maintenance du site|prestataire (?:web|technique))\b")
_EDITEUR = re.compile(
    r"\b(?:editeur du site|edite par|proprietaire du site|directeur de (?:la )?publication|"
    r"responsable de (?:la )?publication|nous contacter|contactez|coordonnees|horaires|accueil|"
    r"standard|secretariat|telephone du cabinet)\b")


def chez_un_prestataire(avant: str) -> bool:
    """Vrai si le dernier repère avant le numéro (400 caractères) parle du prestataire web."""
    t = sans_accents(avant[-400:]).lower()
    dernier = lambda motif: max((m.start() for m in motif.finditer(t)), default=-1)
    p = dernier(_PRESTATAIRE)
    return p >= 0 and p > dernier(_EDITEUR)


def telephones_de_la_page(html: str) -> list[str]:
    """Numéros français (liens tel: compris), au format « 03 20 00 00 00 ». Les fax sont ignorés."""
    trouves: list[str] = []
    fax: set[str] = set()   # un numéro présenté comme fax une seule fois est un fax partout

    def ajouter(brut: str, avant: str = "", texte_du_lien: str = ""):
        numero = normaliser_numero(brut)
        if not numero:
            return
        if _FAX.search(avant[-25:]) or re.search(r"(?i)\b(?:fax|t[ée]l[ée]copie)\b", texte_du_lien):
            fax.add(numero)
            return
        if chez_un_prestataire(avant):
            return
        if numero not in trouves:
            trouves.append(numero)

    html = html or ""
    def en_texte(morceau: str) -> str:
        return html_lib.unescape(re.sub(r"(?s)<[^>]+>", " ", morceau)).replace("\xa0", " ")

    for m in re.finditer(r'(?i)href\s*=\s*["\']\s*tel:([^"\'>]+)["\']', html):
        fin = html.find("</a>", m.end())
        lien = en_texte(html[m.end():fin if 0 <= fin - m.end() < 300 else m.end()])
        ajouter(unquote(m.group(1)), en_texte(html[max(0, m.start() - 2000):m.start()]), lien)
    texte = en_texte(retirer_code(html))
    for m in _TEL.finditer(texte):
        ajouter(m.group(0), texte[max(0, m.start() - 400):m.start()])
    return [n for n in trouves if n not in fax]


def numeros_d_autres_agences(html: str, codes_postaux) -> set[str]:
    """Site à plusieurs agences (test d'Angers, 11/12/2026 : bureau d'études national) : chaque
    numéro est rattaché au code postal écrit juste avant lui (250 caractères). Si la page en montre
    plusieurs et que celui du cabinet en fait partie, les numéros des AUTRES agences sont écartés.
    Sinon (une seule adresse, ou celle du cabinet absente) rien n'est écarté."""
    codes = {c for c in (codes_postaux or ()) if c}
    if not codes or not html:
        return set()
    texte = html_lib.unescape(re.sub(r"(?s)<[^>]+>", " ", retirer_code(html))).replace("\xa0", " ")
    cps = [(m.start(), m.group(0)) for m in re.finditer(r"(?<!\d)\d{5}(?!\d)", texte)]
    agence_de: dict[str, set[str]] = {}
    for m in _TEL.finditer(texte):
        numero = normaliser_numero(m.group(0))
        avant = [cp for pos, cp in cps if m.start() - 250 <= pos < m.start()]
        if numero and avant:
            agence_de.setdefault(numero, set()).add(avant[-1])
    vus = {cp for v in agence_de.values() for cp in v}
    if len(vus) < 2 or not (vus & codes):
        return set()
    return {n for n, v in agence_de.items() if not (v & codes)}


# ---------- Téléphone d'une autre région ----------
# Indicatifs des fixes : 01 Île-de-France, 02 Nord-Ouest, 03 Nord-Est, 04 Sud-Est,
# 05 Sud-Ouest (plan de numérotation de l'Arcep). Un fixe d'une autre zone que le
# cabinet est « douteux » : caché par défaut, visible sur la fiche avec la mention.
ZONES = {
    "01": "75 77 78 91 92 93 94 95",
    "02": "14 18 22 27 28 29 35 36 37 41 44 45 49 50 53 56 61 72 76 85 974 976",
    "03": "02 08 10 21 25 39 51 52 54 55 57 58 59 60 62 67 68 70 71 80 88 89 90",
    "04": "01 03 04 05 06 07 11 13 15 20 26 30 34 38 42 43 48 63 66 69 73 74 83 84",
    "05": "09 12 16 17 19 23 24 31 32 33 40 46 47 64 65 79 81 82 86 87 971 972 973",
}
_ZONE_DU_DEPARTEMENT = {d: z for z, liste in ZONES.items() for d in liste.split()}


def zone_du_code_postal(code_postal: str | None) -> str | None:
    cp = (code_postal or "").strip()
    if not re.fullmatch(r"\d{5}", cp):
        return None
    return _ZONE_DU_DEPARTEMENT.get(cp[:3]) or _ZONE_DU_DEPARTEMENT.get(cp[:2])


def telephone_douteux(numero: str, codes_postaux) -> str | None:
    """La raison si ce FIXE est d'une autre région que le cabinet, sinon None.
    Les 09, portables et numéros spéciaux ne sont pas géographiques : jamais douteux."""
    indicatif = (numero or "")[:2]
    if indicatif not in ZONES:
        return None
    zones = {z for z in (zone_du_code_postal(cp) for cp in codes_postaux or ()) if z}
    if not zones or indicatif in zones:
        return None
    return (f"numéro d'une autre région (indicatif {indicatif}) que le cabinet "
            f"(indicatif {'/'.join(sorted(zones))} attendu)")
