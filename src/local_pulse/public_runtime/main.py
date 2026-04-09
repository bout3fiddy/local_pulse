"""
Local Pulse Frontend Web Application.

@summary: FastAPI server for displaying enriched event data from PostgreSQL.
"""

import html
import json
import logging
import os
from collections.abc import Awaitable, Callable
from pathlib import Path
from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from starlette.responses import FileResponse, Response

from local_pulse.public_runtime.api import (
    auth_routes,
    cli_edit_routes,
    cli_read_routes,
    cli_token_routes,
    draft_routes,
    edit_routes,
    event_routes,
    health_routes,
    like_routes,
    poster_routes,
    reviewer_routes,
    seo_routes,
    static_routes,
    user_routes,
    venue_routes,
)
from local_pulse.public_runtime.api.route_constants import (
    HTML_CACHE_CONTROL,
    SERVICE_WORKER_CACHE_CONTROL,
    STATIC_CACHE_CONTROL,
    STATIC_PATH_PREFIXES,
)
from local_pulse.public_runtime.config import get_settings
from local_pulse.public_runtime.database import db
from local_pulse.shared.db_utils import mask_database_url
from local_pulse.shared.fastapi_app import configure_logging
from local_pulse.shared.observability import get_observability_provider
from local_pulse.shared.public_runtime import (
    CanonicalHostMiddleware,
    SecurityHeadersMiddleware,
    resolve_spa_fallback_response,
)
from local_pulse.shared.route_prefix import normalize_route_prefix
from local_pulse.shared.schema_migrations import (
    run_startup_migrations,
    verify_schema_current,
)

# Configure logging with standardized format
configure_logging()
logger = logging.getLogger(__name__)

# Initialize observability (error tracking, APM)
get_observability_provider().init(service_name="frontend")

settings = get_settings()
dist_dir = Path(settings.frontend_dist_dir)
UNIFIED_PUBLIC_RUNTIME = os.getenv("UNIFIED_PUBLIC_RUNTIME", "").strip().lower() in {
    "1",
    "true",
    "yes",
    "on",
}

FRONTEND_ASSET_DIRS = ("assets", "icons", "static")
FRONTEND_INDEX_FILENAME = "index.html"
FRONTEND_SERVICE_WORKER_FILENAME = "sw.js"
FRONTEND_RESERVED_SPA_ROOTS = {"api", "ingestion", "mcp"}
FRONTEND_R2_PRECONNECT_ORIGIN = "https://pub-4d9c6122182048829bce73eacc0b75d1.r2.dev"


def _origin_from_url(url: str | None) -> str | None:
    """Return the origin portion of a configured public URL."""
    if not url:
        return None
    parsed = urlparse(url)
    if not parsed.scheme or not parsed.netloc:
        return None
    return f"{parsed.scheme}://{parsed.netloc}"


def _frontend_security_headers(_request: Request) -> dict[str, str]:
    """Return security headers for frontend runtime responses."""
    auth_connect = (settings.hanko_api_url or "").strip()
    connect_src_parts = ["'self'", "blob:", "https://*.googleapis.com", "https://apis.google.com"]
    if auth_connect:
        connect_src_parts.append(auth_connect)
    connect_src = " ".join(connect_src_parts)
    extra_connect_origins = list(
        dict.fromkeys(
            filter(
                None,
                (
                    FRONTEND_R2_PRECONNECT_ORIGIN,
                    _origin_from_url(settings.r2_public_url),
                    _origin_from_url(settings.poster_cdn_public_url),
                ),
            )
        )
    )
    if extra_connect_origins:
        connect_src = f"{connect_src} {' '.join(extra_connect_origins)}"
    if settings.local_mode:
        connect_src = f"{connect_src} http://localhost:* ws://localhost:* http://127.0.0.1:*"

    img_src = "'self' data: https: blob:"
    media_src = "'self' https: blob:"
    if settings.local_mode:
        img_src = f"{img_src} http://localhost:* http://127.0.0.1:*"
        media_src = f"{media_src} http://localhost:* http://127.0.0.1:*"

    headers = {
        "Content-Security-Policy": (
            "default-src 'self'; "
            "script-src 'self' 'wasm-unsafe-eval' https://cdnjs.cloudflare.com https://unpkg.com "
            "https://apis.google.com https://maps.googleapis.com https://cdn.jsdelivr.net; "
            "style-src 'self' 'unsafe-inline' https://cdnjs.cloudflare.com https://fonts.googleapis.com; "
            f"img-src {img_src}; "
            f"media-src {media_src}; "
            "frame-src https://open.spotify.com https://w.soundcloud.com https://soundcloud.com https://www.youtube.com "
            "https://accounts.google.com; "
            f"connect-src {connect_src} https://cdnjs.cloudflare.com https://maps.googleapis.com https://cdn.jsdelivr.net; "
            "font-src 'self' https://fonts.gstatic.com;"
        ),
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "SAMEORIGIN",
        "Referrer-Policy": "strict-origin-when-cross-origin",
        "X-XSS-Protection": "1; mode=block",
        "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=(), usb=(), magnetometer=(), gyroscope=(), accelerometer=()",
    }
    if not settings.local_mode:
        headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains; preload"
    return headers


