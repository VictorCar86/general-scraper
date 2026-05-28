from pydantic import BaseModel, Field


class Comment(BaseModel):
    """Comentario extraído del post."""

    text: str = Field(..., description="Contenido del comentario")
    author: str | None = Field(None, description="Nombre del autor del comentario")
    timestamp: str | None = Field(
        None, description="Fecha del comentario en formato ISO 8601"
    )


class PostData(BaseModel):
    """Datos extraídos de un post de Facebook."""

    post_id: str | None = Field(None, description="ID único del post")
    url: str | None = Field(None, description="URL canónica del post")
    author: str | None = Field(None, description="Nombre del autor de la publicación")
    author_url: str | None = Field(
        None, description="URL del perfil del autor en Facebook"
    )
    text: str | None = Field(None, description="Texto completo del post")
    text_truncated: bool = Field(
        False, description="Indica si el texto fue truncado (OG:description parcial)"
    )
    timestamp: str | None = Field(
        None, description="Fecha de publicación en formato ISO 8601"
    )
    likes: int | None = Field(
        None, description="Número de reacciones (likes, loves, etc.)"
    )
    comments_count: int | None = Field(None, description="Número total de comentarios")
    comments: list[Comment] = Field(
        default_factory=list, description="Lista de comentarios extraídos"
    )
    shares: int | None = Field(
        None, description="Número de veces que se compartió el post"
    )
    images: list[str] = Field(
        default_factory=list, description="URLs de las imágenes del post"
    )
    videos: list[str] = Field(
        default_factory=list, description="URLs de los videos del post"
    )
    post_type: str | None = Field(
        None, description="Tipo de publicación (article, video, photo, etc.)"
    )
    method: str = Field(
        "googlebot", description="Método de scraping que obtuvo los datos"
    )
    error: str | None = Field(None, description="Mensaje de error si el scraping falló")


class ScrapeResponse(BaseModel):
    """Respuesta completa del endpoint de scraping."""

    original_url: str = Field(..., description="URL original solicitada por el cliente")
    resolved_url: str | None = Field(
        None, description="URL final tras seguir redirecciones"
    )
    data: PostData = PostData()

    model_config = {
        "json_schema_extra": {
            "example": {
                "original_url": "https://www.facebook.com/share/p/1BUyba9aRW/",
                "resolved_url": "https://www.facebook.com/share/p/1BUyba9aRW/",
                "data": {
                    "post_id": "123456789012345",
                    "url": "https://www.facebook.com/share/p/1BUyba9aRW/",
                    "author": "Autor Ejemplo",
                    "author_url": "https://www.facebook.com/123456789",
                    "text": "Este es el texto completo del post...",
                    "text_truncated": False,
                    "timestamp": "2025-01-15T18:30:00+00:00",
                    "likes": 42,
                    "comments_count": 5,
                    "comments": [
                        {
                            "text": "¡Qué interesante!",
                            "author": "Comentarista Uno",
                            "timestamp": "2025-01-15T19:00:00+00:00",
                        }
                    ],
                    "shares": 3,
                    "images": ["https://example.com/photo.jpg"],
                    "videos": [],
                    "post_type": "article",
                    "method": "googlebot",
                    "error": None,
                },
            }
        }
    }
