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
    require_user_id,
)
from local_pulse.public_runtime.database import db
from local_pulse.shared.email_allowlist import _parse_allowed_emails, require_allowed_email

router = APIRouter()
logger = logging.getLogger(__name__)

MAX_COMMENT_LENGTH = 2000
MAX_SELECTOR_LENGTH = 1000
MAX_ELEMENT_TEXT_LENGTH = 200

_REVIEWER_FORBIDDEN = "Not authorized as reviewer"


def _reviewer_allowlist() -> str:
    return os.getenv("REVIEWER_EMAILS", "")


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
    email = require_user_email(user).lower()
    allowed = _parse_allowed_emails(_reviewer_allowlist())
    return {"is_reviewer": bool(allowed) and email in allowed}


@router.post("/api/reviewer/feedback")
async def submit_feedback(
    request: ReviewerFeedbackRequest,
    user: dict = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Submit a reviewer annotation."""
    user_id = require_user_id(user)
    email = require_allowed_email(
        require_user_email(user),
        raw_allowlist=_reviewer_allowlist(),
        forbidden_detail=_REVIEWER_FORBIDDEN,
    )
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
                user_id,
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
