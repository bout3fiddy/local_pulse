"""Poster draft routes for the frontend API."""

from __future__ import annotations

import json
import logging
from typing import Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator

from apps.frontend.api.error_responses import raise_internal_error
from apps.frontend.database import db
from apps.frontend.repositories.base import PartialUpdateBuilder
from apps.shared.auth import get_current_user
from apps.shared.constants import (
    DRAFT_SIGNED_URL_TTL_SECONDS,
    DRAFTS_BUCKET_NAME,
    DRAFTS_PAGE_LIMIT,
    MAX_EXTRA_CONTEXT_LENGTH,
    MAX_LOCATION_HINT_LENGTH,
    MAX_URL_LENGTH,
)
from apps.shared.image_validator import ImageValidationError, validate_image_upload
from apps.shared.path_utils import normalize_storage_key
from apps.shared.supabase_client import (
    create_signed_storage_url,
    delete_storage_object,
    upload_storage_object,
)

logger = logging.getLogger(__name__)
router = APIRouter()


class DraftRequest(BaseModel):
    """Request body for creating/updating drafts."""

    model_config = ConfigDict(str_strip_whitespace=True)

    image_storage_path: str | None = Field(default=None, max_length=MAX_URL_LENGTH)
    urls: list[HttpUrl] | None = None
    ticket_url: HttpUrl | None = Field(default=None, max_length=MAX_URL_LENGTH)
    location_hint: str | None = Field(default=None, max_length=MAX_LOCATION_HINT_LENGTH)
    extra_context: str | None = Field(default=None, max_length=MAX_EXTRA_CONTEXT_LENGTH)
    status: str | None = Field(default=None, max_length=20)
    error_message: str | None = None
    metadata: dict[str, Any] | None = None

    @field_validator(
        "image_storage_path",
        "ticket_url",
        "location_hint",
        "extra_context",
        mode="before",
    )
    @classmethod
    def _normalize_optional_strings(cls, value: Any) -> Any:
        if value is None:
            return None
        if isinstance(value, str):
            stripped = value.strip()
            return stripped if stripped else None
        return value

    @field_validator("status")
    @classmethod
    def _validate_status(cls, value: str | None) -> str | None:
        if value is None:
            return None
        allowed = {"uploading", "processing", "ready", "failed"}
        if value not in allowed:
            raise ValueError("Invalid status value")
        return value


def _require_user_email(user: dict) -> str:
    user_email = user.get("email")
    if not user_email:
        raise HTTPException(status_code=401, detail="Token missing email claim")
    return user_email


def _require_user_id(user: dict) -> str:
    user_id = user.get("id")
    if not user_id:
        raise HTTPException(status_code=401, detail="Token missing user id")
    return user_id


def _normalize_draft_urls(urls: list[HttpUrl] | None) -> list[str]:
    if not urls:
        return []
    return [str(url) for url in urls]


def _validate_draft_image_path(path: str | None, user_id: str) -> str | None:
    if not path:
        return None
    try:
        normalized = normalize_storage_key(path)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not normalized.startswith(f"{user_id}/"):
        raise HTTPException(status_code=403, detail="Draft image does not belong to user")
    return normalized


def _build_draft_update_fields(request: DraftRequest, user_id: str) -> dict[str, Any]:
    data = request.model_dump(exclude_unset=True)
    if "urls" in data:
        data["urls"] = _normalize_draft_urls(data.get("urls"))
    if "ticket_url" in data and data.get("ticket_url") is not None:
        data["ticket_url"] = str(data["ticket_url"])
    if "image_storage_path" in data:
        data["image_storage_path"] = _validate_draft_image_path(
            data.get("image_storage_path"),
            user_id,
        )
    if "metadata" in data and data.get("metadata") is not None:
        data["metadata"] = json.dumps(data["metadata"])
    return data


@router.get("/api/drafts")
async def list_drafts(
    user: dict = Depends(get_current_user),  # noqa: B008
) -> list[dict[str, Any]]:
    """List draft uploads for the current user."""
    user_email = _require_user_email(user)

    if not db.pool:
        raise HTTPException(status_code=500, detail="Database unavailable")

    async with db.pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT id, user_email, image_storage_path, urls, ticket_url,
                   location_hint, extra_context, status, error_message, metadata,
                   created_at, updated_at
            FROM poster_drafts
            WHERE user_email = $1
            ORDER BY updated_at DESC
            LIMIT $2
            """,
            user_email,
            DRAFTS_PAGE_LIMIT,
        )

    return [dict(row) for row in rows]


@router.post("/api/drafts")
async def create_draft(
    request: DraftRequest,
    user: dict = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Create a new draft for the current user."""
    user_email = _require_user_email(user)
    user_id = _require_user_id(user)
    data = _build_draft_update_fields(request, user_id)
    urls_payload = json.dumps(data.get("urls", []))

    if not db.pool:
        raise HTTPException(status_code=500, detail="Database unavailable")

    async with db.pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            INSERT INTO poster_drafts (
                user_email, image_storage_path, urls, ticket_url,
                location_hint, extra_context, status, error_message, metadata,
                created_at, updated_at
            )
            VALUES ($1, $2, $3::jsonb, $4, $5, $6, $7, $8, COALESCE($9::jsonb, '{}'::jsonb), NOW(), NOW())
            RETURNING id, user_email, image_storage_path, urls, ticket_url,
                      location_hint, extra_context, status, error_message, metadata,
                      created_at, updated_at
            """,
            user_email,
            data.get("image_storage_path"),
            urls_payload,
            data.get("ticket_url"),
            data.get("location_hint"),
            data.get("extra_context"),
            data.get("status", "uploading"),
            data.get("error_message"),
            data.get("metadata"),
        )

    if not row:
        raise HTTPException(status_code=500, detail="Failed to create draft")

    return dict(row)


@router.patch("/api/drafts/{draft_id}")
async def update_draft(
    draft_id: UUID,
    request: DraftRequest,
    user: dict = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Update an existing draft for the current user."""
    user_email = _require_user_email(user)
    user_id = _require_user_id(user)
    update_fields = _build_draft_update_fields(request, user_id)

    if not update_fields:
        raise HTTPException(status_code=400, detail="No fields to update")

    builder = PartialUpdateBuilder("poster_drafts")
    for key, value in update_fields.items():
        if key == "urls":
            builder.add_field(key, json.dumps(value), cast_type="::jsonb")
        elif key == "metadata":
            builder.add_field(key, value, cast_type="::jsonb")
        else:
            builder.add_field(key, value)
    builder.add_always_update("updated_at", "NOW()")
    builder.add_where("id", draft_id)
    builder.add_where("user_email", user_email)

    sql, params = builder.build()
    if not sql:
        raise HTTPException(status_code=400, detail="No fields to update")

    if not db.pool:
        raise HTTPException(status_code=500, detail="Database unavailable")

    async with db.pool.acquire() as conn:
        await conn.execute(sql, *params)
        row = await conn.fetchrow(
            """
            SELECT id, user_email, image_storage_path, urls, ticket_url,
                   location_hint, extra_context, status, error_message, metadata,
                   created_at, updated_at
            FROM poster_drafts
            WHERE id = $1
              AND user_email = $2
            LIMIT 1
            """,
            draft_id,
            user_email,
        )

    if not row:
        raise HTTPException(status_code=404, detail="Draft not found")

    return dict(row)