# Initialize FastAPI app
app = FastAPI(
    title=settings.app_name,
    description="Event discovery platform",
    version="1.0.0",
    docs_url="/docs" if settings.local_mode else None,
    redoc_url="/redoc" if settings.local_mode else None,
    openapi_url="/openapi.json" if settings.local_mode else None,
)


# Add gzip first so compression wraps dynamic JSON/HTML responses.
app.add_middleware(GZipMiddleware, minimum_size=1024)

# Redirect non-canonical host (e.g. www.localpulse.nl → localpulse.nl).
# The middleware skips /health so Railway can probe the service on its internal host.
if not settings.local_mode:
    app.add_middleware(CanonicalHostMiddleware, site_url=settings.site_url)

# Add security headers middleware (must be added before routes)
app.add_middleware(
    SecurityHeadersMiddleware,
    headers_builder=_frontend_security_headers,
    static_cache_prefixes=STATIC_PATH_PREFIXES,
    static_cache_control=STATIC_CACHE_CONTROL,
)

# Static assets are served from the Vite dist folder for production.
app.include_router(static_routes.router)
app.include_router(poster_routes.router)
app.include_router(auth_routes.router)
app.include_router(user_routes.router)
app.include_router(cli_edit_routes.router)
app.include_router(cli_read_routes.router)
app.include_router(cli_token_routes.router)
app.include_router(draft_routes.router)
app.include_router(like_routes.router)
app.include_router(event_routes.router)
app.include_router(edit_routes.router)
app.include_router(venue_routes.router)
app.include_router(health_routes.router)
app.include_router(seo_routes.router)
app.include_router(reviewer_routes.router)


_ingestion_startup: Callable[[object | None], Awaitable[None]] | None = None
_ingestion_shutdown: Callable[[], Awaitable[None]] | None = None

if UNIFIED_PUBLIC_RUNTIME:
    from local_pulse.ingestion.api.routes import router as ingestion_router
    from local_pulse.ingestion.api.state import init_app_state, shutdown_app_state
    from local_pulse.mcp.api.public_routes import router as mcp_public_router

    app.include_router(ingestion_router, prefix="/api/v1")

    ingestion_prefix = normalize_route_prefix(settings.ingestion_path_prefix)
    if ingestion_prefix:
        app.include_router(ingestion_router, prefix=f"{ingestion_prefix}/api/v1")

    app.include_router(mcp_public_router)
    _ingestion_startup = init_app_state
    _ingestion_shutdown = shutdown_app_state

    logger.info(
        "Unified public runtime enabled with ingestion + MCP transport (prefix=%s)",
        ingestion_prefix or "/ingestion",
    )

if dist_dir.exists():
    for asset_dir in FRONTEND_ASSET_DIRS:
        asset_path = dist_dir / asset_dir
        if asset_path.exists():
            app.mount(
                f"/{asset_dir}", StaticFiles(directory=asset_path), name=f"{asset_dir}-assets"
            )
else:
    logger.warning("Frontend dist directory not found: %s", dist_dir)


def _frontend_file_response(file_path: Path) -> FileResponse:
    """Serve a frontend asset file with long-lived cache headers."""
    if not file_path.is_file():
        raise HTTPException(status_code=404, detail="Frontend asset not found")
    response = FileResponse(file_path)
    response.headers["Cache-Control"] = STATIC_CACHE_CONTROL
    return response


def _frontend_html_response(file_path: Path) -> Response:
    """Serve the SPA HTML entrypoint with no-store cache control."""
    response = _frontend_file_response(file_path)
    response.headers["Cache-Control"] = HTML_CACHE_CONTROL
    return response


def _frontend_service_worker_response(file_path: Path) -> Response:
    """Serve the service worker with no-cache cache control."""
    response = _frontend_file_response(file_path)
    response.headers["Cache-Control"] = SERVICE_WORKER_CACHE_CONTROL
    return response


