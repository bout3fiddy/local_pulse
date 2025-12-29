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
    - DIP: Uses EnrichmentService abstraction for pipeline logic
    - OCP: Pipeline stages can be modified in service layer
"""

import logging
import os
import secrets
from typing import Optional

from fastapi import Depends, Header, HTTPException, Request

from apps.enrichment.config import load_config
from apps.enrichment.main import EnrichmentWorker
from apps.enrichment.services.enrichment_service import (
    EnrichmentService,
    PipelineResult,
    PipelineStage,
)
from apps.shared.fastapi_app import configure_logging, create_app

# Configure logging with standardized format
configure_logging()

logger = logging.getLogger(__name__)


# =============================================================================
# Pub/Sub Authentication
# =============================================================================


def _get_pubsub_service_account() -> str:
    """
    Get the expected Pub/Sub service account email for OIDC verification.

    The service account must be configured for each GCP project to prevent
    authorization failures with confusing 403 errors.

    @return: Service account email that Pub/Sub uses for OIDC tokens
    @raises HTTPException: 503 if service account is not configured
    """
    service_account = os.getenv("PUBSUB_SERVICE_ACCOUNT_EMAIL")
    if not service_account:
        raise HTTPException(
            status_code=503,
            detail="PUBSUB_SERVICE_ACCOUNT_EMAIL environment variable not configured. "
            "Set it to the Pub/Sub push subscription service account email for secure OIDC verification.",
        )
    return service_account


def _get_pubsub_audience() -> str:
    """
    Get the expected audience for Pub/Sub OIDC token verification.

    The audience must match the Cloud Run service URL that Pub/Sub is configured to push to.

    @return: Expected audience (Cloud Run service URL)
    @raises HTTPException: 503 if audience is not configured
    """
    audience = os.getenv("PUBSUB_AUDIENCE")
    if not audience:
        raise HTTPException(
            status_code=503,
            detail="PUBSUB_AUDIENCE environment variable not configured. "
            "Set it to the Cloud Run service URL for secure OIDC verification.",
        )
    return audience


async def verify_pubsub_token(
    authorization: str | None = Header(None, alias="Authorization"),
) -> bool:
    """
    Verify Pub/Sub push subscription OIDC JWT token.

    Validates the JWT token sent by Google Pub/Sub push subscriptions.
    Verifies the token signature, audience, issuer, and service account email.

    @param authorization: Authorization header containing Bearer token
    @return: True if valid
    @raises HTTPException: 401 if invalid or missing, 403 if unauthorized, 503 if misconfigured
    """
    if os.getenv("SKIP_PUBSUB_AUTH") == "true":
        logger.debug("Skipping Pub/Sub auth (local development mode)")
        return True

    if not authorization:
        logger.warning("Missing Pub/Sub Authorization header")
        raise HTTPException(status_code=401, detail="Missing Authorization header")

    if not authorization.startswith("Bearer "):
        logger.warning("Invalid Pub/Sub authorization format")
        raise HTTPException(status_code=401, detail="Invalid authorization format")

    token = authorization[7:]  # Remove "Bearer " prefix

    try:
        import google.auth.transport.requests
        from google.oauth2 import id_token

        expected_audience = _get_pubsub_audience()

        request = google.auth.transport.requests.Request()
        claims = id_token.verify_oauth2_token(token, request, audience=expected_audience)

        issuer = claims.get("iss", "")
        if issuer not in ("accounts.google.com", "https://accounts.google.com"):
            logger.warning(f"Invalid Pub/Sub token issuer: {issuer}")
            raise HTTPException(status_code=403, detail="Invalid token issuer")

        email = claims.get("email", "")
        expected_email = _get_pubsub_service_account()
        if not secrets.compare_digest(email, expected_email):
            logger.warning(
                f"Unexpected Pub/Sub service account: {email} (expected {expected_email})"
            )
            raise HTTPException(status_code=403, detail="Unauthorized service account")

        if not claims.get("email_verified", False):
            logger.warning(f"Pub/Sub token email not verified: {email}")
            raise HTTPException(status_code=403, detail="Email not verified")

        logger.debug(f"Pub/Sub token verified for: {email}")
        return True

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Pub/Sub token verification failed: {e}")
        raise HTTPException(status_code=401, detail="Invalid Pub/Sub token") from e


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
_worker: Optional[EnrichmentWorker] = None
_enrichment_service: Optional[EnrichmentService] = None


@app.on_event("startup")
async def startup() -> None:
    """Initialize worker and service on startup."""
    global _worker, _enrichment_service

    logger.info("🚀 Initializing enrichment worker...")
    config = load_config()
    worker = EnrichmentWorker(config)
    await worker.initialize()
    _worker = worker

    # Create the enrichment service (DIP: service is injected with dependencies)
    _enrichment_service = EnrichmentService(worker.db_pool, worker.config)

    logger.info("✅ Enrichment worker and service ready")


@app.on_event("shutdown")
async def shutdown() -> None:
    """Cleanup on shutdown."""
    global _worker
    if _worker:
        await _worker.shutdown()


def get_enrichment_service() -> EnrichmentService:
    """Dependency injection for EnrichmentService."""
    if _enrichment_service is None:
        raise HTTPException(status_code=503, detail="Service not initialized")
    return _enrichment_service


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
        "service_initialized": _enrichment_service is not None,
    }


@app.post("/pubsub-push")
async def pubsub_push_handler(
    request: Request,
    *,
    _token_verified: bool = Depends(verify_pubsub_token),  # noqa: ARG001, B008
    service: EnrichmentService = Depends(get_enrichment_service),  # noqa: B008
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
        body = await request.json()

        # Extract poster_id from Pub/Sub message attributes
        poster_id = body.get("message", {}).get("attributes", {}).get("poster_id")

        if not poster_id:
            logger.warning("⚠️  Pub/Sub message missing poster_id attribute")
            return {"status": "ignored", "reason": "missing_poster_id"}

        logger.info(f"📨 Received Pub/Sub message for poster_id={poster_id}")

        # Run the pipeline (SRP: business logic is in service, not here)
        result = await service.run_pipeline(poster_id)

        # Handle result
        if result.success:
            worker.stats["successful"] += 1
            return {"status": "success", **result.to_dict()}

        # Pipeline failed - mark poster and return error
        worker.stats["failed"] += 1
        await _handle_pipeline_failure(service, result)

        # Determine response status based on how far we got
        if PipelineStage.VISION_ANALYSIS not in result.stages_completed:
            return {"status": "failed", **result.to_dict()}

        return {"status": "partial", **result.to_dict()}

    except Exception as e:
        logger.error(f"❌ Pub/Sub handler error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


async def _handle_pipeline_failure(
    service: EnrichmentService,
    result: PipelineResult,
) -> None:
    """Handle pipeline failure by marking poster as failed."""
    if not result.final_error:
        return

    # Determine which stage failed
    for stage in [
        PipelineStage.COMPILATION,
        PipelineStage.ENTITY_ENRICHMENT,
        PipelineStage.VISION_ANALYSIS,
    ]:
        if stage in result.stage_results and not result.stage_results[stage].success:
            error_message = f"Stage ({stage.value}): {result.final_error}"
            await service.mark_failed(result.poster_id, error_message)
            break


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
