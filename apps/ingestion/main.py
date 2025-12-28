"""
Ingestion API Service

Purpose:
    FastAPI service exposing poster ingestion pipeline via REST API.

Usage:
    Local development (port 8001):
        ./scripts/local/start_ingestion.sh
        # or
        poetry run uvicorn apps.ingestion.main:app --reload --port 8001

    Production/default (port 8000):
        poetry run uvicorn apps.ingestion.main:app --reload --port 8000
"""

from dotenv import load_dotenv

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
    version="2.0.0",
    service_name="ingestion-api",
    enable_cors=True,
)

# Include routes
app.include_router(router, prefix="/api/v1")


# Startup event
@app.on_event("startup")
async def startup():
    """Initialize services on startup."""
    await init_app_state()


# Shutdown event
@app.on_event("shutdown")
async def shutdown():
    """Cleanup on shutdown."""
    await shutdown_app_state()


# Root endpoint
@app.get("/")
async def root():
    """Root endpoint with API information."""
    return {
        "service": "Local Pulse Ingestion API",
        "version": "2.0.0",
        "endpoints": {
            "upload": "POST /api/v1/upload - Stage 1 pipeline (SSCD dedupe + QR decode)",
            "health": "GET /api/v1/health",
        },
    }
