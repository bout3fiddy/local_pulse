"""Event like routes."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Depends

from apps.frontend.database import db
from apps.frontend.utils.perf_logging import log_timing, log_timing_always, start_timer
from apps.shared.auth import get_current_user, get_optional_user

router = APIRouter()
logger = logging.getLogger(__name__)


@router.get("/api/events/{poster_id}/like")
async def check_like(
    poster_id: str,
    user: dict | None = Depends(get_optional_user),  # noqa: B008
) -> dict[str, Any]:
    """
    Check if current user has liked an event.
    """
    total_start = start_timer()
    count_start = start_timer()
    like_count = await db.get_poster_like_count(poster_id)
    log_timing(logger=logger, label="api.events.like.count", start=count_start)

    if user:
        like_start = start_timer()
        like = await db.get_like(user["id"], poster_id)
        log_timing(logger=logger, label="api.events.like.status", start=like_start)
        log_timing_always(logger=logger, label="api.events.like.get.total", start=total_start)
        return {"liked": like is not None, "count": like_count}

    log_timing_always(logger=logger, label="api.events.like.get.total", start=total_start)
    return {"liked": False, "count": like_count}


@router.post("/api/events/{poster_id}/like")
async def toggle_like(
    poster_id: str,
    user: dict = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """
    Toggle like on an event (like if not liked, unlike if already liked).

    Uses atomic database operation to prevent race conditions from concurrent requests.
    """
    total_start = start_timer()
    toggle_start = start_timer()
    liked, _ = await db.toggle_like(user["id"], poster_id)
    log_timing(logger=logger, label="api.events.like.toggle", start=toggle_start)

    count_start = start_timer()
    count = await db.get_poster_like_count(poster_id)
    log_timing(logger=logger, label="api.events.like.count", start=count_start)
    log_timing_always(logger=logger, label="api.events.like.toggle.total", start=total_start)

    return {"liked": liked, "count": count}


@router.delete("/api/events/{poster_id}/like")
async def remove_like(
    poster_id: str,
    user: dict = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Remove like from an event."""
    total_start = start_timer()
    delete_start = start_timer()
    deleted = await db.delete_like(user["id"], poster_id)
    log_timing(logger=logger, label="api.events.like.delete", start=delete_start)

    count_start = start_timer()
    count = await db.get_poster_like_count(poster_id)
    log_timing(logger=logger, label="api.events.like.count", start=count_start)
    log_timing_always(logger=logger, label="api.events.like.delete.total", start=total_start)

    return {"deleted": deleted, "count": count}
