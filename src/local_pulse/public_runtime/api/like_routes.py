"""Event like routes."""

import logging
from collections.abc import Awaitable, Callable
from typing import Any, TypeVar

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from local_pulse.public_runtime.api._route_helpers import (
    get_current_runtime_user as get_current_user,
)
from local_pulse.public_runtime.api._route_helpers import (
    get_optional_runtime_user as get_optional_user,
)
from local_pulse.public_runtime.constants import MAX_LIKE_STATUS_BATCH
from local_pulse.public_runtime.services.like_service import LikeService, get_like_service
from local_pulse.public_runtime.utils.perf_logging import log_timing, log_timing_always, start_timer

router = APIRouter()
logger = logging.getLogger(__name__)
T = TypeVar("T")


class BatchLikeStatusRequest(BaseModel):
    """Request body for batch like status lookup."""

    poster_ids: list[str] = Field(..., min_length=1, max_length=MAX_LIKE_STATUS_BATCH)


def _finalize_total_timing(label: str, total_start: float) -> None:
    log_timing_always(logger=logger, label=label, start=total_start)


async def _run_timed(label: str, operation: Callable[[], Awaitable[T]]) -> T:
    start = start_timer()
    result = await operation()
    log_timing(logger=logger, label=label, start=start)
    return result


async def _fetch_like_count(svc: LikeService, poster_id: str) -> int:
    return await _run_timed(
        "api.events.like.count",
        lambda: svc.get_poster_like_count(poster_id),
    )


def _like_count_response(*, liked: bool, count: int) -> dict[str, Any]:
    return {"liked": liked, "count": count}


def _delete_count_response(*, deleted: bool, count: int) -> dict[str, Any]:
    return {"deleted": deleted, "count": count}


def _build_batch_items(
    poster_ids: list[str],
    statuses: dict[str, dict[str, int | bool]],
) -> list[dict[str, Any]]:
    unique_ids = list(dict.fromkeys(poster_ids))
    return [
        {
            "poster_id": poster_id,
            "liked": bool(statuses.get(poster_id, {}).get("liked", False)),
            "count": int(statuses.get(poster_id, {}).get("count", 0)),
        }
        for poster_id in unique_ids
    ]


@router.get("/api/events/{poster_id}/like")
async def check_like(
    poster_id: str,
    user: dict | None = Depends(get_optional_user),  # noqa: B008
    svc: LikeService = Depends(get_like_service),  # noqa: B008
) -> dict[str, Any]:
    """
    Check if current user has liked an event.
    """
    total_start = start_timer()
    like_count = await _fetch_like_count(svc, poster_id)
    liked = False

    if user:
        like = await _run_timed(
            "api.events.like.status",
            lambda: svc.get_like(user["id"], poster_id),
        )
        liked = like is not None

    _finalize_total_timing("api.events.like.get.total", total_start)
    return _like_count_response(liked=liked, count=like_count)


@router.post("/api/events/likes/batch")
async def batch_like_status(
    request: BatchLikeStatusRequest,
    user: dict | None = Depends(get_optional_user),  # noqa: B008
    svc: LikeService = Depends(get_like_service),  # noqa: B008
) -> dict[str, Any]:
    """Batch fetch like status + counts for posters in view."""
    total_start = start_timer()
    statuses = await _run_timed(
        "api.events.likes.batch.db",
        lambda: svc.get_like_status_batch(
            request.poster_ids,
            user_id=user["id"] if user else None,
        ),
    )
    items = _build_batch_items(request.poster_ids, statuses)

    _finalize_total_timing("api.events.likes.batch.total", total_start)
    return {"items": items}


@router.post("/api/events/{poster_id}/like")
async def toggle_like(
    poster_id: str,
    user: dict = Depends(get_current_user),  # noqa: B008
    svc: LikeService = Depends(get_like_service),  # noqa: B008
) -> dict[str, Any]:
    """
    Toggle like on an event (like if not liked, unlike if already liked).

    Uses atomic database operation to prevent race conditions from concurrent requests.
    """
    total_start = start_timer()
    liked, _ = await _run_timed(
        "api.events.like.toggle",
        lambda: svc.toggle_like(user["id"], poster_id),
    )
    count = await _fetch_like_count(svc, poster_id)
    _finalize_total_timing("api.events.like.toggle.total", total_start)
    return _like_count_response(liked=liked, count=count)


@router.delete("/api/events/{poster_id}/like")
async def remove_like(
    poster_id: str,
    user: dict = Depends(get_current_user),  # noqa: B008
    svc: LikeService = Depends(get_like_service),  # noqa: B008
) -> dict[str, Any]:
    """Remove like from an event."""
    total_start = start_timer()
    deleted = await _run_timed(
        "api.events.like.delete",
        lambda: svc.delete_like(user["id"], poster_id),
    )
    count = await _fetch_like_count(svc, poster_id)
    _finalize_total_timing("api.events.like.delete.total", total_start)
    return _delete_count_response(deleted=deleted, count=count)
