from fastapi import APIRouter, Query
from pydantic import BaseModel, Field

from app.schemas.facebook import ScrapeResponse
from app.services.fb_scraper import scrape_facebook_post

router = APIRouter(prefix="/scrape", tags=["Facebook"])


class ScrapeRequest(BaseModel):
    url: str = Field(
        ...,
        description="URL del post de Facebook a scrapear",
        examples=["https://www.facebook.com/share/p/1BUyba9aRW/"],
    )


@router.post(
    "/facebook",
    response_model=ScrapeResponse,
    summary="Scrapea un post de Facebook",
    description=(
        "Extrae el contenido completo de un post público de Facebook sin necesidad de "
        "navegador, cookies ni inicio de sesión. Soporta URLs normales y del tipo /share/p/."
    ),
)
def scrape_facebook(request: ScrapeRequest):
    return scrape_facebook_post(request.url)


@router.get(
    "/facebook",
    response_model=ScrapeResponse,
    summary="Scrapea un post de Facebook (GET)",
    description=(
        "Igual que el endpoint POST, pero acepta la URL como query parameter. "
        "Útil para pruebas rápidas desde el navegador."
    ),
)
def scrape_facebook_get(
    url: str = Query(..., description="URL del post de Facebook a scrapear"),
):
    return scrape_facebook_post(url)
