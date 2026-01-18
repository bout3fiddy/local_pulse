"""Health check routes for admin analytics."""

from __future__ import annotations

import logging

from fastapi import APIRouter

from apps.admin_platform.database import db
from apps.shared.settings import settings

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/health")
async def health_check() -> dict[str, str]:
    db_status = "disconnected"
    try:
        if db.pool:
            async with db.pool.acquire() as conn:
                await conn.fetchval("SELECT 1")
            db_status = "connected"
        else:
            db_status = "no_pool"
    except Exception:
        logger.exception("Health check database test failed")
        db_status = "error"

    return {
        "status": "healthy" if db_status == "connected" else "degraded",
        "service": settings.app_name,
        "database": db_status,
    }
