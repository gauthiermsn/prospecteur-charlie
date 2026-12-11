"""Domaines refusés (annuaires, réseaux sociaux…) et rapprochement nom ↔ site.

Adapté de Sellbird (sellbird/collectors/discover.py : normalize_domain,
is_junk et JUNK_DOMAIN_PATTERNS, name_matches_domain). Modifié le 8 décembre
2026 : liste d'annuaires français, cas des sous-domaines *.notaires.fr,
mots génériques français (formes juridiques, métiers).

LA LISTE DES DOMAINES REFUSÉS EST ICI ET NULLE PART AILLEURS : pour en ajouter
un, compléter DOMAINES_REFUSES ou MOTIFS_REFUSES.
"""

import re
from urllib.parse import urlparse

from app.registre.geocodage import simplifier

# Domaines refusés, eux et tous leurs sous-domaines (ex. fr.linkedin.com).
DOMAINES_REFUSES = frozenset("""
pagesjaunes.fr pagesblanches.fr societe.com pappers.fr verif.com infogreffe.fr
annuaire-entreprises.data.gouv.fr data.gouv.fr gouv.fr service-public.fr
manageo.fr score3.fr societeinfo.com corporama.com dirigeant.societe.com
bilansgratuits.fr entreprises.lefigaro.fr lefigaro.fr kompass.com europages.fr
118712.fr 118000.fr annuaire.118712.fr hoodspot.fr justacote.com mappy.com
cylex-france.fr cylex.fr tupalo.com yelp.fr yelp.com trustpilot.com
linkedin.com facebook.com instagram.com twitter.com x.com youtube.com
tiktok.com pinterest.com viadeo.com
google.com google.fr goo.gl g.page maps.app.goo.gl bing.com
wikipedia.org
doctrine.fr
avocats.fr avocats-annuaire.fr justifit.fr alexia.fr legalstart.fr captaincontrat.com
village-justice.com annuaire-des-avocats.fr meilleurs-avocats.fr
experts-comptables.fr annuaire.experts-comptables.org experts-comptables.org
oec-paris.fr
seloger.com leboncoin.fr bienici.com logic-immo.com pap.fr meilleursagents.com
avis-verifies.com opinion-system.fr immodvisor.com
orias.fr
doctolib.fr doctolib.com ameli.fr annuairesante.ameli.fr sante.fr annuaire.sante.fr esante.gouv.fr
maiia.com keldoc.com rdvmedicaux.com mondocteur.fr qare.fr livi.fr docavenue.com medecindirect.fr
ordre.medecin.fr conseil-national.medecin.fr ordre-chirurgiens-dentistes.fr oncd.org
ordre.pharmacien.fr pharmagarde.fr 3237.fr monpharmacien-idf.fr
lemedecin.fr docteurclic.com dentiste.annuaire-sante.fr
syntec-ingenierie.fr cinov.fr geometre-expert.fr
wix.com wixsite.com wordpress.com jimdo.com jimdosite.com site123.me webnode.fr
vosdomaines.com sedo.com sedoparking.com godaddy.com dan.com afternic.com hugedomains.com
bodis.com parkingcrew.net above.com undeveloped.com domainmarket.com buydomains.com
namecheap.com gandi.net ovh.com ovh.net ovhcloud.com ionos.fr ionos.com 1and1.fr lws.fr
hostinger.fr hostinger.com o2switch.fr planethoster.com amen.fr nordnet.com register.it
domaine.fr nom-domaine.fr reservation-domaine.fr
laregion.fr hautsdefrance.fr iledefrance.fr auvergnerhonealpes.fr nouvelle-aquitaine.fr
bretagne.bzh paysdelaloire.fr grandest.fr normandie.fr bourgognefranchecomte.fr
centre-valdeloire.fr maregionsud.fr isula.corsica occitanie.fr
""".split())

# Motifs de noms de domaine refusés (annuaires génériques).
MOTIFS_REFUSES = tuple(re.compile(m) for m in (
    r"(^|[.-])annuaire[s]?[.-]",
    r"(^|[.-])(directory|listings?)[.-]",
    r"(^|\.)avis-",
))
# Sites publics (mairies, métropoles, départements, régions…) : jamais le site d'un cabinet.
ETIQUETTES_PUBLIQUES = frozenset("mairie ville metropole agglo agglomeration departement region "
                                 "prefecture conseil-departemental conseil-regional".split())
DEBUTS_PUBLICS = ("mairie-", "ville-de-", "ville-d-", "metropole-", "agglo-", "departement-",
                  "conseil-departemental-", "prefecture-")
