"""
Enrichment Worker FastAPI Service

Purpose:
    HTTP API for enrichment worker triggered by Cloud Tasks.
    Processes pending posters on demand.
"""

import logging
import os
import secrets
from typing import Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from pydantic import BaseModel

from apps.enrichment.config import load_config
from apps.enrichment.main import EnrichmentWorker
from apps.shared.sentry_config import init_sentry

logger = logging.getLogger(__name__)

# Configure logging
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)


def _get_admin_secret() -> str | None:
    """
    Get admin secret from environment or Secret Manager.

    Checks ADMIN_SECRET env var first, falls back to Secret Manager.

    @return: The admin secret, or None if not configured
    @rtype: str | None
    """
    secret = os.getenv("ADMIN_SECRET")
    if secret:
        return secret

    # Try Secret Manager
    try:
        from google.cloud import secretmanager

        client = secretmanager.SecretManagerServiceClient()
        project_id = os.getenv("GCP_PROJECT") or os.getenv("GCLOUD_PROJECT") or "localpulse-469114"
        secret_name = f"projects/{project_id}/secrets/ADMIN_SECRET/versions/latest"
        response = client.access_secret_version(request={"name": secret_name})
        return response.payload.data.decode("UTF-8")
    except Exception as e:
        logger.warning(f"Could not load ADMIN_SECRET from Secret Manager: {e}")
        return None


def _get_pubsub_service_account() -> str:
    """
    Get the expected Pub/Sub service account email for OIDC verification.

    @return: Service account email that Pub/Sub uses for OIDC tokens
    @rtype: str
    """
    return os.getenv(
        "PUBSUB_SERVICE_ACCOUNT_EMAIL", "940133235587-compute@developer.gserviceaccount.com"
    )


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


async def verify_admin_secret(
    x_admin_secret: str = Header(..., alias="X-Admin-Secret"),
) -> bool:
    """
    Verify admin secret for protected endpoints.

    Requires X-Admin-Secret header matching ADMIN_SECRET env var or Secret Manager.
    Uses constant-time comparison to prevent timing attacks.

    @param x_admin_secret: Admin secret from request header
    @return: True if valid
    @raises HTTPException: 401 if invalid, 503 if not configured
    """
    expected = _get_admin_secret()
    if not expected:
        raise HTTPException(
            status_code=503,
            detail="Admin endpoints not configured. Set ADMIN_SECRET environment variable or Secret Manager.",
        )

    if not secrets.compare_digest(x_admin_secret, expected):
        logger.warning("Invalid admin secret attempt")
        raise HTTPException(status_code=401, detail="Invalid admin credentials")

    return True


