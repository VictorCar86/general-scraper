"""
Scraper de posts de Facebook sin navegador.
Soporta URLs normales y URLs de tipo /share/p/...

Estrategia: usa User-Agent de Googlebot. Facebook sirve una version
server-side rendered completa (para SEO/indexacion) con todo el
contenido del post embebido en JSON dentro del HTML.
No requiere cookies, login, ni ejecucion de JavaScript.

Instalacion:
    pip install beautifulsoup4 requests

Opcional (fallback):
    pip install facebook-scraper lxml_html_clean

Uso:
    python fb_scraper.py <url> [--raw] [--print]
"""

import re
import sys
import json
import base64
from datetime import datetime, timezone

import requests
from bs4 import BeautifulSoup

GOOGLEBOT_HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)",
    "Accept": "text/html",
}

CURL_HEADERS = {
    "User-Agent": "curl/8.0",
    "Accept": "*/*",
}

MBASIC_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/125.0.0.0 Mobile Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.5",
}


def _mk_session(headers):
    s = requests.Session()
    s.headers.update(headers)
    return s


def _mk_result():
    return {
        "post_id": None,
        "url": None,
        "author": None,
        "author_url": None,
        "text": None,
        "text_truncated": False,
        "timestamp": None,
        "likes": None,
        "comments_count": None,
        "comments": [],
        "shares": None,
        "images": [],
        "videos": [],
        "post_type": None,
        "method": "googlebot",
        "error": None,
    }


def _parse_post_id(url):
    for pat in [
        r"story_fbid[=:](\d+)",
        r"/posts/[^/]*?(\d{10,})",
        r"/videos/(\d+)",
        r"/photos/[^/]+/(\d+)",
        r"/permalink/(\d+)",
        r"/(\d{15,})",
        r"/reel/(\d+)",
    ]:
        m = re.search(pat, url)
        if m:
            return m.group(1)
    return None


def _ts_to_iso(ts):
    """Convierte timestamp Unix (segundos) a string ISO 8601."""
    try:
        return datetime.fromtimestamp(int(ts), tz=timezone.utc).isoformat()
    except (ValueError, TypeError):
        return str(ts)


# ===================================================================
# Metodo principal: Googlebot SSR
# ===================================================================


def scrape_via_googlebot(url):
    """
    Descarga la pagina con User-Agent de Googlebot.
    Facebook sirve el contenido completo en SSR para indexacion.
    Extrae: texto, autor, fecha, comentarios, imagenes, etc.
    """
    result = _mk_result()
    result["method"] = "googlebot"

    session = _mk_session(GOOGLEBOT_HEADERS)
    try:
        resp = session.get(url, allow_redirects=True, timeout=20)
    except Exception as e:
        result["error"] = f"Error de conexion: {e}"
        return result

    if resp.status_code != 200:
        result["error"] = f"HTTP {resp.status_code}"
        return result

    html = resp.text
    soup = BeautifulSoup(html, "html.parser")
    result["url"] = resp.url

    # ---- 1. Extraer OG meta tags (titulo, descripcion, imagen, tipo) ----
    for meta in soup.find_all("meta"):
        prop = (meta.get("property") or meta.get("name") or "").strip().lower()
        content = (meta.get("content") or "").strip()
        if not content:
            continue
        if prop == "og:title":
            result["author"] = content
        elif prop == "og:url":
            result["url"] = content
        elif prop == "og:type":
            result["post_type"] = content
        elif prop == "og:image" and content.startswith("http"):
            result["images"].append(content)
        elif prop in ("article:published_time", "article:modified_time"):
            result["timestamp"] = content
        elif prop == "twitter:title" and not result["author"]:
            result["author"] = content

    # URL canonica
    canonical = soup.find("link", rel="canonical")
    if canonical:
        href = canonical.get("href", "")
        if href:
            result["url"] = href

    # Post ID desde URL
    result["post_id"] = _parse_post_id(result["url"] or resp.url)

    # ---- 2. Extraer del JSON embebido (contenido completo) ----
    _extract_from_json(html, result)

    # ---- 3. Fallback OG description ----
    if not result["text"]:
        for meta in soup.find_all("meta"):
            prop = (meta.get("property") or meta.get("name") or "").strip().lower()
            content = (meta.get("content") or "").strip()
            if prop in ("og:description", "description") and content:
                result["text"] = content
                result["text_truncated"] = content.endswith("...")
                break

    if not result["text"] and not result["author"]:
        result["error"] = "No se encontro contenido del post"
    elif result.get("text_truncated"):
        result["method"] = "googlebot (parcial: og:description truncado)"

    # Limpiar imagenes duplicadas
    seen = set()
    unique = []
    for img in result["images"]:
        if img not in seen:
            seen.add(img)
            unique.append(img)
    result["images"] = unique

    return result