# Plateformes des ordres professionnels : le domaine nu est un annuaire, mais
# etude-xxx.notaires.fr ou dupont.avocat.fr est souvent le VRAI site du cabinet.
# On accepte les sous-domaines, sauf ceux de l'annuaire ou du service lui-même.
PLATEFORMES_ORDRES = {
    "notaires.fr": frozenset({"www", "annuaire", "immobilier", "m", "api", "conseil", "espace"}),
    "avocat.fr": frozenset({"www", "cnb", "consultation", "annuaire", "m", "encyclopedie", "boutique"}),
}


def normaliser_domaine(url_ou_domaine: str) -> str:
    """Nom d'hôte en minuscules, sans « www. » (repris de Sellbird)."""
    if not url_ou_domaine:
        return ""
    brut = url_ou_domaine.strip().lower()
    if "://" not in brut:
        brut = "http://" + brut
    try:
        hote = (urlparse(brut).hostname or "").strip(".")
    except ValueError:
        return ""
    return hote[4:] if hote.startswith("www.") else hote


def normaliser_url(url: str) -> str:
    """« etude.test » → « https://etude.test/ » ; garde http si précisé."""
    url = (url or "").strip()
    if not url:
        return ""
    if "://" not in url:
        url = "https://" + url
    morceaux = urlparse(url)
    if morceaux.scheme not in ("http", "https") or not morceaux.hostname:
        return ""
    return f"{morceaux.scheme}://{morceaux.netloc}/"


def raison_refus(url_ou_domaine: str) -> str | None:
    """Pourquoi ce site n'est pas celui d'un cabinet, ou None s'il est acceptable."""
    domaine = normaliser_domaine(url_ou_domaine)
    if not domaine or "." not in domaine or re.fullmatch(r"[\d.]+", domaine):
        return "adresse invalide"
    for plateforme, annuaires in PLATEFORMES_ORDRES.items():
        if domaine == plateforme or domaine.endswith("." + plateforme):
            sous = domaine[: -len(plateforme) - 1]
            if not sous or sous.split(".")[-1] in annuaires:
                return "annuaire d'un ordre professionnel"
            return None  # site du cabinet hébergé par la plateforme de son ordre
    morceaux = domaine.split(".")
    for i in range(len(morceaux) - 1):
        if ".".join(morceaux[i:]) in DOMAINES_REFUSES:
            return "annuaire, réseau social ou plateforme"
    if any(m.search(domaine) for m in MOTIFS_REFUSES):
        return "annuaire"
    if domaine.endswith(".gouv.fr") or any(e in ETIQUETTES_PUBLIQUES or e.startswith(DEBUTS_PUBLICS)
                                          for e in morceaux[:-1]):
        return "site public (mairie, métropole, département, région…)"
    etiquette = morceaux[-2] if len(morceaux) >= 2 else ""
    if etiquette in LIEUX_NOMS_COMPLETS:
        return "site d'une ville ou d'une région"
    return None


# ---------- Noms de cabinets ----------

FORMES_JURIDIQUES = r"""
scp|selarl|selas|selasu|selafa|selca|sel|sas|sasu|sarl|eurl|sa|sci|snc|aarpi|scm|spfpl|sca|sc
"""
_FORMES = re.compile(r"\b(?:" + FORMES_JURIDIQUES.strip() + r")\b")
_ASSOCIES = re.compile(r"(?:&|\bet\b)?\s*\bassocie[es]*s?\b")

# Mots qui ne distinguent pas un cabinet d'un autre.
MOTS_GENERIQUES = frozenset("""
cabinet office etude etudes notarial notariale notaires notaire avocat avocats associe associes
associees conseil conseils expertise expert experts comptable comptables comptabilite audit
immobilier immobiliere immo agence agences groupe group france societe juridique droit finance
finances financement courtage courtier courtiers credit credits pret prets gestion patrimoine
patrimonial services service partenaires partners consulting transaction transactions maitre
de du des la le les et en au aux sur pour par d l a the and of
nord lille paris lyon marseille region regional international
monsieur madame mademoiselle docteur pharmacie pharmacies officine dentaire dentaires
medical medicale medicaux sante ingenierie bureau
""".split())


def mots_distinctifs(nom: str) -> set[str]:
    """« SCP Dupont & Associés, notaires » → {« dupont »}."""
    texte = simplifier(nom)
    texte = _ASSOCIES.sub(" ", texte)
    texte = _FORMES.sub(" ", texte)
    mots = re.findall(r"[a-z0-9]+", texte)
    return {m for m in mots if len(m) >= 3 and m not in MOTS_GENERIQUES}


