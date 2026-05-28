# General Scraper API

API ligera para extraer contenido de plataformas web sin navegadores ni cookies.  
Diseñada para usarse como **servidor externo desde n8n** y desplegarse fácilmente en cualquier VPS con Docker.

## Soporte actual

| Plataforma | Endpoint                | Método            |
| ---------- | ----------------------- | ----------------- |
| Facebook   | `/scrape/facebook`      | Googlebot SSR     |
| *(por venir)* | Cualquier sitio      | Añadiendo un router en `app/api/` |

---

## Cómo funciona

El scraper de Facebook se hace pasar por **Googlebot** (User-Agent de crawler).  
Facebook devuelve una versión *server-side rendered* completa del post, con todo el
contenido embebido en JSON dentro del HTML. Sin JavaScript, sin login, sin cookies.

Como fallback también prueba la versión móvil ligera (`mbasic`) y la librería
[facebook-scraper](https://github.com/kevinzg/facebook-scraper) (opcional).

---

## Estructura del proyecto

```
general_scraper/
├── main.py                  # App FastAPI, CORS, tags OpenAPI
├── app/
│   ├── api/                 # Routers (endpoints expuestos)
│   │   ├── __init__.py      #   Agrupa todos los routers
│   │   └── facebook.py      #   GET/POST /scrape/facebook
│   ├── schemas/             # Modelos Pydantic (OpenAPI)
│   │   └── facebook.py      #   Request/Response con ejemplos
│   └── services/            # Lógica de scraping
│       └── fb_scraper.py    #   Scraper de Facebook (Googlebot SSR)
├── Dockerfile
├── Makefile
└── pyproject.toml
```

---

## Instalación

### Requisitos

- Python 3.13+
- pip

### Local

```bash
git clone <repo>
cd general_scraper

# Opción 1: solo deps esenciales
pip install fastapi uvicorn requests beautifulsoup4

# Opción 2: con fallback facebook-scraper
pip install fastapi uvicorn requests beautifulsoup4 facebook-scraper lxml-html-clean

# O usando el Makefile
make install
```

### Docker

```bash
make build      # docker build -t general-scraper .
make docker-run # docker run --rm -p 8000:8000 general-scraper
```

### Coolify

El proyecto incluye un `Dockerfile` en la raíz. Coolify lo detecta automáticamente.
Solo necesitas apuntar al repositorio y configurar la variable `PORT` si quieres
un puerto distinto al 8000.

---

## Uso

### Iniciar el servidor

```bash
make dev          # desarrollo con hot reload en :8000
make run          # producción en :8000
# o
python main.py
```

Abre `http://localhost:8000/docs` para ver la documentación interactiva (Swagger UI)
con todos los esquemas y ejemplos.

### Endpoints

#### `GET /`

Health check. Responde `{"status": "ok", "service": "General Scraper API"}`.

#### `POST /scrape/facebook`

Scrapea un post público de Facebook.

```bash
curl -X POST http://localhost:8000/scrape/facebook \
  -H "Content-Type: application/json" \
  -d '{"url": "https://www.facebook.com/share/p/1BUyba9aRW/"}'
```

#### `GET /scrape/facebook?url=...`

Igual que POST, pero con query param. Útil para pruebas rápidas.

```bash
curl "http://localhost:8000/scrape/facebook?url=https://www.facebook.com/share/p/1BUyba9aRW/"
```

### Respuesta

```json
{
  "original_url": "https://www.facebook.com/share/p/1BUyba9aRW/",
  "resolved_url": "https://www.facebook.com/share/p/1BUyba9aRW/",
  "data": {
    "post_id": "123456789012345",
    "url": "https://www.facebook.com/share/p/1BUyba9aRW/",
    "author": "Autor Ejemplo",
    "author_url": "https://www.facebook.com/123456789",
    "text": "Texto completo del post...",
    "text_truncated": false,
    "timestamp": "2025-01-15T18:30:00+00:00",
    "likes": 42,
    "comments_count": 5,
    "comments": [
      {
        "text": "¡Qué interesante!",
        "author": "Comentarista Uno",
        "timestamp": "2025-01-15T19:00:00+00:00"
      }
    ],
    "shares": 3,
    "images": ["https://example.com/photo.jpg"],
    "videos": [],
    "post_type": "article",
    "method": "googlebot",
    "error": null
  }
}
```

---

## Integración con n8n

Este proyecto está pensado para actuar como **servidor HTTP externo** dentro de un
workflow de n8n. El flujo típico es:

1. Un trigger recibe una URL (webhook, form, chat, etc.)
2. Un nodo **HTTP Request** llama a `POST /scrape/facebook`
3. Los datos se procesan en nodos posteriores (filtros, notificaciones, base de datos, etc.)

### Configuración del nodo HTTP Request en n8n

| Campo     | Valor                                                |
| --------- | ---------------------------------------------------- |
| Method    | POST                                                 |
| URL       | `http://general-scraper:8000/scrape/facebook`        |
| Headers   | `Content-Type: application/json`                     |
| Body      | `{ "url": "https://www.facebook.com/share/p/XXXXX" }`|

El body puede usar expresiones de n8n para inyectar la URL desde un nodo anterior:

```json
{
  "url": "{{ $json.url }}"
}
```

### Parseo de la respuesta en n8n

Los datos del post quedan accesibles en `$json.data`:

```
{{ $json.data.author }}        → nombre del autor
{{ $json.data.text }}          → texto completo del post
{{ $json.data.likes }}         → número de reacciones
{{ $json.data.images[0] }}     → primera imagen
{{ $json.data.comments_count }} → total de comentarios
```

Puedes usar un nodo **Item Lists** para iterar sobre `$json.data.comments` o
`$json.data.images`.

---

## Añadir un nuevo scraper

El proyecto está diseñado para extenderse con nuevos scrapers. Solo necesitas
3 archivos:

1. **`app/services/tu_scraper.py`** — la función principal que recibe una URL
   y devuelve un dict con los datos extraídos.

2. **`app/schemas/tu_plataforma.py`** — modelos Pydantic con la respuesta
   esperada (para que aparezca en la documentación OpenAPI).

3. **`app/api/tu_plataforma.py`** — router de FastAPI con los endpoints
   `POST` y `GET`.

4. Registra el router en **`app/api/__init__.py`**:

```python
from app.api.mi_plataforma import router as mi_router
api_router.include_router(mi_router)
```

Y añade el tag en **`main.py`** para que aparezca en los docs.

---

## Comandos Makefile

| Comando          | Descripción                                    |
| ---------------- | ---------------------------------------------- |
| `make help`      | Lista todos los comandos                       |
| `make install`   | Instala dependencias                           |
| `make dev`       | Servidor con hot reload (`:8000`)              |
| `make run`       | Servidor producción                            |
| `make build`     | Construye imagen Docker                        |
| `make docker-run`| Ejecuta contenedor en `:8000`                  |
| `make clean`     | Limpia `__pycache__` y `.pyc`                  |

El puerto se puede sobrescribir: `make dev PORT=3000`

---

## Despliegue en Coolify

1. Conecta tu repositorio Git a Coolify
2. Coolify detecta el `Dockerfile` automáticamente
3. Configura la variable de entorno `PORT` si necesitas un puerto distinto al `8000`
4. Despliega. La API estará disponible en `http://<tu-dominio>/docs`
