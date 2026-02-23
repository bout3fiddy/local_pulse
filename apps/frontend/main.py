"""
Local Pulse Frontend Web Application.

@summary: FastAPI server for displaying enriched event data from Cloud SQL.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Awaitable, Callable
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import FileResponse, Response

from apps.frontend.api import (
    auth_routes,
    consent_routes,
    draft_routes,
    edit_routes,
    event_routes,
    health_routes,
    like_routes,
    mcp_token_routes,
    poster_routes,
    seo_data_routes,
    seo_routes,
    static_routes,
    user_routes,
    venue_routes,
)
from apps.frontend.api.route_constants import (
    HTML_CACHE_CONTROL,
    SERVICE_WORKER_CACHE_CONTROL,
    STATIC_CACHE_CONTROL,
    STATIC_PATH_PREFIXES,
)
from apps.frontend.config import get_settings
from apps.frontend.database import db
from apps.shared.db_utils import mask_database_url
from apps.shared.fastapi_app import configure_logging
from apps.shared.sentry_config import init_sentry


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """
    Middleware to add security headers to all HTTP responses.

    Implements Content Security Policy (CSP) and other security headers
    to mitigate XSS, clickjacking, and other client-side attacks.

    @summary: Adds CSP, X-Content-Type-Options, X-Frame-Options, and
              Referrer-Policy headers to all responses.
    """

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        """
        Process request and add security headers to response.

        @type request: Request
        @param request: The incoming HTTP request

        @type call_next: Callable
        @param call_next: The next middleware/handler in the chain

        @rtype: Response
        @return: The response with security headers added
        """
        response = await call_next(request)

        # Content Security Policy - restricts sources for scripts, styles, etc.
        # Note: 'unsafe-inline' needed for inline styles (CSS-in-JS patterns)
        # script-src includes CDNs used: cdnjs (GSAP, Cropper), unpkg (SplitType),
        # apis.google.com (Google Sign-In popup), jsdelivr (Supabase),
        # googletagmanager (GA4). wasm-unsafe-eval is required for client-side
        # Shiki syntax highlighting on /mcp-api.
        # frame-src allows Spotify embeds, Google Sign-In popup, and Supabase Auth
        # connect-src allows Google APIs, Cloud Run services (ingestion API), Supabase, and localhost for dev
        connect_src = "'self' https://*.googleapis.com https://*.run.app https://apis.google.com https://*.supabase.co https://*.google-analytics.com http://localhost:* ws://localhost:* http://127.0.0.1:*"
        img_src = "'self' data: https: blob:"
        media_src = "'self' https: blob:"
        if settings.local_mode:
            img_src = f"{img_src} http://localhost:* http://127.0.0.1:*"
            media_src = f"{media_src} http://localhost:* http://127.0.0.1:*"

        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "script-src 'self' 'wasm-unsafe-eval' https://cdnjs.cloudflare.com https://unpkg.com https://apis.google.com https://maps.googleapis.com https://cdn.jsdelivr.net https://www.googletagmanager.com; "
            "style-src 'self' 'unsafe-inline' https://cdnjs.cloudflare.com https://fonts.googleapis.com; "
            f"img-src {img_src}; "
            f"media-src {media_src}; "
            "frame-src https://open.spotify.com https://w.soundcloud.com https://soundcloud.com https://accounts.google.com https://*.supabase.co; "
            f"connect-src {connect_src} https://cdnjs.cloudflare.com https://maps.googleapis.com https://cdn.jsdelivr.net; "
            "font-src 'self' https://fonts.gstatic.com;"
        )

        # Prevent MIME type sniffing
        response.headers["X-Content-Type-Options"] = "nosniff"

        # Prevent clickjacking by disallowing framing
        response.headers["X-Frame-Options"] = "SAMEORIGIN"

        # Control referrer information sent with requests
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"

        # Enable XSS filter in browsers that support it (legacy, but doesn't hurt)
        response.headers["X-XSS-Protection"] = "1; mode=block"

        if (
            request.url.path.startswith(STATIC_PATH_PREFIXES)
            and "Cache-Control" not in response.headers
        ):
            response.headers["Cache-Control"] = STATIC_CACHE_CONTROL

        return response


# Configure logging with standardized format
configure_logging()
logger = logging.getLogger(__name__)

# Initialize Sentry for error tracking and performance monitoring
init_sentry(service_name="frontend")

settings = get_settings()
dist_dir = Path(settings.frontend_dist_dir)
UNIFIED_PUBLIC_RUNTIME = os.getenv("UNIFIED_PUBLIC_RUNTIME", "").strip().lower() in {
    "1",
    "true",
    "yes",
    "on",
}

FRONTEND_ASSET_DIRS = ("assets", "fonts", "icons", "static")
FRONTEND_INDEX_FILENAME = "index.html"
FRONTEND_SERVICE_WORKER_FILENAME = "sw.js"

# Initialize FastAPI app
app = FastAPI(title=settings.app_name, description="Event discovery platform", version="1.0.0")

# Add gzip first so compression wraps dynamic JSON/HTML responses.
app.add_middleware(GZipMiddleware, minimum_size=1024)

# Add security headers middleware (must be added before routes)
app.add_middleware(SecurityHeadersMiddleware)

# Static assets are served from the Vite dist folder for production.
app.include_router(static_routes.router)
app.include_router(poster_routes.router)
app.include_router(auth_routes.router)
app.include_router(consent_routes.router)
app.include_router(user_routes.router)
app.include_router(mcp_token_routes.router)
app.include_router(draft_routes.router)
app.include_router(like_routes.router)
app.include_router(event_routes.router)
app.include_router(edit_routes.router)
app.include_router(venue_routes.router)
app.include_router(health_routes.router)
app.include_router(seo_data_routes.router)
app.include_router(seo_routes.router)


def _normalize_prefix(prefix: str) -> str | None:
    """Normalize a route prefix, returning None for empty or root-only values."""
    cleaned = prefix.strip()
    if not cleaned or cleaned == "/":
        return None
    if not cleaned.startswith("/"):
        cleaned = f"/{cleaned}"
    return cleaned.rstrip("/")


_ingestion_startup: Callable[[object | None], Awaitable[None]] | None = None
_ingestion_shutdown: Callable[[], Awaitable[None]] | None = None

if UNIFIED_PUBLIC_RUNTIME:
    from apps.ingestion.api.dependencies import init_app_state, shutdown_app_state
    from apps.ingestion.api.routes import router as ingestion_router
    from apps.mcp.api.public_routes import router as mcp_public_router

    app.include_router(ingestion_router, prefix="/api/v1")

    ingestion_prefix = _normalize_prefix(settings.ingestion_path_prefix)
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
    """Serve a frontend asset file."""
    if not file_path.is_file():
        raise HTTPException(status_code=404, detail="Frontend asset not found")
    return FileResponse(file_path)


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


@app.get("/", include_in_schema=False)
async def frontend_root() -> Response:
    """Serve the SPA entrypoint."""
    return _frontend_html_response(dist_dir / FRONTEND_INDEX_FILENAME)


@app.get(f"/{FRONTEND_SERVICE_WORKER_FILENAME}", include_in_schema=False)
async def frontend_service_worker() -> Response:
    """Serve the service worker."""
    return _frontend_service_worker_response(dist_dir / FRONTEND_SERVICE_WORKER_FILENAME)


@app.get("/{full_path:path}", include_in_schema=False)
async def frontend_spa_fallback(full_path: str) -> Response:
    """Serve SPA assets or fall back to index for client-side routes."""
    if (
        full_path.startswith("api/")
        or full_path == "api"
        or full_path.startswith("ingestion/")
        or full_path == "ingestion"
        or full_path.startswith("mcp/")
        or full_path == "mcp"
    ):
        raise HTTPException(status_code=404, detail="Not found")

    candidate = dist_dir / full_path
    if candidate.is_file():
        return FileResponse(candidate)

    if "." in Path(full_path).name:
        raise HTTPException(status_code=404, detail="Not found")

    return _frontend_html_response(dist_dir / FRONTEND_INDEX_FILENAME)


@app.on_event("startup")
async def startup_event() -> None:
    """
    Initialize database connection on startup.

    In visual test mode, skips database connection and uses mock data.
    """
    logger.info("🚀 Starting %s...", settings.app_name)

    if settings.visual_test_mode:
        logger.info("🧪 VISUAL_TEST_MODE: Starting without database (mock data)")
    else:
        logger.info("📊 Database: %s", mask_database_url(settings.database_url))

    try:
        await db.connect()
        if _ingestion_startup is not None:
            await _ingestion_startup(db.pool)
        logger.info("✅ Startup complete!")
    except Exception as exc:
        logger.error("❌ Startup failed: %s", exc)
        raise


@app.on_event("shutdown")
async def shutdown_event() -> None:
    """Close database connection on shutdown."""
    logger.info("🛑 Shutting down...")
    if _ingestion_shutdown is not None:
        await _ingestion_shutdown()
    await db.disconnect()
    logger.info("👋 Goodbye!")


if __name__ == "__main__":
    import uvicorn

    # Bind to all interfaces for container deployment (required for Docker/Cloud Run)
    host = settings.resolve_host("0.0.0.0")  # nosec B104
    port = settings.resolve_port(8000)
    uvicorn.run("main:app", host=host, port=port, reload=settings.debug, log_level="info")
