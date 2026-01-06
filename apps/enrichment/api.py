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
import secrets
from json import JSONDecodeError
from uuid import UUID

import google.auth.transport.requests
from fastapi import Depends, Header, HTTPException, Request
from google.oauth2 import id_token
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from apps.enrichment.config import load_config
from apps.enrichment.main import EnrichmentWorker
from apps.enrichment.services.enrichment_service import (
    EnrichmentService,
    PipelineResult,
    PipelineStage,
)
from apps.enrichment.utils.metrics import get_metrics_snapshot, increment_metric
from apps.shared.fastapi_app import configure_logging, create_app
from apps.shared.settings import settings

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

    This defense-in-depth approach prevents accidental bypass in production:
    - SKIP_PUBSUB_AUTH alone is not enough (could be accidentally set)
    - PUBSUB_EMULATOR_HOST is only set in Docker Compose / local dev

    @return: True if in local development mode with emulator
    """
    skip_auth = settings.skip_pubsub_auth
    emulator_host = settings.pubsub_emulator_host
    return skip_auth and emulator_host is not None


def _validate_auth_bypass_safety() -> None:
    """
    Validate that auth bypass is only enabled in safe local environments.

    Called at startup to fail fast if misconfigured.

    @raises RuntimeError: If SKIP_PUBSUB_AUTH=true without PUBSUB_EMULATOR_HOST
    """
    skip_auth = settings.skip_pubsub_auth
    emulator_host = settings.pubsub_emulator_host

    if skip_auth and not emulator_host:
        raise RuntimeError(
            "SECURITY ERROR: SKIP_PUBSUB_AUTH=true is set but PUBSUB_EMULATOR_HOST is not. "
            "This configuration is not allowed. The auth bypass is only permitted when "
            "using the Pub/Sub emulator in local development. Either:\n"
            "  1. Remove SKIP_PUBSUB_AUTH (recommended for production)\n"
            "  2. Set PUBSUB_EMULATOR_HOST to use the Pub/Sub emulator (local dev only)"
        )

    if skip_auth and emulator_host:
        logger.warning(
            "⚠️  SECURITY WARNING: Pub/Sub authentication bypass is ACTIVE. "
            "This is only safe in local development with the Pub/Sub emulator. "
            f"Emulator host: {emulator_host}"
        )


def _get_pubsub_service_account() -> str:
    """
    Get the expected Pub/Sub service account email for OIDC verification.

    The service account must be configured for each GCP project to prevent
    authorization failures with confusing 403 errors.

    @return: Service account email that Pub/Sub uses for OIDC tokens
    @raises HTTPException: 503 if service account is not configured
    """
    service_account = settings.pubsub_service_account_email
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
    audience = settings.pubsub_audience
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

    try:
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
_worker: EnrichmentWorker | None = None
_enrichment_service: EnrichmentService | None = None


@app.on_event("startup")
async def startup() -> None:
    """Initialize worker and service on startup."""
    global _worker, _enrichment_service

    # SECURITY: Fail fast if auth bypass is misconfigured
    _validate_auth_bypass_safety()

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
        "metrics": get_metrics_snapshot(),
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
        try:
            body = await request.json()
        except JSONDecodeError as exc:
            logger.warning("⚠️  Invalid Pub/Sub JSON: %s", exc)
            increment_metric("invalid_pubsub_payload")
            return {"status": "ignored", "reason": "invalid_json"}

        try:
            payload = PubSubPushRequest.model_validate(body)
        except ValidationError as exc:
            logger.warning("⚠️  Invalid Pub/Sub payload: %s", exc)
            increment_metric("invalid_pubsub_payload")

            is_missing_poster_id = any(
                error.get("loc") == ("message", "attributes", "poster_id")
                and error.get("type") == "missing"
                for error in exc.errors()
            )

            reason = "missing_poster_id" if is_missing_poster_id else "invalid_payload"
            return {"status": "ignored", "reason": reason}

        poster_id = str(payload.message.attributes.poster_id)

        logger.info(f"📨 Received Pub/Sub message for poster_id={poster_id}")

        state = await worker.poster_repository.get_processing_state(poster_id)
        if state.is_compiled():
            increment_metric("duplicate_pubsub")
            logger.info("Skipping duplicate Pub/Sub run for compiled poster_id=%s", poster_id)
            return {"status": "ignored", "reason": "already_compiled"}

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

    except HTTPException:
        raise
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