def similarite_noms(nom_a: str, nom_b: str) -> float:
    """Part des mots distinctifs partagés (0 à 1), sur le plus court des deux noms."""
    a, b = mots_distinctifs(nom_a), mots_distinctifs(nom_b)
    if not a or not b:
        return 0.0
    communs = a & b
    if not any(len(m) >= 4 for m in communs) and a != b:
        return 0.0  # un seul mot court en commun (« eta ») ne suffit pas, sauf noms identiques
    return len(communs) / min(len(a), len(b))


def nom_correspond_domaine(nom: str, url_ou_domaine: str) -> bool:
    """Vrai si un mot distinctif du nom apparaît dans le domaine.

    Repris de Sellbird (name_matches_domain), avec aussi les initiales :
    « Cabinet Alpha Beta Gamma » ↔ abg-avocats.fr.
    """
    domaine = normaliser_domaine(url_ou_domaine)
    for plateforme in PLATEFORMES_ORDRES:
        if domaine.endswith("." + plateforme):
            domaine = domaine[: -len(plateforme) - 1]
    racine = re.sub(r"[^a-z0-9]", "", domaine.rsplit(".", 1)[0]) if domaine else ""
    if not racine:
        return False
    mots = mots_distinctifs(nom)
    if any(len(m) >= 4 and m in racine for m in mots):
        return True
    tous = [m for m in re.findall(r"[a-z0-9]+", _FORMES.sub(" ", simplifier(nom)))
            if m not in ("de", "du", "des", "la", "le", "les", "et", "d", "l")]
    initiales = "".join(m[0] for m in tous)
    return len(initiales) >= 3 and racine.startswith(initiales)


# ---------- Mots forts : ce qui prouve qu'une page parle de CE cabinet ----------
# Test de Toulouse (9/12/2026) : « toulouse », « immeuble », « index », « nguyen »… ont
# suffi à accepter des sites qui n'étaient pas ceux des cabinets. Un mot fort n'est
# ni un lieu, ni un mot courant, ni un nom de famille ou un prénom très répandu.

