"""Shared route orchestration helpers for frontend API routes.

Centralizes db-pool checks, user-auth extraction, timed JSON response
envelopes, and cache-control header construction so that individual route
modules stay thin endpoint declarations.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from typing import TypeVar

from fastapi import HTTPException
from fastapi.responses import JSONResponse

from local_pulse.public_runtime.api.error_responses import raise_internal_error
from local_pulse.public_runtime.database import db
from local_pulse.public_runtime.utils.perf_logging import log_timing, log_timing_always, start_timer

logger = logging.getLogger(__name__)
T = TypeVar("T")


# ---------------------------------------------------------------------------
# DB pool guard
# ---------------------------------------------------------------------------


def require_db_pool() -> None:
    """Raise 500 if the database connection pool is not available."""
    if not db.pool:
        raise HTTPException(status_code=500, detail="Database unavailable")


# ---------------------------------------------------------------------------
# Auth / user extraction
# ---------------------------------------------------------------------------


def require_user_email(user: dict) -> str:
    """Extract user email from auth payload or raise 401."""
    user_email = user.get("email")
    if not user_email:
        raise HTTPException(status_code=401, detail="Token missing email claim")
    return user_email


def require_user_id(user: dict) -> str:
    """Extract user id from auth payload or raise 401."""
    user_id = user.get("id")
    if not user_id:
        raise HTTPException(status_code=401, detail="Token missing user id")
    return user_id


# ---------------------------------------------------------------------------
# Timed JSON response envelope
# ---------------------------------------------------------------------------


def json_with_cache(content: object, *, cache_control: str) -> JSONResponse:
    """Build a JSONResponse with a Cache-Control header."""
    return JSONResponse(content=content, headers={"Cache-Control": cache_control})


async def run_timed_json_route(
    *,
    fetch_data: Callable[[], Awaitable[T]],
    to_response: Callable[[T], JSONResponse],
    db_timing_label: str,
    total_timing_label: str,
    error_log_message: str,
    error_detail: str,
) -> JSONResponse:
    """Execute a fetch-then-serialize route with timing and error handling."""
    total_start = start_timer()
    try:
        db_start = start_timer()
        data = await fetch_data()
        log_timing(logger=logger, label=db_timing_label, start=db_start)
        response = to_response(data)
        log_timing_always(logger=logger, label=total_timing_label, start=total_start)
        return response
    except HTTPException:
        raise
    except Exception as exc:
        raise_internal_error(
            logger=logger,
            exc=exc,
            log_message=error_log_message,
            detail=error_detail,
        )
