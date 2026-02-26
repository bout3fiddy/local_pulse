"""Health check routes."""

from __future__ import annotations

import logging

from fastapi import APIRouter

from local_pulse.public_runtime.database import db
from local_pulse.shared.settings import settings

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/health")
async def health_check() -> dict[str, str]:
    """
    Health check endpoint.
    """
    # Test database connection
    db_status = "disconnected"
    try:
        if db.pool:
            async with db.pool.acquire() as conn:
                await conn.fetchval("SELECT 1")
            db_status = "connected"
        else:
            db_status = "no_pool"
    except Exception as exc:
        # Health check endpoints must always return a response, even when database is unavailable.
        # This allows monitoring systems to detect degraded state without causing cascading failures.
        # The error is logged for debugging, but we return a degraded status instead of raising.
        logger.error("Health check database test failed: %s", exc)
        db_status = f"error: {str(exc)}"

    return {
        "status": "healthy" if db_status == "connected" else "degraded",
        "service": settings.app_name,
        "database": db_status,
    }
