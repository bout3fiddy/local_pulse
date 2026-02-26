"""Health check routes for admin analytics."""

from __future__ import annotations

import logging

import asyncpg
from fastapi import APIRouter

from local_pulse.admin_platform.database import db
from local_pulse.shared.settings import settings

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/health")
async def health_check() -> dict[str, str | None]:
    db_status = "disconnected"
    db_reason: str | None = None
    try:
        if db.pool:
            async with db.pool.acquire() as conn:
                await conn.fetchval("SELECT 1")
            db_status = "connected"
        else:
            db_status = "no_pool"
            db_reason = "pool_unavailable"
    except Exception as exc:
        logger.exception("Health check database test failed")
        db_status = "error"
        db_reason = _classify_database_error(exc)

    return {
        "status": "healthy" if db_status == "connected" else "degraded",
        "service": settings.app_name,
        "database": db_status,
        "database_reason": db_reason,
    }


def _classify_database_error(exc: Exception) -> str:
    if isinstance(exc, asyncpg.InsufficientPrivilegeError):
        return "insufficient_privilege"
    if isinstance(exc, asyncpg.InvalidAuthorizationSpecificationError):
        return "invalid_authorization"
    if isinstance(exc, asyncpg.PostgresConnectionError):
        return "connection_error"
    if isinstance(exc, TimeoutError):
        return "timeout"
    return "unknown_error"
