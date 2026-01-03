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

from dotenv import load_dotenv

from apps.ingestion import __version__
from apps.ingestion.api.dependencies import init_app_state, shutdown_app_state
from apps.ingestion.api.routes import router
from apps.shared.fastapi_app import configure_logging, create_app

# Load environment variables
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

# Include routes
app.include_router(router, prefix="/api/v1")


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
