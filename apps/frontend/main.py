"""
Local Pulse Frontend Web Application.

@summary: FastAPI server for displaying enriched event data from Cloud SQL.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response

from apps.frontend.api import (
    auth_routes,
    consent_routes,
    draft_routes,
    edit_routes,
    event_routes,
    filter_routes,
    health_routes,
    like_routes,
    poster_routes,
    static_routes,
    user_routes,
    venue_routes,
)
from apps.frontend.api.route_constants import STATIC_CACHE_CONTROL, STATIC_PATH_PREFIXES
from apps.frontend.config import get_settings
from apps.frontend.database import db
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
        # script-src includes CDNs used: cdnjs (GSAP, Cropper), unpkg (SplitType), apis.google.com (Google Sign-In popup), jsdelivr (Supabase)
        # frame-src allows Spotify embeds, Google Sign-In popup, and Supabase Auth
        # connect-src allows Google APIs, Cloud Run services (ingestion API), Supabase, and localhost for dev
        connect_src = "'self' https://*.googleapis.com https://*.run.app https://apis.google.com https://*.supabase.co http://localhost:* ws://localhost:* http://127.0.0.1:*"
        img_src = "'self' data: https: blob:"
        if settings.local_mode:
            img_src = f"{img_src} http://localhost:* http://127.0.0.1:*"

        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "script-src 'self' https://cdnjs.cloudflare.com https://unpkg.com https://apis.google.com https://maps.googleapis.com https://cdn.jsdelivr.net; "
            "style-src 'self' 'unsafe-inline' https://cdnjs.cloudflare.com; "
            f"img-src {img_src}; "
            "frame-src https://open.spotify.com https://accounts.google.com https://*.supabase.co; "
            f"connect-src {connect_src} https://cdnjs.cloudflare.com https://maps.googleapis.com https://cdn.jsdelivr.net; "
            "font-src 'self';"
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

# Initialize FastAPI app
app = FastAPI(title=settings.app_name, description="Event discovery platform", version="1.0.0")

# Add security headers middleware (must be added before routes)
app.add_middleware(SecurityHeadersMiddleware)

# Note: Static file mounts removed - Vite handles static assets now
app.include_router(static_routes.router)
app.include_router(poster_routes.router)
app.include_router(auth_routes.router)
app.include_router(consent_routes.router)
app.include_router(user_routes.router)
app.include_router(draft_routes.router)
app.include_router(like_routes.router)
app.include_router(event_routes.router)
app.include_router(filter_routes.router)
app.include_router(edit_routes.router)
app.include_router(venue_routes.router)
app.include_router(health_routes.router)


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
        logger.info("📊 Database: %s", settings.database_url)

    try:
        await db.connect()
        logger.info("✅ Startup complete!")
    except Exception as exc:
        logger.error("❌ Startup failed: %s", exc)
        raise


@app.on_event("shutdown")
async def shutdown_event() -> None:
    """Close database connection on shutdown."""
    logger.info("🛑 Shutting down...")
    await db.disconnect()
    logger.info("👋 Goodbye!")


if __name__ == "__main__":
    import uvicorn

    # Bind to all interfaces for container deployment (required for Docker/Cloud Run)
    host = settings.resolve_host("0.0.0.0")  # nosec B104
    port = settings.resolve_port(8000)
    uvicorn.run("main:app", host=host, port=port, reload=settings.debug, log_level="info")