def _extract_from_json(html, result):
    """
    Busca en el HTML los bloques JSON con los datos del post.
    Patrones clave de Facebook Comet SSR:
      - "story":{"message":{"text":"..."}}
      - "TextWithEntities","text":"..."
      - "comet_sections":{"content":{"story":...}}
      - author.name, created_time
    """

    # --- Buscar el bloque principal del story ---
    # Patron: "story":{"message":{"text":"..." se encuentra en varios lugares
    # con distintos niveles de anidacion.

    # Metodo 1: buscar "message":{"text":"..."} con suficiente contexto
    story_pattern = re.compile(
        r'"story"\s*:\s*\{.*?"message"\s*:\s*\{.*?"text"\s*:\s*"((?:[^"\\]|\\.)+)"',
        re.DOTALL,
    )
    match = story_pattern.search(html)
    if match:
        raw_text = match.group(1)
        text = _decode_json_string(raw_text)
        if text and len(text) > 20:
            result["text"] = text
            result["text_truncated"] = False

    # Metodo 2: patron "TextWithEntities","text":"..."
    if not result["text"] or len(result["text"]) < 50:
        t_pattern = re.compile(
            r'"TextWithEntities".*?"text"\s*:\s*"((?:[^"\\]|\\.)+)"',
            re.DOTALL,
        )
        for m in t_pattern.finditer(html):
            text = _decode_json_string(m.group(1))
            if text and len(text) > 100:
                result["text"] = text
                result["text_truncated"] = False
                break

    # --- Extraer author name desde JSON si no tenemos ---
    if not result["author"] or result["author"] == result.get("text", "")[:50]:
        author_pattern = re.compile(
            r'"actor"\s*:\s*\{.*?"name"\s*:\s*"((?:[^"\\]|\\.)*)"',
            re.DOTALL,
        )
        m = author_pattern.search(html)
        if m:
            result["author"] = _decode_json_string(m.group(1))
        if not result["author"]:
            ap = re.compile(
                r'"story"\s*:\s*\{.*?"author"\s*:\s*\{.*?"name"\s*:\s*"((?:[^"\\]|\\.)*)"',
                re.DOTALL,
            )
            m = ap.search(html)
            if m:
                result["author"] = _decode_json_string(m.group(1))
        if not result["author"]:
            # Buscar en el autor del story
            ap = re.compile(
                r'"story"\s*:\s*\{.*?"author"\s*:\s*\{.*?"name"\s*:\s*"([^"]+)"',
                re.DOTALL,
            )
            m = ap.search(html)
            if m:
                result["author"] = m.group(1)

    # --- Extraer author ID y URL ---
    author_id_pattern = re.compile(
        r'"author"\s*:\s*\{.*?"id"\s*:\s*"(\d{10,})"', re.DOTALL
    )
    m = author_id_pattern.search(html)
    if m:
        result["author_url"] = f"https://www.facebook.com/{m.group(1)}"

    # --- Timestamp ---
    ts_pattern = re.compile(r'"created_time"\s*:\s*(\d{10})')
    m = ts_pattern.search(html)
    if m:
        result["timestamp"] = _ts_to_iso(m.group(1))

    # --- Likes (reaction_count) ---
    rc_pattern = re.compile(r'"reaction_count"\s*:\s*(\d+)')
    m = rc_pattern.search(html)
    if m:
        result["likes"] = int(m.group(1))

    # --- Shares ---
    share_pattern = re.compile(r'"share_count"\s*:\s*(\d+)')
    m = share_pattern.search(html)
    if m:
        result["shares"] = int(m.group(1))

    # --- Comment count ---
    cc_pattern = re.compile(r'"comment_count"\s*:\s*(\d+)')
    m = cc_pattern.search(html)
    if m:
        result["comments_count"] = int(m.group(1))

    # --- Comentarios ---
    _extract_comments(html, result)

    # --- Story ID desde JSON ---
    sid_pattern = re.compile(r'"storyID"\s*:\s*"([A-Za-z0-9+/=]+)"')
    m = sid_pattern.search(html)
    if m:
        story_id_b64 = m.group(1)
        if not result["post_id"]:
            # Decodificar Base64 para extraer ID numerico
            try:
                decoded = base64.b64decode(story_id_b64).decode("utf-8")
                nums = re.findall(r"\d{10,}", decoded)
                if nums:
                    result["post_id"] = nums[-1]
            except Exception:
                result["post_id"] = story_id_b64

    # --- Imagenes extra (desde el JSON) ---
    img_pattern = re.compile(r'"image"\s*:\s*\{.*?"uri"\s*:\s*"([^"]+)"', re.DOTALL)
    for m in img_pattern.finditer(html):
        uri = m.group(1).replace("\\/", "/")
        if uri.startswith("http") and uri not in result["images"]:
            result["images"].append(uri)

    # --- Foto principal ---
    photo_pattern = re.compile(
        r'"photo"\s*:\s*\{.*?"image"\s*:\s*\{.*?"uri"\s*:\s*"([^"]+)"',
        re.DOTALL,
    )
    m = photo_pattern.search(html)
    if m:
        uri = m.group(1).replace("\\/", "/")
        if uri not in result["images"]:
            result["images"].insert(0, uri)

    # --- URL de preview ---
    url_pattern = re.compile(r'"url"\s*:\s*"((?:https?:)?\\?/\\?/[^"]+)"')
    for m in url_pattern.finditer(html):
        url_str = m.group(1).replace("\\/", "/")
        if url_str.startswith("http") and "facebook.com" not in url_str:
            # Es un link externo mencionado en el post
            pass  # podriamos anadirlo a result["links"]