async def verify_pubsub_token(
    authorization: str = Header(..., alias="Authorization"),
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
        email = claims.get("email", "")
        expected_email = _get_pubsub_service_account()
        if email != expected_email:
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
    title="Enrichment Worker API",
    description="Background worker for poster enrichment triggered by Cloud Tasks",
    version="1.0.0",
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


class ProcessRequest(BaseModel):
    """Request model for process endpoint."""

    poster_id: Optional[str] = None  # Optional - processes any pending if not specified


class PreEnrichRequest(BaseModel):
    """Request model for pre-enrich endpoint."""

    poster_id: Optional[str] = None  # Optional - processes batch if not specified


class DeepEnrichRequest(BaseModel):
    """Request model for deep-enrich endpoint."""

    poster_id: Optional[str] = None  # Optional - processes batch if not specified


@app.post("/pre-enrich")
@app.post("/enrich/vision")  # New semantic alias - Stage 2: Vision + Context Doc
async def pre_enrich_posters(
    request: PreEnrichRequest | None = None,
    *,
    _admin_verified: bool = Depends(verify_admin_secret),  # noqa: ARG001
):
    """
    Process pending posters for pre-enrichment (Stage 2).

    Requires X-Admin-Secret header for authentication.

    Builds Context Doc from websites, runs vision analysis, resolves venue.
    Produces Preview Card data (NO entity descriptions - that's Stage 3).

    Alias: POST /enrich/vision
    """
    if request is None:
        request = PreEnrichRequest()
    if _worker is None:
        raise HTTPException(status_code=503, detail="Worker not initialized")

    try:
        from apps.enrichment.pre_enrichment import PreEnrichmentProcessor

        processor = PreEnrichmentProcessor(_worker.db_pool, _worker.config)

        # If specific poster_id provided, process just that one
        if request.poster_id:
            logger.info(f"Processing pre-enrichment for poster_id={request.poster_id}")
            result = await processor.process(request.poster_id)

            if result.success:
                return {
                    "status": "success",
                    "poster_id": result.poster_id,
                    "processing_time": result.processing_time,
                    "entities_found": len(result.vision_result.get("entities", []))
                    if result.vision_result
                    else 0,
                    "venue_resolved": result.venue_data is not None,
                }
            else:
                raise HTTPException(
                    status_code=500, detail=f"Pre-enrichment failed: {result.error}"
                )

        # Otherwise, process batch of pending_pre_enrichment posters
        async with _worker.db_pool.acquire() as conn:
            posters = await conn.fetch(
                """
                SELECT poster_id
                FROM posters
                WHERE status = 'pending_pre_enrichment'
                ORDER BY created_at ASC
                LIMIT $1
                FOR UPDATE SKIP LOCKED
            """,
                _worker.config.batch_size,
            )

        processed = 0
        successful = 0
        failed = 0
        errors = []

        for poster_row in posters:
            poster_id = str(poster_row["poster_id"])
            result = await processor.process(poster_id)

            # Increment processed counter for all attempts (success or failure)
            processed += 1

            if result.success:
                successful += 1
            else:
                failed += 1
                errors.append({"poster_id": poster_id, "error": result.error or "Unknown error"})
                # Mark as failed in database (acquire new connection for update)
                async with _worker.db_pool.acquire() as update_conn:
                    await update_conn.execute(
                        """
                        UPDATE posters
                        SET status = 'failed', failed_reason = $1
                        WHERE poster_id = $2
                    """,
                        result.error or "Unknown error",
                        poster_id,
                    )

        return {
            "status": "success",
            "processed": processed,
            "successful": successful,
            "failed": failed,
            "errors": errors,
        }

    except Exception as e:
        logger.error(f"❌ Pre-enrichment processing failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.post("/deep-enrich")
@app.post(
    "/enrich/compile"
)  # New semantic alias - Stage 3: External enrichment + Pulse Script compilation
async def deep_enrich_posters(
    request: DeepEnrichRequest | None = None,
    *,
    _admin_verified: bool = Depends(verify_admin_secret),  # noqa: ARG001
):
    """
    Process posters for deep enrichment (Stage 3).

    Requires X-Admin-Secret header for authentication.

    Enriches entities with Spotify and Google Places data,
    then compiles the Pulse Script from the context document.

    Alias: POST /enrich/compile
    """
    if request is None:
        request = DeepEnrichRequest()
    if _worker is None:
        raise HTTPException(status_code=503, detail="Worker not initialized")

    try:
        from apps.enrichment.deep_enrichment import DeepEnrichmentProcessor

        processor = DeepEnrichmentProcessor(_worker.db_pool, _worker.config)

        # If specific poster_id provided, process just that one
        if request.poster_id:
            logger.info(f"Processing deep enrichment for poster_id={request.poster_id}")
            result = await processor.process(request.poster_id)

            if result.success:
                return {
                    "status": "success",
                    "poster_id": result.poster_id,
                    "entities_enriched": result.entities_enriched,
                    "cache_hits": result.cache_hits,
                    "cache_misses": result.cache_misses,
                    "processing_time": result.processing_time,
                }
            else:
                raise HTTPException(
                    status_code=500, detail=f"Deep enrichment failed: {result.error}"
                )

        # Otherwise, process batch of pending_deep_enrichment posters
        # Also include 'enriched' posters that have completed Stage 2 but not Stage 3
        # (Stage 2 sets status to 'enriched', but Stage 3 is optional polish)
        async with _worker.db_pool.acquire() as conn:
            posters = await conn.fetch(
                """
                SELECT p.poster_id
                FROM posters p
                INNER JOIN vision_analysis v ON p.poster_id = v.poster_id
                WHERE p.status IN ('pending_deep_enrichment', 'enriched')
                  -- Must have completed Stage 2 (has vision_analysis)
                  -- Skip if already deep-enriched (has non-venue entities with descriptions)
                  -- Note: Venue entities don't get descriptions in Stage 3, so we check for non-venue entities
                  AND NOT EXISTS (
                      SELECT 1 FROM entities e
                      WHERE e.poster_id = p.poster_id
                      AND e.entity_type != 'venue'
                      AND e.description IS NOT NULL
                      AND e.description != ''
                      LIMIT 1
                  )
                ORDER BY p.created_at ASC
                LIMIT $1
                FOR UPDATE SKIP LOCKED
            """,
                _worker.config.batch_size,
            )

        processed = 0
        successful = 0
        failed = 0
        total_cache_hits = 0
        total_cache_misses = 0
        errors = []

        for poster_row in posters:
            poster_id = str(poster_row["poster_id"])
            result = await processor.process(poster_id)

            processed += 1

            if result.success:
                successful += 1
                total_cache_hits += result.cache_hits
                total_cache_misses += result.cache_misses
            else:
                failed += 1
                errors.append({"poster_id": poster_id, "error": result.error or "Unknown error"})
                # Mark as failed in database
                async with _worker.db_pool.acquire() as update_conn:
                    await update_conn.execute(
                        """
                        UPDATE posters
                        SET status = 'failed', failed_reason = $1
                        WHERE poster_id = $2
                    """,
                        result.error or "Unknown error",
                        poster_id,
                    )

        return {
            "status": "success",
            "processed": processed,
            "successful": successful,
            "failed": failed,
            "total_cache_hits": total_cache_hits,
            "total_cache_misses": total_cache_misses,
            "errors": errors,
        }

    except Exception as e:
        logger.error(f"❌ Deep enrichment processing failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.post("/process")
async def process_posters(
    request: ProcessRequest | None = None,
    *,
    _admin_verified: bool = Depends(verify_admin_secret),  # noqa: ARG001
):
    """
    Process pending posters for enrichment (Stage 3).

    Requires X-Admin-Secret header for authentication.

    NEW: Uses pre-computed vision data from vision_analysis table.
    Can be triggered by Cloud Tasks with specific poster_id,
    or processes a batch of pending posters.
    """
    if request is None:
        request = ProcessRequest()
    if _worker is None:
        raise HTTPException(status_code=503, detail="Worker not initialized")

    try:
        # Use DeepEnrichmentProcessor for Stage 3 enrichment
        logger.info("Using DeepEnrichmentProcessor for enrichment")
        from apps.enrichment.deep_enrichment import DeepEnrichmentProcessor

        processor = DeepEnrichmentProcessor(_worker.db_pool, _worker.config)

        # Fetch posters with pending_enrichment status and completed vision
        async with _worker.db_pool.acquire() as conn:
            posters = await conn.fetch(
                """
                SELECT p.poster_id
                FROM posters p
                JOIN vision_analysis v ON p.poster_id = v.poster_id
                WHERE p.status = 'pending_enrichment'
                ORDER BY p.processing_date ASC
                LIMIT $1
                FOR UPDATE SKIP LOCKED
            """,
                _worker.config.batch_size,
            )

        processed = 0
        for poster_row in posters:
            poster_id = str(poster_row["poster_id"])
            result = await processor.process(poster_id, force=False)

            if result.success:
                _worker.stats["successful"] += 1
                processed += 1
            else:
                _worker.stats["failed"] += 1
                await _worker.mark_failed(poster_id, result.error or "Unknown error")

        return {
            "status": "success",
            "processed": processed,
            "stats": {"successful": _worker.stats["successful"], "failed": _worker.stats["failed"]},
        }

    except Exception as e:
        logger.error(f"❌ Processing failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.get("/health")
async def health():
    """Health check endpoint."""
    return {"status": "healthy", "worker_initialized": _worker is not None}


@app.post("/admin/update-statuses")
async def update_statuses(
    *,
    _admin_verified: bool = Depends(verify_admin_secret),  # noqa: ARG001
):
    """
    Admin endpoint to update all non-enriched posters to pending_enrichment status.

    Requires X-Admin-Secret header for authentication.
    """
    if _worker is None:
        raise HTTPException(status_code=503, detail="Worker not initialized")

    try:
        async with _worker.db_pool.acquire() as conn:
            # Update all posters that aren't enriched to pending_enrichment
            result = await conn.execute("""
                UPDATE posters
                SET status = 'pending_enrichment'
                WHERE status != 'enriched' OR status IS NULL
            """)

            # Count pending
            count = await conn.fetchval("""
                SELECT COUNT(*) FROM posters WHERE status = 'pending_enrichment'
            """)

            return {
                "status": "success",
                "updated": result.split()[-1] if result else "0",
                "total_pending": count,
            }
    except Exception as e:
        logger.error(f"❌ Status update failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.get("/admin/posters/{poster_id}/costs")
async def get_poster_costs(
    poster_id: str,
    *,
    _admin_verified: bool = Depends(verify_admin_secret),  # noqa: ARG001
):
    """
    Admin endpoint to retrieve cost breakdown for a specific poster.

    Requires X-Admin-Secret header for authentication.
    Returns aggregated costs and detailed API call metrics.
    """
    if _worker is None:
        raise HTTPException(status_code=503, detail="Worker not initialized")

    try:
        async with _worker.db_pool.acquire() as conn:
            # Get aggregated costs
            cost_summary = await conn.fetchrow(
                """
                SELECT
                    total_cost_usd,
                    llm_cost_usd,
                    cse_cost_usd,
                    places_cost_usd,
                    firecrawl_cost_usd,
                    spotify_cost_usd,
                    other_costs_usd,
                    tokens_input_total,
                    tokens_output_total,
                    llm_calls_count,
                    cse_calls_count,
                    places_calls_count,
                    firecrawl_calls_count,
                    spotify_calls_count,
                    other_calls_count,
                    last_run_id,
                    last_updated
                FROM poster_costs
                WHERE poster_id = $1
            """,
                poster_id,
            )

            # Get recent API call metrics (last 50)
            call_metrics = await conn.fetch(
                """
                SELECT
                    id,
                    run_id,
                    stage,
                    provider,
                    model,
                    operation,
                    tokens_input,
                    tokens_output,
                    queries_count,
                    cost_usd,
                    metadata,
                    duration_ms,
                    success,
                    error_message,
                    created_at
                FROM api_call_metrics
                WHERE poster_id = $1
                ORDER BY created_at DESC
                LIMIT 50
            """,
                poster_id,
            )

            if not cost_summary:
                return {
                    "poster_id": poster_id,
                    "costs": None,
                    "message": "No cost data found for this poster",
                }

            # Format response
            return {
                "poster_id": poster_id,
                "costs": {
                    "total_cost_usd": float(cost_summary["total_cost_usd"]),
                    "breakdown": {
                        "llm": {
                            "cost_usd": float(cost_summary["llm_cost_usd"]),
                            "calls": cost_summary["llm_calls_count"],
                            "tokens_input": cost_summary["tokens_input_total"],
                            "tokens_output": cost_summary["tokens_output_total"],
                        },
                        "google_cse": {
                            "cost_usd": float(cost_summary["cse_cost_usd"]),
                            "calls": cost_summary["cse_calls_count"],
                        },
                        "google_places": {
                            "cost_usd": float(cost_summary["places_cost_usd"]),
                            "calls": cost_summary["places_calls_count"],
                        },
                        "firecrawl": {
                            "cost_usd": float(cost_summary["firecrawl_cost_usd"]),
                            "calls": cost_summary["firecrawl_calls_count"],
                        },
                        "spotify": {
                            "cost_usd": float(cost_summary["spotify_cost_usd"]),
                            "calls": cost_summary["spotify_calls_count"],
                        },
                        "other": {
                            "cost_usd": float(cost_summary["other_costs_usd"]),
                            "calls": cost_summary["other_calls_count"],
                        },
                    },
                    "last_run_id": str(cost_summary["last_run_id"])
                    if cost_summary["last_run_id"]
                    else None,
                    "last_updated": cost_summary["last_updated"].isoformat()
                    if cost_summary["last_updated"]
                    else None,
                },
                "recent_calls": [
                    {
                        "id": str(row["id"]),
                        "run_id": str(row["run_id"]),
                        "stage": row["stage"],
                        "provider": row["provider"],
                        "model": row["model"],
                        "operation": row["operation"],
                        "tokens_input": row["tokens_input"],
                        "tokens_output": row["tokens_output"],
                        "queries_count": row["queries_count"],
                        "cost_usd": float(row["cost_usd"]),
                        "duration_ms": float(row["duration_ms"]) if row["duration_ms"] else 0.0,
                        "success": row["success"],
                        "error_message": row["error_message"],
                        "metadata": row["metadata"],
                        "created_at": row["created_at"].isoformat() if row["created_at"] else None,
                    }
                    for row in call_metrics
                ],
            }
    except Exception as e:
        logger.error(f"❌ Failed to retrieve cost data: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.post("/pubsub-push")
async def pubsub_push_handler(
    request: Request,
    *,
    _token_verified: bool = Depends(verify_pubsub_token),  # noqa: ARG001
):
    """
    Handle Pub/Sub push subscription messages.

    Requires X-Pubsub-Token header for authentication.

    Triggers the 3-stage enrichment pipeline:
    - Stage 2: Pre-enrichment (vision analysis, venue resolution)
    - Stage 3: Deep enrichment (entity enrichment)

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

        # Stage 2: Pre-enrichment
        from apps.enrichment.pre_enrichment import PreEnrichmentProcessor

        pre_processor = PreEnrichmentProcessor(_worker.db_pool, _worker.config)
        pre_result = await pre_processor.process(poster_id)

        if not pre_result.success:
            logger.error(f"❌ Pre-enrichment failed for {poster_id}: {pre_result.error}")
            _worker.stats["failed"] += 1
            return {
                "status": "failed",
                "poster_id": poster_id,
                "stage": "pre_enrichment",
                "error": pre_result.error,
            }

        logger.info(
            f"✅ Pre-enrichment completed for {poster_id} ({pre_result.processing_time:.2f}s)"
        )

        # Stage 3: Deep enrichment
        from apps.enrichment.deep_enrichment import DeepEnrichmentProcessor

        deep_processor = DeepEnrichmentProcessor(_worker.db_pool, _worker.config)
        deep_result = await deep_processor.process(poster_id)

        if not deep_result.success:
            logger.warning(f"⚠️  Deep enrichment failed for {poster_id}: {deep_result.error}")
            # Still return partial success - poster has Stage 2 data
            return {
                "status": "partial",
                "poster_id": poster_id,
                "stage": "deep_enrichment",
                "error": deep_result.error,
            }

        logger.info(
            f"✅ Deep enrichment completed for {poster_id} ({deep_result.processing_time:.2f}s)"
        )

        _worker.stats["successful"] += 1

        return {
            "status": "success",
            "poster_id": poster_id,
            "pre_enrichment_time": pre_result.processing_time,
            "deep_enrichment_time": deep_result.processing_time,
            "entities_enriched": deep_result.entities_enriched,
        }

    except Exception as e:
        logger.error(f"❌ Pub/Sub handler error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.get("/")
async def root():
    """Root endpoint."""
    return {
        "service": "Enrichment Worker API",
        "version": "2.0.0",
        "triggers": ["pubsub_push", "manual_process_api"],
        "endpoints": {
            "pre-enrich": "POST /pre-enrich (Stage 2: Vision + Context Doc) [alias: /enrich/vision]",
            "deep-enrich": "POST /deep-enrich (Stage 3: External enrichment + Pulse Script) [alias: /enrich/compile]",
            "pubsub-push": "POST /pubsub-push (auto-triggered by Pub/Sub)",
            "process": "POST /process (manual batch trigger - Stage 3 legacy)",
            "health": "GET /health",
            "admin/update-statuses": "POST /admin/update-statuses",
            "admin/posters/{poster_id}/costs": "GET /admin/posters/{poster_id}/costs",
        },
    }
