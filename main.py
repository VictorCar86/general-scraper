import os

from dotenv import load_dotenv

load_dotenv()

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import api_router

tags_metadata = [
    {
        "name": "Facebook",
        "description": "Endpoints para scrapear posts públicos de Facebook sin navegador ni cookies.",
    },
]

app = FastAPI(
    title="General Scraper API",
    description=(
        "API para extraer contenido de plataformas web sin necesidad de navegadores. "
        "Usa técnicas de server-side rendering y User-Agent spoofing para obtener "
        "datos estructurados de posts públicos."
    ),
    version="0.1.0",
    openapi_tags=tags_metadata,
    docs_url="/docs",
    redoc_url="/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router)


@app.get("/", tags=["Health"])
async def root():
    return {"status": "ok", "service": "General Scraper API"}


if __name__ == "__main__":
    import uvicorn

    port = int(os.environ.get("PORT", 8013))
    uvicorn.run("main:app", host="0.0.0.0", port=port, reload=True)