# Grandes villes, préfectures, régions et départements (mots simplifiés).
LIEUX = frozenset("""
paris marseille lyon toulouse nice nantes montpellier strasbourg bordeaux lille rennes reims
toulon etienne havre grenoble dijon angers nimes villeurbanne clermont ferrand mans aix provence
brest tours amiens limoges annecy perpignan boulogne billancourt metz besancon orleans rouen
mulhouse caen nancy argenteuil montreuil roubaix tourcoing avignon nanterre poitiers versailles
creteil pau colombes vitry asnieres courbevoie rochelle cannes antibes calais beziers ajaccio
bastia vannes lorient quimper merignac pessac talence colmar troyes chambery valence niort
bayonne biarritz lorraine laval cholet saumur saint nazaire lens douai arras dunkerque valenciennes
beauvais compiegne chartres blois bourges chateauroux nevers auxerre macon chalon belfort
montbeliard epinal charleville mezieres chaumont bar duc evreux alencon cherbourg lisieux
vire saintlo agen montauban albi castres rodez cahors auch tarbes foix carcassonne narbonne
sete mende ales arles gap digne draguignan frejus hyeres grasse menton bourg annemasse
thonon vienne roanne montlucon vichy aurillac puy guéret gueret tulle brive perigueux bergerac
angouleme cognac saintes royan mont marsan dax lourdes chatellerault vendome dreux
laon soissons maubeuge cambrai saint quentin abbeville sedan verdun thionville sarreguemines
haguenau saverne selestat lunel sete agde palavas
occitanie aquitaine nouvelle bretagne normandie picardie champagne ardenne alsace bourgogne
franche comte auvergne rhone alpes provence cote azur corse loire centre limousin poitou
charentes languedoc roussillon midi pyrenees hauts france ile grand est pays
gironde garonne haute ain aisne allier ardeche ardennes ariege aube aude aveyron calvados cantal
charente cher correze creuse dordogne doubs drome eure finistere gard gers herault ille vilaine
indre isere jura landes loir loiret lozere maine marne mayenne meurthe moselle meuse morbihan
nievre nord oise orne pas calais puy dome bas rhin saone sarthe savoie seine maritime marne
sevres somme tarn var vaucluse vendee vosges yonne essonne hauts seine val oise marne yvelines
atlantique manche mediterranee ocean
""".split())
# Domaines qui sont des noms de ville ou de région (toulouse.fr, occitanie.fr…).
LIEUX_NOMS_COMPLETS = frozenset("""
paris marseille lyon toulouse nice nantes montpellier strasbourg bordeaux lille rennes reims
toulon grenoble dijon angers nimes brest tours amiens limoges annecy perpignan metz besancon
orleans rouen mulhouse caen nancy avignon poitiers versailles pau vannes lorient quimper niort
bayonne laval cholet la-rochelle larochelle occitanie aquitaine nouvelle-aquitaine bretagne
normandie alsace bourgogne auvergne provence corse grandest hautsdefrance iledefrance
paysdelaloire centre-valdeloire
""".split())
MOTS_COURANTS = frozenset("""
immeuble immeubles index prive privee prives privees horizon horizons invest investissement
investissements capital capitaux avenir solution solutions habitat habitats maison maisons logis
logement logements plus centre central centrale grand grande nouvelle nouveau europe europeen
europeenne atlantique ocean sud ouest est midi soleil union alliance concept projet projets
premier premiere expert experts expertise conseil conseils gestion patrimoine finance finances
financiere financier global globale direct agence immobiliere transaction transactions
residence residences prestige home homes house city ville cite pierre pierres bien biens
avocat avocats notaire notaires sante medical medicale pharma dentaire officine optique
web net online info infos services service groupe group holding sas sarl team pro pros
management consulting consultants partner partners associes associe office cabinet etude
""".split())
NOMS_COURANTS = frozenset("""
martin bernard thomas petit robert richard durand dubois moreau laurent simon michel lefebvre
leroy roux david bertrand morel fournier girard bonnet dupont lambert fontaine rousseau vincent
muller lefevre faure andre mercier blanc guerin boyer garnier chevalier francois legrand gauthier
garcia perrin robin clement morin nicolas henry roussel mathieu gautier masson marchand duval
denis dumont marie lemaire noel meyer dufour meunier brun blanchard giraud joly riviere lucas
brunet gaillard barbier arnaud martinez gerard roche renard schmitt roy leroux colin vidal caron
picard roger fabre aubert lemoine renaud dumas lacroix olivier philippe bourgeois pierre benoit
rey leclerc payet rolland leclercq guillaume lecomte lopez jean dupuy guillot hubert berger
carpentier sanchez dupuis moulin louis deschamps huet vasseur perez boucher fleury royer klein
jacquet adam paris poirier marty aubry guyot carre charles renault charpentier menard maillard
baron bertin bailly herve schneider fernandez collet leger bouvier julien prevost millet perrot
daniel cousin germain breton besson langlois remy pelletier leveque perrier leblanc barre lebrun
marchal weber mallet hamon boulanger jacob monnier michaud rodriguez guichard gillet etienne
grondin poulain tessier chevallier collin chauvin bouvet gay lemaitre benard marechal humbert
reynaud antoine hoarau perret barthelemy cordier pichon lejeune gilbert lamy delaunay pasquier
carlier laporte nguyen tran pham hoang huynh phan dang bui ngo duong dos santos silva ferreira
pereira martins rodrigues oliveira costa gomes alves lopes gonzalez hernandez cohen levy
""".split())
PRENOMS_COURANTS = frozenset("""
jean pierre michel philippe alain nicolas christophe patrick christian daniel frederic laurent
eric stephane olivier david sebastien julien thierry pascal francois bernard jacques vincent
dominique thomas gilles didier antoine marc alexandre guillaume maxime romain jerome bruno
serge claude andre rene paul louis henri yves gerard marie nathalie isabelle sylvie catherine
sophie christine valerie sandrine francoise veronique celine stephanie anne laurence martine
monique nicole caroline julie aurelie emilie camille claire helene elodie audrey sarah laura
pauline charlotte lucie manon emma alice chloe florence agnes brigitte corinne patricia
virginie delphine karine annie josiane jacqueline denise genevieve elisabeth elizabeth
jeanne cecile beatrice mathilde marion juliette anais morgane benoit cedric damien fabrice
franck herve jeremy jonathan kevin ludovic mathieu matthieu mickael raphael remi samuel simon
fabien arnaud adrien hugo lucas leo jules arthur gabriel louise lea ines
""".split())


def mots_forts(nom: str, communes=()) -> set[str]:
    """Les mots du nom qui distinguent VRAIMENT ce cabinet : « TOULOUSE IMMOBILIER » → rien,
    « ESPAGNO ET ASSOCIES » → {« espagno »}, « GILLES SOREL » → {« sorel »}."""
    lieux = set(LIEUX)
    for commune in communes or ():
        lieux |= set(re.findall(r"[a-z0-9]+", simplifier(commune or "")))
    return {m for m in mots_distinctifs(nom)
            if len(m) >= 4 and not m.isdigit() and m not in lieux and m not in MOTS_COURANTS
            and m not in NOMS_COURANTS and m not in PRENOMS_COURANTS}
