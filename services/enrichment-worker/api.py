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

    Stage 4: PulseScript Compilation
        - Transforms enriched context document into PulseScript markdown
        - Produces frontend-ready structured content
        - Final status: 'compiled'

Endpoints:
    - POST /pubsub-push: Full pipeline (Stages 2-4) triggered by Pub/Sub
    - GET /health: Health check

Design Principles:
    - SRP: API layer only handles HTTP concerns
    - DIP: Uses pipeline runner abstraction for pipeline logic
    - OCP: Pipeline stages can be modified in service layer
"""

import logging
from uuid import UUID

from fastapi import Depends, Header, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from local_pulse.pipeline.enrichment.config import load_config
from local_pulse.pipeline.enrichment.local_runner import LocalEnrichmentRunner
from local_pulse.pipeline.enrichment.utils.metrics import get_metrics_snapshot
from local_pulse.shared.fastapi_app import configure_logging, create_app
from local_pulse.shared.settings import settings

from .pubsub_auth import (
    is_local_development_mode,
    require_pubsub_audience,
    require_pubsub_service_account,
    validate_auth_bypass_safety,
    verify_pubsub_oidc_token,
)
from .pubsub_handler import (
    is_already_compiled as is_poster_already_compiled,
)
from .pubsub_handler import (
    parse_pubsub_payload,
    process_pubsub_push,
)
from .worker import EnrichmentWorker

# Configure logging with standardized format
configure_logging()

logger = logging.getLogger(__name__)


class PubSubAttributes(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="ignore")
    poster_id: UUID = Field(..., description="Poster UUID")


class PubSubMessage(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="ignore", populate_by_name=True)
    attributes: PubSubAttributes
    data: str | None = None
    message_id: str | None = Field(default=None, alias="messageId")
    publish_time: str | None = Field(default=None, alias="publishTime")


class PubSubPushRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="ignore", populate_by_name=True)
    message: PubSubMessage
    subscription: str | None = None
    delivery_attempt: int | None = Field(default=None, alias="deliveryAttempt")


# =============================================================================
# Pub/Sub Authentication
# =============================================================================


def _is_local_development_mode() -> bool:
    """
    Check if we're running in local development mode with Pub/Sub emulator.

    Local development mode requires BOTH:
    1. SKIP_PUBSUB_AUTH=true (explicit opt-in)
    2. PUBSUB_EMULATOR_HOST is set (proves we're using the emulator)
    """
    return is_local_development_mode(
        skip_pubsub_auth=settings.skip_pubsub_auth,
        pubsub_emulator_host=settings.pubsub_emulator_host,
    )


def _validate_auth_bypass_safety() -> None:
    """
    Validate that auth bypass is only enabled in safe local environments.

    Called at startup to fail fast if misconfigured.
    """
    validate_auth_bypass_safety(
        skip_pubsub_auth=settings.skip_pubsub_auth,
        pubsub_emulator_host=settings.pubsub_emulator_host,
        logger=logger,
    )


def _get_pubsub_service_account() -> str:
    """
    Get the expected Pub/Sub service account email for OIDC verification.

    @raises HTTPException: 503 if service account is not configured
    """
    return require_pubsub_service_account(settings.pubsub_service_account_email)


def _get_pubsub_audience() -> str:
    """
    Get the expected audience for Pub/Sub OIDC token verification.

    @raises HTTPException: 503 if audience is not configured
    """
    return require_pubsub_audience(settings.pubsub_audience)


async def verify_pubsub_token(
    authorization: str | None = Header(None, alias="Authorization"),
) -> bool:
    """
    Verify Pub/Sub push subscription OIDC JWT token.

    @raises HTTPException: 401 if invalid or missing, 403 if unauthorized, 503 if misconfigured
    """
    if _is_local_development_mode():
        logger.debug(
            "Skipping Pub/Sub auth (local development mode with emulator at %s)",
            settings.pubsub_emulator_host,
        )
        return True

    if not authorization:
        logger.warning("Missing Pub/Sub Authorization header")
        raise HTTPException(status_code=401, detail="Missing Authorization header")

    if not authorization.startswith("Bearer "):
        logger.warning("Invalid Pub/Sub authorization format")
        raise HTTPException(status_code=401, detail="Invalid authorization format")

    token = authorization[7:]  # Remove "Bearer " prefix
    verify_pubsub_oidc_token(
        token=token,
        expected_audience=_get_pubsub_audience(),
        resolve_service_account=_get_pubsub_service_account,
        logger=logger,
    )
    return True


# =============================================================================
# FastAPI Application
# =============================================================================


app = create_app(
    title="Enrichment Pipeline API",
    description="Multi-stage pipeline for poster enrichment: vision analysis, entity enrichment, and PulseScript compilation",
    version="3.0.0",
    service_name="enrichment-worker",
)

# Global instances
_worker: EnrichmentWorker | None = None
_runner: LocalEnrichmentRunner | None = None


@app.on_event("startup")
async def startup() -> None:
    """Initialize worker and service on startup."""
    global _worker, _runner

    # SECURITY: Fail fast if auth bypass is misconfigured
    _validate_auth_bypass_safety()

    logger.info("🚀 Initializing enrichment worker...")
    config = load_config()
    worker = EnrichmentWorker(config)
    await worker.initialize()
    _worker = worker

    _runner = LocalEnrichmentRunner(worker.db_pool, worker.config)

    await worker.start_job_queue(_runner)

    logger.info("✅ Enrichment worker, runner, and job queue ready")


@app.on_event("shutdown")
async def shutdown() -> None:
    """Cleanup on shutdown."""
    global _worker
    if _worker:
        await _worker.shutdown()


def get_enrichment_runner() -> LocalEnrichmentRunner:
    """Dependency injection for LocalEnrichmentRunner."""
    if _runner is None:
        raise HTTPException(status_code=503, detail="Service not initialized")
    return _runner


def get_worker() -> EnrichmentWorker:
    """Dependency injection for EnrichmentWorker."""
    if _worker is None:
        raise HTTPException(status_code=503, detail="Worker not initialized")
    return _worker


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


@app.post("/pubsub-push")
async def pubsub_push_handler(
    request: Request,
    *,
    _token_verified: bool = Depends(verify_pubsub_token),  # noqa: ARG001, B008
    runner: LocalEnrichmentRunner = Depends(get_enrichment_runner),  # noqa: B008
    worker: EnrichmentWorker = Depends(get_worker),  # noqa: B008
) -> dict[str, object]:
    """
    Full Enrichment Pipeline (Stages 2-4).

    Triggered by Pub/Sub push subscription after poster ingestion.
    Requires Authorization header with OIDC Bearer token.

    Pipeline:
        Stage 2 - Vision Analysis & Context Building
        Stage 3 - Entity Enrichment
        Stage 4 - PulseScript Compilation

    Output: Compiled PulseScript stored in posters.compiled_pulse_script
    Final status: 'compiled'

    Message format: {'message': {'attributes': {'poster_id': '<uuid>'}}}
    """
    try:
        return await process_pubsub_push(
            request=request,
            payload_model=PubSubPushRequest,
            runner=runner,
            worker=worker,
            logger=logger,
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Pub/Sub handler error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


async def _parse_pubsub_payload(
    request: Request,
) -> tuple[PubSubPushRequest | None, dict[str, object] | None]:
    payload, error_response = await parse_pubsub_payload(
        request=request,
        payload_model=PubSubPushRequest,
        logger=logger,
    )
    if payload is None:
        return None, error_response
    validated_payload = PubSubPushRequest.model_validate(payload.model_dump())
    return validated_payload, error_response


async def _is_already_compiled(worker: EnrichmentWorker, poster_id: str) -> bool:
    return await is_poster_already_compiled(worker, poster_id)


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
                "name": "PulseScript Compilation",
                "description": "Transform context document into frontend-ready PulseScript markdown",
                "output_status": "compiled",
            },
        },
        "endpoints": {
            "pubsub-push": "POST /pubsub-push - Full pipeline (Stages 2-4), triggered by Pub/Sub",
            "health": "GET /health - Health check",
        },
    }
