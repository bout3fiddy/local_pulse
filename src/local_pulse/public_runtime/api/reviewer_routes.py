"""Reviewer annotation feedback routes."""

import logging
import os
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from local_pulse.public_runtime.api._route_helpers import (
    get_current_runtime_user as get_current_user,
)
from local_pulse.public_runtime.api._route_helpers import (
    require_db_pool,
    require_user_email,
)
from local_pulse.public_runtime.database import db

router = APIRouter()
logger = logging.getLogger(__name__)

MAX_COMMENT_LENGTH = 2000
MAX_SELECTOR_LENGTH = 1000
MAX_ELEMENT_TEXT_LENGTH = 200


def _get_reviewer_emails() -> set[str]:
    raw = os.getenv("REVIEWER_EMAILS", "")
    return {e.strip().lower() for e in raw.split(",") if e.strip()}


def _require_reviewer(user: dict) -> str:
    email = require_user_email(user)
    allowed = _get_reviewer_emails()
    if email.lower() not in allowed:
        raise HTTPException(status_code=403, detail="Not authorized as reviewer")
    return email


class ReviewerFeedbackRequest(BaseModel):
    page_url: str = Field(..., max_length=2000)
    element_selector: str | None = Field(None, max_length=MAX_SELECTOR_LENGTH)
    element_tag: str | None = Field(None, max_length=50)
    element_text: str | None = Field(None, max_length=MAX_ELEMENT_TEXT_LENGTH)
    click_x: int = Field(..., ge=0)
    click_y: int = Field(..., ge=0)
    viewport_width: int = Field(..., ge=1)
    viewport_height: int = Field(..., ge=1)
    comment: str = Field(..., min_length=1, max_length=MAX_COMMENT_LENGTH)


@router.get("/api/reviewer/status")
async def reviewer_status(
    user: dict = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Check if the current user is a whitelisted reviewer."""
    email = require_user_email(user)
    allowed = _get_reviewer_emails()
    return {"is_reviewer": email.lower() in allowed}


@router.post("/api/reviewer/feedback")
async def submit_feedback(
    request: ReviewerFeedbackRequest,
    user: dict = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Submit a reviewer annotation."""
    email = _require_reviewer(user)
    require_db_pool()

    try:
        async with db.pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                INSERT INTO reviewer_feedback
                    (user_id, user_email, page_url, element_selector,
                     element_tag, element_text, click_x, click_y,
                     viewport_width, viewport_height, comment)
                VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11)
                RETURNING id, created_at
                """,
                user["id"],
                email,
                request.page_url,
                request.element_selector,
                request.element_tag,
                request.element_text,
                request.click_x,
                request.click_y,
                request.viewport_width,
                request.viewport_height,
                request.comment,
            )
        return {
            "id": str(row["id"]),
            "created_at": row["created_at"].isoformat(),
        }
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Failed to save reviewer feedback: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to save feedback") from exc
