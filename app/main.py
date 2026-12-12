"""Serveur web local : une adresse par écran, et de petites adresses /api pour les boutons.

Tout est lu et écrit dans la base SQLite de l'ordinateur du CGP. La recherche
tourne en arrière-plan (app/moteur.py) ; l'écran 2 suit son avancement.

Sécurité (application locale) : seules les demandes venant de l'application
elle-même sont acceptées (en-têtes Host et Origin contrôlés, JSON obligatoire
pour modifier), pour qu'un autre site ouvert dans le navigateur ne puisse rien
modifier.
"""

import json
import sqlite3
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import Body, FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app import base as B
from app import cgp, metiers_perso, prospects, reglages, specialites_perso
from app.liens import liens_voir
from app.contexte import NON_PUBLIE, fiche
from app.moteur import Moteur, avancement
from app.registre import metiers as M
from app.registre.client import ErreurRegistre
from app.registre.recherche import estimer
from app.selection import candidats

DOSSIER = Path(__file__).parent
HOTES_LOCAUX = {"127.0.0.1", "localhost", "testserver"}

app = FastAPI(title="Prospecteur Charlie", docs_url=None, redoc_url=None, openapi_url=None)
app.mount("/static", StaticFiles(directory=DOSSIER / "static"), name="static")
templates = Jinja2Templates(directory=DOSSIER / "templates")
# Les deux groupes de cibles, libellés en un seul endroit (app/registre/metiers.py)
templates.env.globals["GROUPES"] = [{"titre": M.GROUPES[t], "court": M.GROUPES_COURTS[t], "explication": M.EXPLICATIONS[t]}
                                    for t in (M.PRESCRIPTEUR, M.CLIENT_DIRECT)]
templates.env.globals["STATUTS"] = prospects.STATUTS
templates.env.globals["NON_PUBLIE"] = NON_PUBLIE

app.state.chemin_base = None     # None : dossier de données choisi dans les réglages (ou donnees/)
app.state.dependances = None     # remplacé dans les tests (aucun appel réseau)
app.state.moteur = Moteur()


def chemin_base() -> Path:
    return Path(app.state.chemin_base) if app.state.chemin_base else reglages.chemin_base()


@contextmanager
def base():
    connexion = B.ouvrir_base(chemin_base())
    try:
        metiers_perso.charger(connexion)
        yield connexion
    finally:
        connexion.close()


@app.middleware("http")
async def seulement_depuis_l_application(request: Request, call_next):
    hote = (request.headers.get("host") or "").rsplit(":", 1)[0].strip("[]")
    if hote not in HOTES_LOCAUX:
        return JSONResponse({"erreur": "Adresse non autorisée."}, status_code=403)
    if request.method not in ("GET", "HEAD"):
        origine = request.headers.get("origin")
        if origine and (urlsplit(origine).hostname or "") not in HOTES_LOCAUX:
            return JSONResponse({"erreur": "Demande refusée : elle ne vient pas de l'application."},
                                status_code=403)
        if not (request.headers.get("content-type") or "").startswith("application/json"):
            return JSONResponse({"erreur": "Demande refusée."}, status_code=415)
    return await call_next(request)


def afficher(request: Request, gabarit: str, menu: str, **donnees) -> HTMLResponse:
    """Affiche un écran ; `menu` indique l'entrée du menu à surligner."""
    return templates.TemplateResponse(request, gabarit, {"menu": menu, **donnees})


def erreur(message: str, statut: int = 400) -> JSONResponse:
    return JSONResponse({"erreur": message}, status_code=statut)


def _dep(nom: str):
    dep = app.state.dependances
    return getattr(dep, nom) if dep else None


# ---------- Écran 1 : nouvelle recherche ----------

@app.get("/", response_class=HTMLResponse)
def nouvelle_recherche(request: Request):
    with base() as connexion:
        r = reglages.lire_tout(connexion)
        mes_specialites = specialites_perso.lister(connexion)
        correspondance = specialites_perso.correspondance(connexion)
    specialites = [n for n in r.get("specialites") or [] if n in correspondance]
    cibles = [{"metier": c.metier, "nom": c.libelle, "groupe": c.groupe, "cochee": c.proposee,
               "raison": ", ".join(c.raisons), "perso": c.perso}
              for c in cgp.cibles_proposees(specialites, correspondance)]
    return afficher(
        request, "nouvelle_recherche.html", "recherche",
        site_cgp=r.get("site_cabinet") or "",
        ville=r.get("derniere_ville") or r.get("ville_cabinet") or "",
        specialites=[{"nom": n, "cochee": n in specialites, "perso": False} for n in cgp.NOMS_SPECIALITES]
                    + [{"nom": s["nom"], "cochee": s["nom"] in specialites, "perso": True, "id": s["id"]}
                       for s in mes_specialites],
        cibles=cibles, correspondance=correspondance, par_defaut=list(cgp.PAR_DEFAUT),
        en_cours=app.state.moteur.en_cours(),
    )