def _extract_comments(html, result):
    """Extrae comentarios del JSON embebido."""
    comments = []

    # Buscar bloques de comentarios: "comment":{"body":{"text":"..."},"author":{"name":"..."},...}
    comment_pattern = re.compile(
        r'comment.*?"body"\s*:\s*\{.*?"text"\s*:\s*"((?:[^"\\]|\\.)+)"',
        re.DOTALL,
    )

    texts = []
    for m in comment_pattern.finditer(html):
        text = _decode_json_string(m.group(1))
        if text and len(text) > 1 and text not in texts:
            texts.append(text)

    # Buscar autores de comentarios
    author_pattern = re.compile(
        r"""comment.*?"author"\s*:\s*\{.*?"name"\s*:\s*"((?:[^"\\]|\\.)*)" """,
        re.DOTALL | re.VERBOSE,
    )
    authors = []
    for m in author_pattern.finditer(html):
        name = _decode_json_string(m.group(1))
        if name and name not in authors:
            authors.append(name)

    # Buscar timestamps de comentarios
    ts_pattern = re.compile(r'comment.*?"created_time"\s*:\s*(\d{10})', re.DOTALL)
    timestamps = []
    for m in ts_pattern.finditer(html):
        timestamps.append(_ts_to_iso(m.group(1)))

    # Emparejar comentarios
    for i, text in enumerate(texts):
        comment = {"text": text}
        if i < len(authors):
            comment["author"] = authors[i]
        if i < len(timestamps):
            comment["timestamp"] = timestamps[i]
        comments.append(comment)

    if comments:
        result["comments"] = comments
        if not result.get("comments_count"):
            result["comments_count"] = len(comments)


def _decode_json_string(s):
    """Decodifica una string JSON escapada usando json.loads."""
    try:
        return json.loads(f'"{s}"')
    except (json.JSONDecodeError, UnicodeDecodeError):
        return (
            s.replace("\\/", "/")
            .replace("\\n", "\n")
            .replace("\\t", "\t")
            .replace('\\"', '"')
            .replace("\\\\", "\\")
        )


# ===================================================================
# Fallback: mbasic
# ===================================================================


def _resolve_url(url):
    session = _mk_session(CURL_HEADERS)
    resp = session.get(url, allow_redirects=True, timeout=15)
    return resp.url