@router.delete("/api/drafts/{draft_id}")
async def delete_draft(
    draft_id: UUID,
    user: dict = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Delete a draft and its associated storage image."""
    user_email = _require_user_email(user)

    if not db.pool:
        raise HTTPException(status_code=500, detail="Database unavailable")

    async with db.pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            DELETE FROM poster_drafts
            WHERE id = $1
              AND user_email = $2
            RETURNING image_storage_path
            """,
            draft_id,
            user_email,
        )

    if not row:
        raise HTTPException(status_code=404, detail="Draft not found")

    image_path = row.get("image_storage_path")
    if image_path:
        try:
            await delete_storage_object(DRAFTS_BUCKET_NAME, image_path)
        except Exception as exc:
            raise_internal_error(
                logger=logger,
                exc=exc,
                log_message="Failed to delete draft image",
                detail="Failed to delete draft image",
            )

    return {"status": "success", "draft_id": str(draft_id)}


@router.post("/api/drafts/{draft_id}/retry")
async def retry_draft(
    draft_id: UUID,
    user: dict = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """
    Retry processing for a failed draft by resetting status to processing.
    """
    user_email = _require_user_email(user)

    if not db.pool:
        raise HTTPException(status_code=500, detail="Database unavailable")

    async with db.pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            UPDATE poster_drafts
            SET status = 'processing',
                error_message = NULL,
                updated_at = NOW()
            WHERE id = $1
              AND user_email = $2
            RETURNING id, user_email, image_storage_path, urls, ticket_url,
                      location_hint, extra_context, status, error_message, metadata,
                      created_at, updated_at
            """,
            draft_id,
            user_email,
        )

    if not row:
        raise HTTPException(status_code=404, detail="Draft not found")

    return dict(row)


@router.post("/api/drafts/image")
async def upload_draft_image(
    file: UploadFile = File(...),  # noqa: B008
    user: dict = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Upload a draft image to Supabase storage."""
    user_id = _require_user_id(user)

    try:
        suffix, content = await validate_image_upload(file)
    except ImageValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    object_path = f"{user_id}/{uuid4().hex}{suffix}"
    content_type = file.content_type or "application/octet-stream"

    try:
        await upload_storage_object(
            DRAFTS_BUCKET_NAME,
            object_path,
            content,
            content_type,
        )
    except Exception as exc:
        raise_internal_error(
            logger=logger,
            exc=exc,
            log_message="Failed to upload draft image",
            detail="Failed to upload draft image",
        )

    return {"image_storage_path": object_path}


@router.get("/api/drafts/{draft_id}/image-url")
async def get_draft_image_url(
    draft_id: UUID,
    user: dict = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """
    Get a signed URL for a user's draft image.

    @type draft_id: UUID
    @param draft_id: Draft ID (UUID)

    @type user: dict
    @param user: Authenticated user from auth dependency

    @rtype: dict
    @return: Signed URL payload
    """
    user_email = _require_user_email(user)

    if not db.pool:
        raise HTTPException(status_code=500, detail="Database unavailable")

    async with db.pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT image_storage_path
            FROM poster_drafts
            WHERE id = $1
              AND user_email = $2
            LIMIT 1
            """,
            draft_id,
            user_email,
        )

    if not row or not row["image_storage_path"]:
        raise HTTPException(status_code=404, detail="Draft image not found")

    try:
        signed_url = await create_signed_storage_url(
            DRAFTS_BUCKET_NAME,
            row["image_storage_path"],
        )
    except Exception as exc:
        raise_internal_error(
            logger=logger,
            exc=exc,
            log_message=f"Failed to create signed draft URL for {draft_id}",
            detail="Failed to create signed URL",
        )

    return {
        "signed_url": signed_url,
        "expires_in": DRAFT_SIGNED_URL_TTL_SECONDS,
    }