# ---------- Spécialités ajoutées par le CGP ----------

@app.post("/api/mes-specialites")
def ajouter_specialite(donnees: dict = Body(...)):
    cibles = donnees.get("cibles")
    with base() as connexion:
        try:
            s = specialites_perso.ajouter(connexion, str(donnees.get("nom") or ""),
                                          cibles if isinstance(cibles, list) else [])
        except specialites_perso.ErreurSpecialite as e:
            return erreur(str(e))
    return {"specialite": s}


@app.delete("/api/mes-specialites/{identifiant}")
def supprimer_specialite(identifiant: int):
    with base() as connexion:
        nom = specialites_perso.supprimer(connexion, identifiant)
        if nom is None:
            return erreur("Spécialité inconnue.", 404)
    return {"supprime": nom}


# ---------- Métiers ajoutés par le CGP ----------

@app.get("/api/activites")
def activites_officielles(q: str = ""):
    """Activités officielles (NAF) qui correspondent au mot tapé. Aucune requête sur internet."""
    with base() as connexion:
        return {"activites": metiers_perso.chercher_activites(connexion, q[:60])}


@app.post("/api/metiers")
def ajouter_metier(donnees: dict = Body(...)):
    codes = donnees.get("codes")
    with base() as connexion:
        try:
            m = metiers_perso.ajouter(connexion, str(donnees.get("nom") or ""),
                                      codes if isinstance(codes, list) else [], str(donnees.get("groupe") or ""))
        except metiers_perso.ErreurMetier as e:
            return erreur(str(e))
    return {"metier": metiers_perso.en_dict(m),
            "cible": {"metier": m.cle, "nom": m.nom, "groupe": M.GROUPES[m.groupe], "cochee": True,
                      "raison": "ajouté par vous", "perso": True}}


@app.delete("/api/metiers/{cle}")
def supprimer_metier(cle: str):
    with base() as connexion:
        if not metiers_perso.supprimer(connexion, cle):
            return erreur("Métier inconnu.", 404)
    return {"supprime": cle}


@app.post("/api/cgp/lire")
async def lire_site_du_cgp(donnees: dict = Body(...)):
    url = str(donnees.get("url") or "").strip()
    lecture = await cgp.lire_site_cgp(url, transport=_dep("transport_sites"), politesse=_dep("politesse"))
    if lecture.statut != "lu":
        return erreur(f"Votre site n'a pas pu être lu ({lecture.statut}). Cochez vos spécialités à la main.")
    noms = [s.nom for s in lecture.specialites]
    with base() as connexion:
        reglages.ecrire(connexion, "site_cabinet", lecture.url)
        reglages.ecrire(connexion, "specialites", json.dumps(noms, ensure_ascii=False))
    return {"url": lecture.url, "pages": lecture.pages,
            "specialites": [{"nom": s.nom, "extrait": s.extrait, "page": s.source_url} for s in lecture.specialites]}


@app.post("/api/specialites")
def enregistrer_specialites(donnees: dict = Body(...)):
    with base() as connexion:
        connues = set(cgp.NOMS_SPECIALITES) | set(specialites_perso.noms(connexion))
        noms = [n for n in donnees.get("specialites") or [] if n in connues]
        reglages.ecrire(connexion, "specialites", json.dumps(noms, ensure_ascii=False))
    return {"specialites": noms}


def _metiers(valeur) -> list[str]:
    metiers = [m for m in (valeur if isinstance(valeur, list) else str(valeur or "").split(",")) if m]
    inconnus = [m for m in metiers if m not in M.METIERS]
    if inconnus:
        raise ValueError(f"Métier inconnu : {', '.join(map(str, inconnus))}")
    return metiers


@app.get("/api/estimation")
async def estimation(ville: str, rayon: int, metiers: str = ""):
    try:
        liste = _metiers(metiers)
        if not liste:
            return {"nombre": 0, "ville": ville, "par_metier": {}}
        with base() as connexion:
            resultat = await estimer(connexion, ville, rayon, liste, transport=_dep("transport_api"),
                                     rythme=_dep("rythme_api"))
    except (ValueError, ErreurRegistre) as e:
        return erreur(str(e))
    return {"nombre": resultat.nombre, "ville": resultat.ville, "par_metier": resultat.par_metier}


