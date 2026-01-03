"""Event like routes."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from apps.frontend.database import db
from apps.shared.auth import get_current_user, get_optional_user

router = APIRouter()


@router.get("/api/events/{poster_id}/like")
async def check_like(
    poster_id: str,
    user: dict | None = Depends(get_optional_user),  # noqa: B008
) -> dict[str, Any]:
    """
    Check if current user has liked an event.
    """
    like_count = await db.get_poster_like_count(poster_id)

    if user:
        like = await db.get_like(user["id"], poster_id)
        return {"liked": like is not None, "count": like_count}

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
    liked, _ = await db.toggle_like(user["id"], poster_id)
    count = await db.get_poster_like_count(poster_id)

    return {"liked": liked, "count": count}


@router.delete("/api/events/{poster_id}/like")
async def remove_like(
    poster_id: str,
    user: dict = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Remove like from an event."""
    deleted = await db.delete_like(user["id"], poster_id)
    count = await db.get_poster_like_count(poster_id)

    return {"deleted": deleted, "count": count}
