"""Reviewer annotation feedback routes."""

import json
import logging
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
from local_pulse.shared.email_allowlist import require_allowed_email
from local_pulse.shared.settings import settings

router = APIRouter()
logger = logging.getLogger(__name__)

MAX_COMMENT_LENGTH = 2000
MAX_SELECTOR_LENGTH = 1000
MAX_ELEMENT_TEXT_LENGTH = 200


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
    breadcrumbs: list[dict[str, Any]] | None = Field(None, max_length=30)
    # Browser diagnostics (all optional for backward compatibility)
    user_agent: str | None = Field(None, max_length=1000)
    screen_width: int | None = Field(None, ge=1)
    screen_height: int | None = Field(None, ge=1)
    device_pixel_ratio: float | None = Field(None, gt=0)


def _require_reviewer(email: str) -> str:
    """Enforce the reviewer email allowlist; raises 403/503 on failure."""
    return require_allowed_email(
        email,
        raw_allowlist=settings.reviewer_allowed_emails,
        forbidden_detail="Reviewer access is not enabled for this account",
    )


@router.get("/api/reviewer/status")
async def reviewer_status(
    user: dict = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Check if the current user is an eligible reviewer."""
    email = require_user_email(user).lower()
    try:
        _require_reviewer(email)
        return {"is_reviewer": True}
    except HTTPException:
        return {"is_reviewer": False}


@router.post("/api/reviewer/feedback")
async def submit_feedback(
    request: ReviewerFeedbackRequest,
    user: dict = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Submit a reviewer annotation."""
    user_id = require_user_id(user)
    email = require_user_email(user).lower()
    _require_reviewer(email)
    require_db_pool()

    try:
        async with db.pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                INSERT INTO reviewer_feedback
                    (user_id, user_email, page_url, element_selector,
                     element_tag, element_text, click_x, click_y,
                     viewport_width, viewport_height, comment, breadcrumbs,
                     user_agent, screen_width, screen_height,
                     device_pixel_ratio)
                VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12::jsonb,
                        $13, $14, $15, $16)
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
                json.dumps(request.breadcrumbs) if request.breadcrumbs else None,
                request.user_agent,
                request.screen_width,
                request.screen_height,
                request.device_pixel_ratio,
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
