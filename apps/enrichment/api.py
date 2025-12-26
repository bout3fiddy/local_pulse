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
"""

import logging
import os
import secrets
from typing import Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Request

from apps.enrichment.config import load_config
from apps.enrichment.main import EnrichmentWorker
from apps.shared.sentry_config import init_sentry

logger = logging.getLogger(__name__)

# Configure logging
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)


def _get_pubsub_service_account() -> str:
    """
    Get the expected Pub/Sub service account email for OIDC verification.

    The service account must be configured for each GCP project to prevent
    authorization failures with confusing 403 errors.

    @return: Service account email that Pub/Sub uses for OIDC tokens
    @rtype: str
    @raises HTTPException: 503 if service account is not configured
    """
    service_account = os.getenv("PUBSUB_SERVICE_ACCOUNT_EMAIL")
    if not service_account:
        # In production, this MUST be configured. Fail securely with clear message.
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
    This prevents token replay attacks where tokens issued for other services could be
    used to invoke this endpoint.

    @return: Expected audience (Cloud Run service URL)
    @rtype: str
    @raises HTTPException: 503 if audience is not configured
    """
    audience = os.getenv("PUBSUB_AUDIENCE")
    if not audience:
        # In production, this MUST be configured. Fail securely.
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

    Security: This function enforces strict audience validation to prevent token
    replay attacks (CWE-287/CWE-345). Tokens issued for other services cannot be
    used to invoke this endpoint.

    @param authorization: Authorization header containing Bearer token
    @return: True if valid
    @raises HTTPException: 401 if invalid or missing, 403 if unauthorized, 503 if misconfigured
    """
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

        # Get expected audience (Cloud Run service URL) - fails securely if not configured
        expected_audience = _get_pubsub_audience()

        # Verify the token with strict audience validation
        # This prevents token replay attacks where tokens issued for other services
        # (with the same service account) could be used to invoke this endpoint
        request = google.auth.transport.requests.Request()
        claims = id_token.verify_oauth2_token(token, request, audience=expected_audience)

        # Verify issuer is Google
        issuer = claims.get("iss", "")
        if issuer not in ("accounts.google.com", "https://accounts.google.com"):
            logger.warning(f"Invalid Pub/Sub token issuer: {issuer}")
            raise HTTPException(status_code=403, detail="Invalid token issuer")

        # Verify service account email matches expected
        # Use constant-time comparison to prevent timing attacks (security best practice)
        email = claims.get("email", "")
        expected_email = _get_pubsub_service_account()
        if not secrets.compare_digest(email, expected_email):
            logger.warning(
                f"Unexpected Pub/Sub service account: {email} (expected {expected_email})"
            )
            raise HTTPException(status_code=403, detail="Unauthorized service account")

        # Optionally verify email is verified (defense in depth)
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


# Initialize Sentry for error tracking and performance monitoring
init_sentry(service_name="enrichment-worker")

# Create FastAPI app
app = FastAPI(
    title="Enrichment Pipeline API",
    description="Multi-stage pipeline for poster enrichment: vision analysis, entity enrichment, and PulseScript compilation",
    version="3.0.0",
)

# Global worker instance
_worker: Optional[EnrichmentWorker] = None


@app.on_event("startup")
async def startup():
    """Initialize worker on startup."""
    global _worker

    logger.info("🚀 Initializing enrichment worker...")
    config = load_config()
    _worker = EnrichmentWorker(config)
    await _worker.initialize()
    logger.info("✅ Enrichment worker ready")


@app.on_event("shutdown")
async def shutdown():
    """Cleanup on shutdown."""
    global _worker
    if _worker:
        await _worker.shutdown()


@app.get("/health")
async def health():
    """Health check endpoint."""
    return {"status": "healthy", "worker_initialized": _worker is not None}


@app.post("/pubsub-push")
async def pubsub_push_handler(
    request: Request,
    *,
    _token_verified: bool = Depends(verify_pubsub_token),  # noqa: ARG001
):
    """
    Full Enrichment Pipeline (Stages 2-4).

    Triggered by Pub/Sub push subscription after poster ingestion.
    Requires Authorization header with OIDC Bearer token.

    Pipeline:
        Stage 2 - Vision Analysis & Context Building:
            - LLM vision analysis of poster image
            - Web scraping for event/venue information
            - Context document generation
            - Venue resolution via Google Places

        Stage 3 - Entity Enrichment:
            - Spotify data for artists/DJs
            - Google Places data for venues
            - Entity description generation

        Stage 4 - PulseScript Compilation:
            - Transforms context document into PulseScript markdown
            - Produces frontend-ready structured content

    Output: Compiled PulseScript stored in posters.compiled_pulse_script
    Final status: 'compiled'

    Message format: {'message': {'attributes': {'poster_id': '<uuid>'}}}
    """
    if _worker is None:
        raise HTTPException(status_code=503, detail="Worker not initialized")

    try:
        body = await request.json()

        # Extract poster_id from Pub/Sub message attributes
        poster_id = body.get("message", {}).get("attributes", {}).get("poster_id")

        if not poster_id:
            logger.warning("⚠️  Pub/Sub message missing poster_id attribute")
            return {"status": "ignored", "reason": "missing_poster_id"}

        logger.info(f"📨 Received Pub/Sub message for poster_id={poster_id}")

        # Stage 2: Vision Analysis & Context Building
        from apps.enrichment.pre_enrichment import PreEnrichmentProcessor

        pre_processor = PreEnrichmentProcessor(_worker.db_pool, _worker.config)
        pre_result = await pre_processor.process(poster_id)

        if not pre_result.success:
            logger.error(f"❌ Stage 2 failed for {poster_id}: {pre_result.error}")
            _worker.stats["failed"] += 1
            # Mark poster as failed in database so it's visible and won't be stuck
            await _worker.mark_failed(poster_id, f"Stage 2 (vision_analysis): {pre_result.error}")
            return {
                "status": "failed",
                "poster_id": poster_id,
                "stage": "vision_analysis",
                "error": pre_result.error,
            }

        logger.info(f"✅ Stage 2 completed for {poster_id} ({pre_result.processing_time:.2f}s)")

        # Stage 3: Entity Enrichment
        from apps.enrichment.deep_enrichment import DeepEnrichmentProcessor

        deep_processor = DeepEnrichmentProcessor(_worker.db_pool, _worker.config)
        deep_result = await deep_processor.process(poster_id)

        if not deep_result.success:
            logger.warning(f"⚠️  Stage 3 failed for {poster_id}: {deep_result.error}")
            _worker.stats["failed"] += 1
            # Mark as failed - poster has Stage 2 data but enrichment incomplete
            await _worker.mark_failed(
                poster_id, f"Stage 3 (entity_enrichment): {deep_result.error}"
            )
            return {
                "status": "partial",
                "poster_id": poster_id,
                "stage": "entity_enrichment",
                "error": deep_result.error,
            }

        logger.info(f"✅ Stage 3 completed for {poster_id} ({deep_result.processing_time:.2f}s)")

        # Stage 4: PulseScript Compilation
        from apps.enrichment.compiler.pulse_compiler import PulseScriptCompiler

        compiler = PulseScriptCompiler(_worker.db_pool, _worker.config)
        compile_result = await compiler.compile(poster_id, force=True)

        if not compile_result.success:
            logger.warning(f"⚠️  Stage 4 failed for {poster_id}: {compile_result.error}")
            _worker.stats["failed"] += 1
            # Mark as failed - poster has enriched data but compilation incomplete
            await _worker.mark_failed(poster_id, f"Stage 4 (compilation): {compile_result.error}")
            return {
                "status": "partial",
                "poster_id": poster_id,
                "stage": "compilation",
                "error": compile_result.error,
                "vision_time": pre_result.processing_time,
                "enrichment_time": deep_result.processing_time,
                "entities_enriched": deep_result.entities_enriched,
            }

        logger.info(f"✅ Stage 4 completed for {poster_id} ({compile_result.processing_time:.2f}s)")

        _worker.stats["successful"] += 1

        return {
            "status": "success",
            "poster_id": poster_id,
            "vision_time": pre_result.processing_time,
            "enrichment_time": deep_result.processing_time,
            "compilation_time": compile_result.processing_time,
            "entities_enriched": deep_result.entities_enriched,
        }

    except Exception as e:
        logger.error(f"❌ Pub/Sub handler error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.get("/")
async def root():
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
