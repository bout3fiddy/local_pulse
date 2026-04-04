"""
Enrichment Pipeline API

Orchestrates the multi-stage poster enrichment pipeline:

    Stage 1: Ingestion (handled by ingestion service)
        - Poster image upload and validation
        - Initial metadata extraction

    Stage 2: Vision Analysis & Context Building
        - LLM vision analysis of poster image
        - Web scraping for event/venue information
        - Context document generation
        - Venue resolution via Google Places

    Stage 3: Entity Enrichment
        - Spotify data for artists/DJs
        - Google Places data for venues
        - Entity description generation
        - Context document enrichment

    Stage 4: Copywriting
        - Transforms enriched context document into structured event copy
        - Produces frontend-ready structured content
        - Final status: 'compiled'

Endpoints:
    - POST /enqueue: Submit a poster for enrichment via Absurd task spawn
    - GET /health: Health check

Design Principles:
    - SRP: API layer only handles HTTP concerns
    - DIP: Uses pipeline runner abstraction for pipeline logic
    - OCP: Pipeline stages can be modified in service layer
"""

import logging
from contextlib import asynccontextmanager
from uuid import UUID

from fastapi import Depends, FastAPI, Header, HTTPException

from local_pulse.pipeline.enrichment.config import load_config
from local_pulse.pipeline.enrichment.local_runner import LocalEnrichmentRunner
from local_pulse.pipeline.enrichment.utils.metrics import get_metrics_snapshot
from local_pulse.shared.auth import authenticate_user_email
from local_pulse.shared.email_allowlist import require_allowed_email
from local_pulse.shared.fastapi_app import configure_logging, create_app

from .worker import EnrichmentWorker

# Configure logging with standardized format
configure_logging()

logger = logging.getLogger(__name__)
API_SERVICE_NAME = "enrichment-worker"

# Global instances
_worker: EnrichmentWorker | None = None
_runner: LocalEnrichmentRunner | None = None


# =============================================================================
# FastAPI Application
# =============================================================================


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Manage startup/shutdown lifecycle for the enrichment API."""
    global _worker, _runner

    logger.info("Initializing enrichment worker...")
    config = load_config()
    worker = EnrichmentWorker(config)
    await worker.initialize()
    await worker.verify_schema_current(service_name=API_SERVICE_NAME)
    _worker = worker

    _runner = LocalEnrichmentRunner(worker.db_pool, worker.config)
    logger.info("Enrichment worker API ready (queue polling is owned by queue-worker)")
    try:
        yield
    finally:
        try:
            if _runner:
                await _runner.runtime.close()
        except Exception:
            logger.warning("Failed to close runner runtime during shutdown", exc_info=True)
        if _worker:
            await _worker.shutdown()
        _worker = None
        _runner = None


app = create_app(
    title="Enrichment Pipeline API",
    description="Multi-stage pipeline for poster enrichment: vision analysis, entity enrichment, and copywriting",
    version="3.0.0",
    service_name=API_SERVICE_NAME,
    lifespan=lifespan,
)


def get_worker() -> EnrichmentWorker:
    """Dependency injection for EnrichmentWorker."""
    if _worker is None:
        raise HTTPException(status_code=503, detail="Worker not initialized")
    return _worker


async def verify_enqueue_token(
    authorization: str | None = Header(None, alias="Authorization"),
) -> str:
    """Authenticate the caller and restrict enqueue access to the uploader allowlist."""
    email = await authenticate_user_email(
        authorization,
        allow_case_insensitive_scheme=True,
    )
    return require_allowed_email(
        email,
        forbidden_detail="Enqueue access is not enabled for this account",
    )


# =============================================================================
# Endpoints
# =============================================================================


@app.get("/health")
async def health() -> dict[str, object]:
    """Health check endpoint."""
    return {
        "status": "healthy",
        "worker_initialized": _worker is not None,
        "service_initialized": _runner is not None,
        "metrics": get_metrics_snapshot(),
    }


@app.post("/enqueue")
async def enqueue_poster(
    poster_id: UUID,
    _worker: EnrichmentWorker = Depends(get_worker),  # noqa: B008
    _: str = Depends(verify_enqueue_token),  # noqa: B008
) -> dict[str, str]:
    """Spawn a poster enrichment workflow through Absurd."""
    if _runner is None:
        raise HTTPException(status_code=503, detail="Runner not initialized")
    spawn = await _runner.spawn(str(poster_id), reason="api_enqueue")
    return {
        "status": "spawned",
        "task_id": spawn["task_id"],
        "lineage_id": spawn["lineage_id"],
    }


@app.get("/")
async def root() -> dict[str, object]:
    """Root endpoint with pipeline documentation."""
    return {
        "service": "Enrichment Pipeline API",
        "version": "3.0.0",
        "pipeline": {
            "stage_1": {
                "name": "Ingestion",
                "description": "Poster upload and validation (handled by ingestion service)",
            },
            "stage_2": {
                "name": "Vision Analysis & Context Building",
                "description": "LLM vision analysis, web scraping, context document generation, venue resolution",
            },
            "stage_3": {
                "name": "Entity Enrichment",
                "description": "Spotify data, Google Places data, entity descriptions",
            },
            "stage_4": {
                "name": "Copywriting",
                "description": "Transform context document into structured event copy",
                "output_status": "compiled",
            },
        },
        "endpoints": {
            "enqueue": "POST /enqueue - Submit poster for enrichment via Absurd task spawn",
            "health": "GET /health - Health check",
        },
    }