# Keep in sync with services/public-runtime/src/utils/imageSources.ts
# (DEFAULT_GRID_WIDTHS and GRID_SIZES constants).
_LCP_DERIVATIVE_WIDTHS = [320, 480, 640]
_LCP_IMAGE_SIZES = (
    "(min-width: 1536px) 18vw, (min-width: 1280px) 22vw, "
    "(min-width: 1024px) 30vw, (min-width: 640px) 45vw, 90vw"
)


def _build_lcp_preload_tag(poster_url: str) -> str:
    """Build a responsive <link rel="preload"> tag for the LCP poster image.

    Uses ``imagesrcset`` / ``imagesizes`` so the browser picks the correct
    derivative width for the device viewport and DPR, matching the ``<img>``
    srcset produced by ``buildPosterGridSources()`` on the client.
    """
    try:
        parsed = urlparse(poster_url)
        path = Path(parsed.path)
        stem = path.stem
        parent = str(path.parent)
        origin = f"{parsed.scheme}://{parsed.netloc}"

        srcset_parts: list[str] = []
        for w in _LCP_DERIVATIVE_WIDTHS:
            derivative = f"{parent}/derivatives/{w}/{stem}.webp"
            srcset_parts.append(f"{origin}{derivative} {w}w")

        imagesrcset = html.escape(", ".join(srcset_parts), quote=True)
        imagesizes = html.escape(_LCP_IMAGE_SIZES, quote=True)
        return (
            f'<link rel="preload" as="image" '
            f'imagesrcset="{imagesrcset}" '
            f'imagesizes="{imagesizes}" '
            f'fetchpriority="high" />'
        )
    except Exception:
        # Fallback: single-URL preload with the original poster URL.
        escaped = html.escape(poster_url, quote=True)
        return f'<link rel="preload" as="image" href="{escaped}" fetchpriority="high" />'


def _build_homepage_head_snippet(lcp_preload_tag: str | None = None) -> str:
    homepage_url = settings.site_url.rstrip("/") + "/"
    escaped_homepage_url = html.escape(homepage_url, quote=True)
    website_json_ld = json.dumps(
        {
            "@context": "https://schema.org",
            "@type": "WebSite",
            "name": "Local Pulse",
            "url": homepage_url,
            "description": "Discover local events, concerts, and cultural happenings",
            "potentialAction": {
                "@type": "SearchAction",
                "target": f"{homepage_url}?q={{search_term_string}}",
                "query-input": "required name=search_term_string",
            },
        },
        ensure_ascii=False,
    )
    escaped_website_json_ld = seo_routes.escape_json_ld_for_script_tag(website_json_ld)
    tags = [
        f'<link rel="canonical" href="{escaped_homepage_url}" />',
        '<meta property="og:type" content="website" />',
        '<meta property="og:site_name" content="Local Pulse" />',
        '<meta property="og:title" content="Local Pulse — Discover Local Events" />',
        (
            '<meta property="og:description" '
            'content="Discover local events, concerts, and cultural happenings" />'
        ),
        f'<meta property="og:url" content="{escaped_homepage_url}" />',
        '<meta name="twitter:card" content="summary" />',
        '<meta name="twitter:title" content="Local Pulse — Discover Local Events" />',
        (
            '<meta name="twitter:description" '
            'content="Discover local events, concerts, and cultural happenings" />'
        ),
        f'<script type="application/ld+json">{escaped_website_json_ld}</script>',
    ]
    if lcp_preload_tag:
        tags.insert(0, lcp_preload_tag)
    # Preconnect to auth provider so session validation starts faster.
    # use-credentials: the Hanko SDK sends session cookies cross-origin
    # (credentials: 'include'), which requires a credentialed CORS socket.
    hanko_origin = _origin_from_url(settings.hanko_api_url)
    if hanko_origin:
        escaped_origin = html.escape(hanko_origin, quote=True)
        tags.insert(
            0,
            f'<link rel="preconnect" href="{escaped_origin}" crossorigin="use-credentials" />',
        )
    return "\n".join(tags)


