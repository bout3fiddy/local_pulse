"""
Ingestion API Routes

Purpose:
    API endpoints for poster ingestion service.
    Thin HTTP adapter: token verification, legacy upload stub, run status, health.
"""

import logging
from typing import Any
from uuid import UUID

from asyncpg import Pool
from fastapi import APIRouter, Depends, HTTPException

from local_pulse.ingestion import __version__
from local_pulse.ingestion.api.auth import authenticate_token
from local_pulse.ingestion.api.responses import (
    HealthResponse,
    RunStatusResponse,
    TokenVerificationResponse,
)
from local_pulse.ingestion.api.state import get_db_pool
from local_pulse.shared.settings import settings

logger = logging.getLogger(__name__)

router = APIRouter()


# =============================================================================
# Internal Helpers
# =============================================================================


def _build_run_status_response(row: dict[str, Any], run_id: str) -> RunStatusResponse:
    status = str(row["status"])
    # Legacy rows may carry "enriched" (pre-Phase 4 decommission); new events go
    # straight to "compiled" via PublishService.
    is_ready = status in ("enriched", "compiled")
    # No new posters enter "pending_enrichment" after the enrichment pipeline
    # removal, but legacy CLI clients may still poll rows with this status.
    is_processing = status == "pending_enrichment"
    is_rejected = row["is_safe"] is False
    is_failed = status == "failed"
    published = True if row["published"] is None else bool(row["published"])
    event_url = f"{settings.site_url.rstrip('/')}/event/{run_id}/" if is_ready else None

    return RunStatusResponse(
        run_id=run_id,
        poster_id=run_id,
        status=status,
        is_ready=is_ready,
        is_processing=is_processing,
        is_rejected=is_rejected,
        rejection_reason=row["rejection_reason"] if is_rejected else None,
        is_failed=is_failed,
        failed_reason=row["failed_reason"] if is_failed else None,
        title=row["title"],
        published=published,
        event_url=event_url,
        terminal=is_ready or is_rejected or is_failed,
    )


# =============================================================================
# Route Handlers
# =============================================================================


@router.get("/token/verify", response_model=TokenVerificationResponse)
async def verify_cli_token(
    user_email: str = Depends(authenticate_token),  # noqa: B008
) -> TokenVerificationResponse:
    """Validate the bearer token without enforcing the upload allowlist."""

    return TokenVerificationResponse(email=user_email)


@router.post("/upload")
async def upload_poster() -> None:
    """Legacy upload endpoint — permanently retired."""
    raise HTTPException(
        status_code=410,
        detail={
            "error": "endpoint_retired",
            "message": (
                "POST /api/v1/upload has been retired. Use POST /api/drafts "
                "+ POST /api/drafts/{id}/media + PATCH /api/drafts/{id} "
                "+ POST /api/drafts/{id}/publish instead. Upgrade "
                "@localpulse/cli to 1.0.0 or later."
            ),
        },
    )


@router.get("/runs/{run_id}/status", response_model=RunStatusResponse)
async def get_run_status(
    run_id: UUID,
    db_pool: Pool = Depends(get_db_pool),  # noqa: B008
    user_email: str = Depends(authenticate_token),  # noqa: B008
) -> RunStatusResponse:
    """Return CLI polling status for a previously accepted upload."""

    normalized_run_id = str(run_id)

    try:
        async with db_pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                SELECT
                    p.poster_id,
                    p.status,
                    p.uploaded_by,
                    p.failed_reason,
                    p.published,
                    e.title,
                    e.is_safe,
                    e.rejection_reason
                FROM posters p
                LEFT JOIN events e ON p.poster_id = e.poster_id
                WHERE p.poster_id = $1
                LIMIT 1
                """,
                normalized_run_id,
            )
    except Exception as exc:
        logger.error("Error fetching CLI run status: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to fetch run status") from exc

    if not row:
        raise HTTPException(status_code=404, detail="Ingest run not found")

    owner_email = str(row["uploaded_by"] or "").strip().lower()
    if owner_email != user_email.strip().lower():
        raise HTTPException(status_code=403, detail="Not authorized to view this ingest run")

    return _build_run_status_response(dict(row), normalized_run_id)


@router.get("/health", response_model=HealthResponse)
async def health_check(db_pool: Pool = Depends(get_db_pool)) -> HealthResponse:  # noqa: B008
    """
    Health check endpoint.

    Verifies:
    - API is running
    - Database is connected
    """
    # Check database connection
    try:
        async with db_pool.acquire() as conn:
            await conn.fetchval("SELECT 1")
        db_connected = True
    except Exception as e:
        logger.error("Database health check failed: %s", e)
        db_connected = False

    return HealthResponse(
        status="healthy" if db_connected else "degraded",
        version=__version__,
        database_connected=db_connected,
    )
