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

import logging

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from apps.ingestion.api.dependencies import init_app_state, shutdown_app_state
from apps.ingestion.api.routes import router
from apps.ingestion.api.migrations import router as migrations_router

# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

# Create FastAPI app
app = FastAPI(
    title="Local Pulse Ingestion API",
    description="Poster ingestion service with detection, vision analysis, and deduplication. Provides /ingest (legacy) and /upload (full pipeline) endpoints.",
    version="2.0.0"
)

# Add CORS middleware (allow web frontend to call API)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Restrict in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routes
app.include_router(router, prefix="/api/v1")
app.include_router(migrations_router, prefix="/api/v1")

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
            "ingest": "POST /api/v1/ingest - Detection + deduplication only (legacy)",
            "upload": "POST /api/v1/upload - Full pipeline (detection + vision + deduplication)",
            "health": "GET /api/v1/health",
            "stats": "GET /api/v1/stats"
        }
    }