@app.post("/api/recherches")
def lancer(donnees: dict = Body(...)):
    try:
        metiers = _metiers(donnees.get("metiers"))
        rayon = int(donnees.get("rayon") or 0)
    except (ValueError, TypeError) as e:
        return erreur(str(e))
    ville = str(donnees.get("ville") or "").strip()
    if not metiers:
        return erreur("Cochez au moins une cible.")
    if not ville:
        return erreur("Indiquez une ville.")
    if rayon not in (10, 20, 30, 50):
        return erreur("Rayon possible : 10, 20, 30 ou 50 km.")
    if app.state.moteur.en_cours():
        return erreur("Une recherche est déjà en cours : attendez la fin ou arrêtez-la.", 409)
    with base() as connexion:
        reglages.ecrire(connexion, "derniere_ville", ville)
    travail = app.state.moteur.lancer(chemin_base(), ville, rayon, metiers,
                                      afficher_refus=donnees.get("afficher_refus") is True,
                                      dependances=app.state.dependances)
    return {"numero": travail.numero}


@app.post("/api/recherches/{recherche_id}/plus")
def cent_cinquante_de_plus(recherche_id: int, donnees: dict = Body(default={})):
    with base() as connexion:
        ligne = connexion.execute("SELECT ville, rayon_km, metiers FROM recherches WHERE id = ?",
                                  (recherche_id,)).fetchone()
    if ligne is None:
        return erreur("Recherche inconnue.", 404)
    if app.state.moteur.en_cours():
        return erreur("Une recherche est déjà en cours : attendez la fin ou arrêtez-la.", 409)
    travail = app.state.moteur.lancer(chemin_base(), ligne["ville"], ligne["rayon_km"], json.loads(ligne["metiers"]),
                                      afficher_refus=donnees.get("afficher_refus") is True,
                                      dependances=app.state.dependances, recherche_id=recherche_id)
    return {"numero": travail.numero}


# ---------- Écran 2 : recherche en cours ----------

@app.get("/recherche-en-cours", response_class=HTMLResponse)
def recherche_en_cours(request: Request, n: int | None = None):
    moteur = app.state.moteur
    if n is not None:
        travail = moteur.travaux.get(n)
    else:
        travail = moteur.en_cours() or (moteur.travaux[max(moteur.travaux)] if moteur.travaux else None)
    if travail is None:
        return RedirectResponse("/", status_code=303)
    with base() as connexion:
        etat = avancement(connexion, travail)
    libelles = ", ".join(cgp.libelle_cible(m) for m in travail.metiers)
    return afficher(request, "recherche_en_cours.html", "recherche", etat=etat, libelles=libelles)


@app.get("/api/recherches/{numero}")
def etat_recherche(numero: int):
    travail = app.state.moteur.travaux.get(numero)
    if travail is None:
        return erreur("Recherche inconnue.", 404)
    with base() as connexion:
        return avancement(connexion, travail)


@app.post("/api/recherches/{numero}/arreter")
def arreter(numero: int):
    travail = app.state.moteur.travaux.get(numero)
    if travail is None:
        return erreur("Recherche inconnue.", 404)
    travail.arreter()
    return {"etat": "arrêt demandé"}


# ---------- Écran 3 : mes prospects ----------

@app.get("/prospects", response_class=HTMLResponse)
def page_prospects(request: Request):
    with base() as connexion:
        cabinets = prospects.liste(connexion)
        caches = prospects.caches_par_les_regles(connexion)
        derniere = connexion.execute(
            "SELECT id, ville, rayon_km, metiers FROM recherches ORDER BY id DESC LIMIT 1").fetchone()
        restants = 0
        if derniere:
            deja = {r[0] for r in connexion.execute("SELECT siren FROM selections WHERE recherche_id = ?",
                                                    (derniere["id"],))}
            restants = sum(1 for c in candidats(connexion, derniere["id"], json.loads(derniere["metiers"]))
                           if c.siren not in deja)
    return afficher(request, "prospects.html", "prospects", cabinets=cabinets, caches=caches,
                    derniere=dict(derniere) if derniere else None, restants=restants,
                    en_cours=app.state.moteur.en_cours())


# ---------- Écran 4 : fiche d'un cabinet ----------