def scrape_via_mbasic(post_url):
    result = _mk_result()
    result["method"] = "mbasic"

    fbid = re.search(r"story_fbid[=:](\d+)", post_url)
    uid = re.search(r"[?&]id=(\d+)", post_url)

    if not fbid:
        result["error"] = "No se pudo extraer story_fbid"
        return result

    fbid = fbid.group(1)
    uid = uid.group(1) if uid else None
    result["post_id"] = fbid

    session = _mk_session(MBASIC_HEADERS)
    urls = []
    if uid:
        urls.append(f"https://mbasic.facebook.com/story.php?story_fbid={fbid}&id={uid}")
    urls.append(f"https://mbasic.facebook.com/story.php?story_fbid={fbid}")
    urls.append(f"https://mbasic.facebook.com/{fbid}")

    for url in urls:
        try:
            resp = session.get(url, timeout=15)
            if resp.status_code != 200:
                continue
            soup = BeautifulSoup(resp.text, "html.parser")
            result["url"] = str(resp.url)
            content = _parse_mbasic_text(soup)
            if content:
                result["text"] = content
                result["author"] = _mbasic_author(soup)
                result["timestamp"] = _mbasic_timestamp(soup)
                result["images"] = _mbasic_images(soup)
                return result
        except Exception:
            continue

    result["error"] = "No se pudo obtener contenido via mbasic"
    return result


def _parse_mbasic_text(soup):
    parts = []
    for div in soup.find_all("div", {"data-ft": True}):
        text = div.get_text("\n", strip=True)
        if len(text) > 15:
            parts.append(text)
    if not parts:
        for p in soup.find_all("p"):
            text = p.get_text(strip=True)
            if len(text) > 15:
                parts.append(text)
    noise = {
        "Like",
        "Comment",
        "Share",
        "·",
        "Reply",
        "View more",
        "See more",
        "Top fan",
        "Follow",
        "Message",
    }
    lines = []
    for part in parts:
        for line in part.split("\n"):
            line = line.strip()
            if line not in noise and len(line) > 3:
                lines.append(line)
    seen = set()
    unique = []
    for line in lines:
        if line not in seen:
            seen.add(line)
            unique.append(line)
    return "\n".join(unique) if unique else None


def _mbasic_author(soup):
    for tag in soup.find_all(["strong", "h3", "h2", "h1"]):
        text = tag.get_text(strip=True)
        if text and len(text) > 1:
            return text
    return None


def _mbasic_timestamp(soup):
    for tag in soup.find_all(["abbr", "time"]):
        text = tag.get_text(strip=True)
        if text:
            return text
    return None


def _mbasic_images(soup):
    imgs = []
    skip = ("emoji", "icon", "avatar", "profile", "1x1", "pixel", "tiny", "sprite")
    for img in soup.find_all("img"):
        src = img.get("src", "")
        if src and not any(s in src.lower() for s in skip):
            imgs.append(src)
    return imgs


# ===================================================================
# Fallback: facebook-scraper
# ===================================================================


def scrape_via_fb_scraper(post_url):
    try:
        from facebook_scraper import get_posts
    except ImportError:
        return {
            "method": "facebook-scraper",
            "error": "facebook-scraper no instalado. pip install facebook-scraper lxml_html_clean",
        }
    try:
        posts = get_posts(post_urls=[post_url], options={"posts_per_page": 1})
        for post in posts:
            return {
                "post_id": str(post.get("post_id", "")),
                "url": post_url,
                "author": post.get("username"),
                "text": post.get("post_text"),
                "text_truncated": False,
                "timestamp": str(post.get("time")) if post.get("time") else None,
                "likes": post.get("likes"),
                "comments_count": post.get("comments"),
                "comments": [],
                "shares": post.get("shares"),
                "images": post.get("images", []) or post.get("images_lowres", []),
                "videos": [],
                "post_type": None,
                "author_url": None,
                "method": "facebook-scraper",
                "error": None,
            }
        return {"method": "facebook-scraper", "error": "No se encontro el post"}
    except Exception as e:
        return {"method": "facebook-scraper", "error": str(e)}


# ===================================================================
# Orquestador
# ===================================================================