@app.get("/", include_in_schema=False)
async def frontend_root() -> Response:
    """Serve the SPA entrypoint with canonical URL and WebSite JSON-LD."""
    index_path = dist_dir / FRONTEND_INDEX_FILENAME
    if not index_path.is_file():
        raise HTTPException(status_code=404, detail="Frontend asset not found")
    lcp_preload_tag: str | None = None
    first_poster_url = await db.get_first_poster_url()
    if first_poster_url:
        lcp_preload_tag = _build_lcp_preload_tag(first_poster_url)
    page_html = seo_routes.render_frontend_index_with_head_snippet(
        index_path,
        _build_homepage_head_snippet(lcp_preload_tag=lcp_preload_tag),
        strip_baseline_seo=True,
    )
    response = HTMLResponse(content=page_html)
    response.headers["Cache-Control"] = HTML_CACHE_CONTROL
    return response


_NOINDEX_HEAD_SNIPPET = '<meta name="robots" content="noindex, nofollow" />'


@app.get("/terms", include_in_schema=False)
@app.get("/terms/", include_in_schema=False)
@app.get("/privacy", include_in_schema=False)
@app.get("/privacy/", include_in_schema=False)
async def frontend_noindex_page() -> Response:
    """Serve legal pages with noindex to prevent Google from wasting crawl budget."""
    index_path = dist_dir / FRONTEND_INDEX_FILENAME
    if not index_path.is_file():
        raise HTTPException(status_code=404, detail="Frontend asset not found")
    page_html = seo_routes.render_frontend_index_with_head_snippet(
        index_path,
        _NOINDEX_HEAD_SNIPPET,
        strip_baseline_seo=True,
    )
    response = HTMLResponse(content=page_html)
    response.headers["Cache-Control"] = HTML_CACHE_CONTROL
    return response


@app.get(f"/{FRONTEND_SERVICE_WORKER_FILENAME}", include_in_schema=False)
async def frontend_service_worker() -> Response:
    """Serve the service worker."""
    return _frontend_service_worker_response(dist_dir / FRONTEND_SERVICE_WORKER_FILENAME)


@app.get("/{full_path:path}", include_in_schema=False)
async def frontend_spa_fallback(full_path: str) -> Response:
    """Serve SPA assets or fall back to index for client-side routes."""
    return resolve_spa_fallback_response(
        full_path=full_path,
        dist_dir=dist_dir,
        index_filename=FRONTEND_INDEX_FILENAME,
        reserved_roots=FRONTEND_RESERVED_SPA_ROOTS,
        asset_response_builder=_frontend_file_response,
        index_response_builder=_frontend_html_response,
        not_found_detail="Not found",
        reject_missing_dotted_paths=True,
    )


@app.on_event("startup")
async def startup_event() -> None:
    """
    Initialize database connection on startup.

    In visual test mode, skips database connection and uses mock data.
    """
    logger.info("Starting %s...", settings.app_name)

    if settings.visual_test_mode:
        logger.info("VISUAL_TEST_MODE: Starting without database (mock data)")
    else:
        logger.info("Database: %s", mask_database_url(settings.database_url))

    try:
        await db.connect()
        if db.pool is not None:
            applied = await run_startup_migrations(db.pool, applied_by="frontend")
            if applied:
                logger.info(
                    "Applied %d pending startup migration(s): %s",
                    len(applied),
                    ", ".join(applied),
                )
            await verify_schema_current(db.pool, service_name="frontend")
        if _ingestion_startup is not None:
            await _ingestion_startup(db.pool)

        # Preload embedding model in the background so startup isn't blocked.
        # Health checks pass immediately; first search may be slower if still loading.
        import asyncio

        async def _background_preload() -> None:
            try:
                from local_pulse.shared.embedding_service import (
                    EmbeddingBackendUnavailableError,
                    preload_model,
                )

                await asyncio.to_thread(preload_model)
                logger.info("Embedding model preloaded")
            except EmbeddingBackendUnavailableError as exc:
                logger.info("Embedding model preload skipped: %s", exc)
            except Exception:
                logger.warning(
                    "Embedding model preload failed; will retry on first search", exc_info=True
                )

        asyncio.create_task(_background_preload())

        logger.info("Startup complete")
    except Exception as exc:
        logger.error("Startup failed: %s", exc)
        raise


@app.on_event("shutdown")
async def shutdown_event() -> None:
    """Close database connection on shutdown."""
    logger.info("Shutting down...")
    if _ingestion_shutdown is not None:
        await _ingestion_shutdown()
    await db.disconnect()
    logger.info("Shutdown complete")


if __name__ == "__main__":
    import uvicorn

    # Bind to all interfaces for container deployment (required for Docker/Railway)
    host = settings.resolve_host("0.0.0.0")  # nosec B104
    port = settings.resolve_port(8000)
    uvicorn.run("main:app", host=host, port=port, reload=settings.debug, log_level="info")