@app.get("/cabinet/{siren}", response_class=HTMLResponse)
def fiche_cabinet(request: Request, siren: str):
    with base() as connexion:
        try:
            f = fiche(connexion, siren)
        except KeyError:
            raise HTTPException(status_code=404, detail="Cabinet introuvable") from None
        suivi = prospects.lire_suivi(connexion, siren)
        ligne = connexion.execute(
            "SELECT opposition_prospection, source_url FROM cabinets WHERE siren = ?", (siren,)).fetchone()
        commune = connexion.execute("SELECT commune, adresse FROM etablissements WHERE siren = ? "
                                    "ORDER BY distance_km LIMIT 1", (siren,)).fetchone()
        ville = commune[0] if commune else None
        decideur = next((p for p in f.personnes if p.decideur), None)
        liens = liens_voir(f.nom, f.categorie, ville, adresse=commune[1] if commune else None)
        site = connexion.execute("SELECT source, raison FROM sites WHERE siren = ?", (siren,)).fetchone()
        avertissement_site = site["raison"] if site and site["source"] == prospects.SOURCE_INDIQUE \
            and (site["raison"] or "").startswith("Attention") else ""
        liens_personnes = {p.nom_affiche: liens_voir(f.nom, f.categorie, ville, personne=p.nom_affiche)
                           for p in f.personnes}
    return afficher(request, "cabinet.html", "prospects", f=f, suivi=suivi,
                    metier=prospects.metier_affiche(f.categorie),
                    type_affiche=M.GROUPES_COURTS[f.type_cible],
                    refus=ligne["opposition_prospection"] == 1, fiche_registre=ligne["source_url"],
                    couleur=prospects.couleur, liens=liens, liens_personnes=liens_personnes, decideur=decideur,
                    avertissement_site=avertissement_site)


@app.put("/api/cabinets/{siren}/suivi")
def changer_suivi(siren: str, donnees: dict = Body(...)):
    with base() as connexion:
        try:
            prospects.changer_suivi(connexion, siren, str(donnees.get("statut") or ""), donnees.get("date_rdv"))
        except KeyError:
            return erreur("Cabinet introuvable.", 404)
        except ValueError as e:
            return erreur(str(e))
        return prospects.lire_suivi(connexion, siren)


@app.put("/api/cabinets/{siren}/saisie")
def saisir(siren: str, donnees: dict = Body(...)):
    with base() as connexion:
        try:
            return prospects.saisir(connexion, siren, str(donnees.get("champ") or ""), str(donnees.get("valeur") or ""))
        except KeyError:
            return erreur("Cabinet introuvable.", 404)
        except ValueError as e:
            return erreur(str(e))


@app.post("/api/cabinets/{siren}/saisie-rapide")
def saisie_rapide(siren: str, donnees: dict = Body(...)):
    """Tableau « Mes prospects » : le CGP colle un téléphone, un e-mail ou un site ; on devine lequel."""
    valeur = str(donnees.get("valeur") or "").strip()
    if not valeur:
        return erreur("Collez un téléphone, un e-mail ou un site.")
    champ = prospects.deviner_champ(valeur)
    with base() as connexion:
        try:
            prospects.saisir(connexion, siren, champ, valeur)
        except KeyError:
            return erreur("Cabinet introuvable.", 404)
        except ValueError as e:
            return erreur(str(e))
        lignes = prospects.liste(connexion, siren=siren)
    return {"champ": champ, "ligne": lignes[0] if lignes else None}


@app.post("/api/cabinets/{siren}/lire-site")
async def lire_site(siren: str):
    """Lit le site que le CGP a saisi pour ce cabinet (robots.txt, 6 pages, politesse)."""
    from app.lecture.lecture_sites import lire_site_indique
    dep = app.state.dependances
    with base() as connexion:
        saisi = prospects.lire_saisies(connexion, siren).get("site")
        if not saisi:
            return erreur("Saisissez d'abord le site du cabinet.")
        try:
            resultat = await lire_site_indique(
                connexion, siren, saisi["valeur"],
                transport_sites=dep.transport_sites if dep else None, politesse=dep.politesse if dep else None)
        except KeyError:
            return erreur("Cabinet introuvable.", 404)
        lignes = prospects.liste(connexion, siren=siren)
    if resultat.statut != "lu":
        message = f"Site non lu : {resultat.statut}."
    else:
        message = (f"Site lu : {resultat.telephones} téléphone{'s' if resultat.telephones > 1 else ''}, "
                   f"{resultat.emails} e-mail{'s' if resultat.emails > 1 else ''}, "
                   f"{resultat.decideurs} décideur{'s' if resultat.decideurs > 1 else ''}.")
    return {"statut": resultat.statut, "message": message, "avertissement": resultat.avertissement,
            "ligne": lignes[0] if lignes else None}