def scrape_facebook_post(url, verbose=False):
    """
    Scrapea un post de Facebook sin navegador ni cookies.

    Metodos (en orden):
      1. Googlebot SSR  - contenido completo desde el HTML servido a crawlers
      2. mbasic         - version ligera para moviles
      3. facebook-scraper - libreria de terceros

    Args:
        url: URL del post
        verbose: Si es True, imprime progreso por stderr

    Returns:
        dict con 'original_url', 'resolved_url' y 'data'.
    """

    def _log(msg):
        if verbose:
            print(msg, file=sys.stderr)

    result = {"original_url": url, "resolved_url": None, "data": {}}

    # --- 1: Googlebot ---
    _log("[*] Metodo 1: Googlebot (SSR completo)...")
    data = scrape_via_googlebot(url)
    if data.get("text") and not data.get("text_truncated"):
        result["data"] = data
        result["resolved_url"] = data.get("url") or url
        _log(f"[+] Exito [{data['method']}] - {len(data['text'])} chars")
        return result
    if data.get("text"):
        result["data"] = data
        result["resolved_url"] = data.get("url") or url
        _log(f"[+] Parcial [{data['method']}] - texto truncado por OG")
        return result
    _log(f"[-] Googlebot: {data.get('error', 'sin contenido')}")

    # --- 2: mbasic ---
    _log("[*] Metodo 2: mbasic...")
    try:
        resolved = _resolve_url(url)
        result["resolved_url"] = resolved
        data = scrape_via_mbasic(resolved)
        if data.get("text"):
            result["data"] = data
            _log(f"[+] Exito [{data['method']}]")
            return result
        _log(f"[-] mbasic: {data.get('error')}")
    except Exception as e:
        _log(f"[-] Error: {e}")
        result["resolved_url"] = url

    # --- 3: facebook-scraper ---
    _log("[*] Metodo 3: facebook-scraper...")
    target = result["resolved_url"] or url
    data = scrape_via_fb_scraper(target)
    if not data.get("error"):
        result["data"] = data
        _log(f"[+] Exito [{data['method']}]")
        return result
    _log(f"[-] facebook-scraper: {data.get('error')}")

    result["data"] = data
    return result


# ===================================================================
# CLI
# ===================================================================

if __name__ == "__main__":
    # Manejar caracteres Unicode en terminales Windows
    if sys.stdout.encoding and sys.stdout.encoding.lower() in (
        "cp1252",
        "cp850",
        "cp437",
    ):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    import argparse

    parser = argparse.ArgumentParser(
        description="Scrapea posts de Facebook sin navegador (Googlebot SSR + fallbacks)."
    )
    parser.add_argument("url", nargs="?", help="URL del post de Facebook")
    parser.add_argument("--raw", action="store_true", help="Solo el texto del post")
    parser.add_argument(
        "-p",
        "--print",
        action="store_true",
        help="Salida formateada para lectura humana (por defecto: JSON a stdout)",
    )

    args = parser.parse_args()
    url = args.url or "https://www.facebook.com/share/p/1BUyba9aRW/"

    result = scrape_facebook_post(url, verbose=args.print)

    if args.raw:
        print(result.get("data", {}).get("text", "No se pudo extraer texto"))
    elif args.print:
        d = result["data"]
        print("\n" + "=" * 60)
        print(f"URL original : {result['original_url']}")
        print(f"URL resuelta : {result['resolved_url']}")
        print(
            f"Metodo       : {d.get('method')}  |  Post ID: {d.get('post_id') or 'N/A'}"
        )
        print(f"Autor        : {d.get('author') or 'N/A'}")
        if d.get("author_url"):
            print(f"Autor URL    : {d['author_url']}")
        if d.get("timestamp"):
            print(f"Fecha        : {d['timestamp']}")
        if d.get("likes") is not None:
            print(f"Likes        : {d['likes']}")
        if d.get("comments_count") is not None:
            print(f"Comentarios  : {d['comments_count']}")
        if d.get("shares") is not None:
            print(f"Compartidos  : {d['shares']}")
        print(f"\nTexto:\n{d.get('text', '[No se pudo extraer]')}")
        if d.get("comments"):
            print(f"\n--- Comentarios ({len(d['comments'])}) ---")
            for i, c in enumerate(d["comments"], 1):
                author = c.get("author", "Anonimo")
                ts = c.get("timestamp", "")
                print(f"  [{i}] {author}" + (f" ({ts})" if ts else "") + f":")
                print(f"      {c['text'][:200]}")
        if d.get("images"):
            print(f"\nImagenes ({len(d['images'])}):")
            for img in d["images"]:
                print(f"  {img}")
        if d.get("videos"):
            print(f"\nVideos ({len(d['videos'])}):")
            for v in d["videos"]:
                print(f"  {v}")
        if d.get("error"):
            print(f"\nError: {d['error']}")
        print("=" * 60)
    else:
        # Default: JSON a stdout
        try:
            print(json.dumps(result, indent=2, ensure_ascii=False, default=str))
        except UnicodeEncodeError:
            print(json.dumps(result, indent=2, ensure_ascii=True, default=str))
