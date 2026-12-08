"""Le texte d'une page web : visible, en lignes, en phrases, sans les témoignages.

Adapté de Sellbird (sellbird/collectors/profile.py : fold_accents, nfc,
_strip_code, looks_like_challenge ; sellbird/collectors/people.py :
drop_quoted, page_lines, _sentences). Modifié le 8 décembre 2026 :
commentaires en français, marqueurs de témoignages français (« avis »,
« témoignages »), abréviations françaises (Me, Dr, Mme).
"""

import html as html_lib
import re
import unicodedata

# Lettres accentuées → lettre de base, une pour une (même longueur) :
# « Hélène Côté » se lit « Helene Cote » et les positions restent les mêmes.
_TABLE_ACCENTS = {}
for _cp in range(0xC0, 0x250):
    _d = unicodedata.normalize("NFD", chr(_cp))
    if len(_d) > 1 and ord(_d[0]) < 128 and all(unicodedata.combining(c) for c in _d[1:]):
        _TABLE_ACCENTS[_cp] = _d[0]
del _cp, _d


def sans_accents(texte: str) -> str:
    """Même longueur, accents retirés."""
    return (texte or "").translate(_TABLE_ACCENTS)


def nfc(texte: str) -> str:
    return unicodedata.normalize("NFC", texte or "")


def retirer_code(html: str) -> str:
    """Retire scripts, styles et commentaires AVANT toute lecture du texte."""
    html = re.sub(r"(?is)<script\b.*?</script>", " ", html or "")
    html = re.sub(r"(?is)<style\b.*?</style>", " ", html)
    html = re.sub(r"(?is)<noscript\b.*?</noscript>", " ", html)
    return re.sub(r"(?s)<!--.*?-->", " ", html)


def texte_visible(html: str) -> str:
    texte = html_lib.unescape(re.sub(r"(?s)<[^>]+>", " ", retirer_code(nfc(html))))
    return re.sub(r"\s+", " ", texte.replace("\xa0", " ")).strip()


# ---------- Témoignages et avis : les personnes citées sont des clients ----------

_CLASSE_CITATION = re.compile(
    r"""(?is)<(\w+)\b[^>]*\bclass\s*=\s*["'][^"']*\b(?:testimonials?|reviews?|quotes?|blockquote|"""
    r"""temoignages?|avis|commentaires?|clients?-disent|ils-nous-font-confiance)\b[^"']*["'][^>]*>""")
_BALISES_VIDES = frozenset("img input br hr meta link source area col embed wbr track param".split())
_FENETRE = 8000


def _fin_de(html: str, debut: int, balise: str) -> int:
    profondeur = 0
    motif = re.compile(rf"(?i)<(/?){re.escape(balise)}\b[^>]*?(/?)>")
    for m in motif.finditer(html, debut, min(len(html), debut + _FENETRE)):
        if m.group(2):
            continue
        profondeur += -1 if m.group(1) else 1
        if profondeur == 0:
            return m.end()
    return debut


def retirer_citations(html: str) -> str:
    """Retire témoignages, avis et citations (repris de Sellbird drop_quoted)."""
    html = html or ""
    morceaux, pos = [], 0
    for n, m in enumerate(_CLASSE_CITATION.finditer(html)):
        if n >= 200:
            break
        if m.start() < pos or m.group(1).lower() in _BALISES_VIDES:
            continue
        fin = _fin_de(html, m.start(), m.group(1))
        if fin <= m.start():
            continue
        morceaux.append(html[pos:m.start()])
        pos = max(fin, m.end())
    morceaux.append(html[pos:])
    return re.sub(r"(?is)<blockquote\b(?:(?!</?blockquote).){0,8000}</blockquote>", " ", "".join(morceaux))


# ---------- Lignes et phrases ----------

_COUPURE_LIGNE = re.compile(
    r"(?i)<(?:/?(?:p|div|li|ul|ol|h[1-6]|section|article|header|footer|nav|td|tr|table|"
    r"blockquote|figcaption|dt|dd|span|a|strong|b|em|label|button)\b[^>]*|br\s*/?)>")


def lignes(html: str) -> list[str]:
    """Texte visible coupé aux bords des éléments : un nom et le titre dessous
    (« Claire Martin<br>Notaire associée ») tombent sur deux lignes."""
    texte = _COUPURE_LIGNE.sub("\n", retirer_code(nfc(html)))
    texte = html_lib.unescape(re.sub(r"(?s)<[^>]+>", " ", texte)).replace("\xa0", " ")
    sortie = []
    for ligne in texte.split("\n"):
        ligne = re.sub(r"\s+", " ", ligne).strip(" |·•")
        if ligne:
            sortie.append(ligne)
    return sortie


def phrases(html: str) -> list[str]:
    texte = re.sub(r"(?i)<(?:/?(?:p|div|li|h[1-6]|section|article|td|tr|blockquote|figcaption|dd|dt)\b[^>]*|br\s*/?)>",
                   "\n", retirer_code(nfc(html)))
    texte = nfc(html_lib.unescape(re.sub(r"(?s)<[^>]+>", " ", texte)).replace("\xa0", " "))
    sortie = []
    for bloc in texte.split("\n"):
        bloc = re.sub(r"\s+", " ", bloc).strip()
        # « Me Martin », « Dr. Durand » : le point d'une abréviation ne termine pas la phrase
        bloc = re.sub(r"\b(Dre?|Mme|Mlle|Me|Pr|St|Ste|M|[A-Z])\. ", "\\1.\xa0", bloc)
        if bloc:
            sortie.extend(s.strip() for s in re.split(r"(?<=[.!?]) +(?=[A-ZÀ-ÖØ-Þ])", bloc) if s.strip())
    return sortie


# ---------- Sites protégés contre les robots (on ne les contourne jamais) ----------

_MARQUEURS_BLOCAGE = (
    "unusual traffic", "detected unusual activity", "/.well-known/sgcaptcha",
    "cf-chl-", "cf_chl_opt", "px-captcha", "_incapsula_resource", "incapsula incident id",
    "sucuri website firewall",
)
_TITRES_BLOCAGE = (
    "just a moment", "attention required", "access denied", "are you a robot", "security check",
    "verify you are human", "human verification", "ddos protection", "one more step",
    "un instant", "vérification de sécurité", "accès refusé",
)
_MARQUEURS_FAIBLES = ("captcha", "are you a robot", "verify you are human", "access denied",
                      "enable javascript and cookies to continue", "accès refusé")


def page_protegee(html: str, statut: int = 200) -> bool:
    """Une page de vérification anti-robots, pas une vraie page (repris de Sellbird)."""
    if not html:
        return False
    tete = html[:6000].lower()
    if any(m in tete for m in _MARQUEURS_BLOCAGE):
        return True
    titre = re.search(r"(?is)<title[^>]*>(.*?)</title>", tete)
    if titre and any(t in titre.group(1).strip() for t in _TITRES_BLOCAGE):
        return True
    if statut in (202, 403, 429, 503) and len(html) < 15000:
        visible = re.sub(r"(?s)<[^>]+>", " ", retirer_code(html)).lower()
        return any(m in visible for m in _MARQUEURS_FAIBLES)
    return False