@app.post("/api/cabinets/{siren}/notes")
def ajouter_note(siren: str, donnees: dict = Body(...)):
    with base() as connexion:
        try:
            return prospects.ajouter_note(connexion, siren, str(donnees.get("texte") or ""))
        except KeyError:
            return erreur("Cabinet introuvable.", 404)
        except ValueError as e:
            return erreur(str(e))


@app.delete("/api/cabinets/{siren}/notes/{note_id}")
def supprimer_note(siren: str, note_id: int):
    with base() as connexion:
        prospects.supprimer_note(connexion, siren, note_id)
    return {"ok": True}


@app.delete("/api/cabinets/{siren}")
def supprimer_cabinet(siren: str, donnees: dict = Body(default={})):
    if donnees.get("confirmation") is not True:
        return erreur("Confirmation manquante.")
    with base() as connexion:
        try:
            prospects.supprimer_cabinet(connexion, siren)
        except KeyError:
            return erreur("Cabinet introuvable.", 404)
    return {"ok": True}


# ---------- Écran 5 : réglages ----------

@app.get("/reglages", response_class=HTMLResponse)
def page_reglages(request: Request):
    with base() as connexion:
        etat = reglages.etat(connexion, chemin_base())
        etat["sans_suite"] = prospects.detail_sans_suite(connexion)
    return afficher(request, "reglages.html", "reglages", etat=etat)


@app.post("/api/reglages/cle/{nom}")
def enregistrer_cle(nom: str, donnees: dict = Body(...)):
    try:
        return reglages.enregistrer_cle(nom, str(donnees.get("cle") or ""))
    except (ValueError, RuntimeError) as e:
        return erreur(str(e))


@app.delete("/api/reglages/cle/{nom}")
def effacer_cle(nom: str):
    try:
        return reglages.effacer_cle(nom)
    except ValueError as e:
        return erreur(str(e))


@app.post("/api/reglages/cabinet")
def enregistrer_cabinet(donnees: dict = Body(...)):
    with base() as connexion:
        reglages.ecrire(connexion, "ville_cabinet", str(donnees.get("ville") or "").strip()[:100])
        reglages.ecrire(connexion, "site_cabinet", str(donnees.get("site") or "").strip()[:300])
    return {"ok": True}


@app.post("/api/reglages/dossier")
def changer_dossier(donnees: dict = Body(...)):
    if app.state.moteur.en_cours():
        return erreur("Attendez la fin de la recherche en cours.", 409)
    try:
        return reglages.changer_dossier(str(donnees.get("dossier") or ""), chemin_base())
    except (ValueError, OSError) as e:
        return erreur(str(e))


@app.post("/api/reglages/sauvegarde")
def sauvegarder(donnees: dict = Body(default={})):
    try:
        return reglages.sauvegarder(chemin_base())
    except (OSError, sqlite3.Error) as e:
        return erreur(f"Sauvegarde impossible : {e}")


@app.post("/api/reglages/ouvrir-dossier")
def ouvrir_dossier(donnees: dict = Body(default={})):
    return reglages.ouvrir_dossier(chemin_base())


@app.post("/api/reglages/sans-suite")
def supprimer_sans_suite(donnees: dict = Body(...)):
    if donnees.get("confirmation") is not True:
        return erreur("Confirmation manquante.")
    sirens = donnees.get("sirens")
    if not isinstance(sirens, list) or not all(isinstance(s, str) for s in sirens):
        return erreur("Liste des cabinets à supprimer manquante.")
    with base() as connexion:
        return {"supprimes": prospects.supprimer_sans_suite(connexion, seulement=sirens)}


@app.post("/api/reglages/plafond-reoon")
def changer_plafond_reoon(donnees: dict = Body(...)):
    with base() as connexion:
        try:
            return {"plafond_reoon": reglages.changer_plafond_reoon(connexion, donnees.get("plafond"))}
        except ValueError as e:
            return erreur(str(e))


# ---------- Export Excel ----------

@app.get("/export.xlsx")
def exporter():
    from app.export import classeur
    with base() as connexion:
        contenu = classeur(connexion)
    nom = f"prospects-{date.today().isoformat()}.xlsx"
    return Response(contenu, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="{nom}"'})
