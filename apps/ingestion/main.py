"""
Ingestion API Service

Purpose:
    FastAPI service exposing poster ingestion pipeline via REST API.

Usage:
    Local development:
        ./scripts/local/start_ingestion.sh
        # or
        uv run uvicorn apps.ingestion.main:app --reload --port $PORT

    Port configuration via PORT environment variable (default: 8000).
    See .env.example for configuration options.
"""

import sys

from dotenv import load_dotenv

from apps.ingestion import __version__
from apps.ingestion.api.dependencies import init_app_state, shutdown_app_state
from apps.ingestion.api.routes import router
from apps.shared.fastapi_app import configure_logging, create_app
from apps.shared.settings import settings

# Load environment variables (skip during tests to avoid leaking .env settings)
if "pytest" not in sys.modules:
    load_dotenv()

# Configure logging with standardized format
configure_logging()

# Create FastAPI app with Sentry and CORS
app = create_app(
    title="Local Pulse Ingestion API",
    description="Poster ingestion service with SSCD deduplication and QR decoding. Provides /upload endpoint for authenticated poster uploads.",
    version=__version__,
    service_name="ingestion-api",
    enable_cors=True,
)

API_PREFIX = "/api/v1"


def _normalize_prefix(prefix: str) -> str | None:
    """Normalize a route prefix, returning None for empty or root-only values."""
    cleaned = prefix.strip()
    if not cleaned or cleaned == "/":
        return None
    if not cleaned.startswith("/"):
        cleaned = f"/{cleaned}"
    return cleaned.rstrip("/")


def _register_routes() -> None:
    """Register ingestion routes with primary and proxy-prefixed paths."""
    app.include_router(router, prefix=API_PREFIX)

    proxy_prefix = _normalize_prefix(settings.ingestion_path_prefix)
    if proxy_prefix:
        app.include_router(router, prefix=f"{proxy_prefix}{API_PREFIX}")


_register_routes()


# Startup event
@app.on_event("startup")
async def startup() -> None:
    """Initialize services on startup."""
    await init_app_state()


# Shutdown event
@app.on_event("shutdown")
async def shutdown() -> None:
    """Cleanup on shutdown."""
    await shutdown_app_state()


# Root endpoint
@app.get("/")
async def root() -> dict[str, object]:
    """Root endpoint with API information."""
    return {
        "service": "Local Pulse Ingestion API",
        "version": __version__,
        "endpoints": {
            "upload": "POST /api/v1/upload - Stage 1 pipeline (SSCD dedupe + QR decode)",
            "health": "GET /api/v1/health",
        },
    }
