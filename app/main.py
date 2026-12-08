"""Serveur web local : une adresse par écran."""

from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.donnees_fictives import CABINETS, FIABILITES, STATUTS, trouver_cabinet

DOSSIER = Path(__file__).parent

app = FastAPI(title="Prospecteur Charlie", docs_url=None, redoc_url=None)
app.mount("/static", StaticFiles(directory=DOSSIER / "static"), name="static")
templates = Jinja2Templates(directory=DOSSIER / "templates")
# Rendus disponibles dans tous les gabarits
templates.env.globals["FIABILITES"] = FIABILITES
templates.env.globals["STATUTS"] = STATUTS


def afficher(request: Request, gabarit: str, menu: str, **donnees) -> HTMLResponse:
    """Affiche un écran ; `menu` indique l'entrée du menu à surligner."""
    return templates.TemplateResponse(
        request, gabarit, {"menu": menu, **donnees}
    )


@app.get("/", response_class=HTMLResponse)
def nouvelle_recherche(request: Request):
    return afficher(request, "nouvelle_recherche.html", "recherche")


@app.get("/recherche-en-cours", response_class=HTMLResponse)
def recherche_en_cours(request: Request):
    return afficher(request, "recherche_en_cours.html", "recherche")


@app.get("/prescripteurs", response_class=HTMLResponse)
def prescripteurs(request: Request):
    return afficher(request, "prescripteurs.html", "prescripteurs", cabinets=CABINETS)


@app.get("/cabinet/{cabinet_id}", response_class=HTMLResponse)
def fiche_cabinet(request: Request, cabinet_id: int):
    cabinet = trouver_cabinet(cabinet_id)
    if cabinet is None:
        raise HTTPException(status_code=404, detail="Cabinet introuvable")
    return afficher(request, "cabinet.html", "prescripteurs", cabinet=cabinet)


@app.get("/reglages", response_class=HTMLResponse)
def reglages(request: Request):
    return afficher(request, "reglages.html", "reglages")
