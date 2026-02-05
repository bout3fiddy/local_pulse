"""Poster draft routes for the frontend API."""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator

from apps.frontend.api.error_responses import raise_internal_error
from apps.frontend.database import db
from apps.shared.auth import get_current_user
from apps.shared.constants import (
    DRAFT_SIGNED_URL_TTL_SECONDS,
    DRAFTS_PAGE_LIMIT,
    MAX_EXTRA_CONTEXT_LENGTH,
    MAX_LOCATION_HINT_LENGTH,
    MAX_URL_LENGTH,
)
from apps.shared.image_validator import ImageValidationError, validate_image_upload
from apps.shared.path_utils import normalize_storage_key
from apps.shared.settings import settings
from apps.shared.supabase_client import (
    create_signed_storage_url,
    delete_storage_object,
    upload_storage_object,
)
from apps.shared.video_validator import VideoValidationError, validate_video_upload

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


class DraftMediaSyncItem(BaseModel):
    id: UUID
    sort_order: int = Field(..., ge=0)
    is_primary: bool


class DraftMediaSyncRequest(BaseModel):
    media: list[DraftMediaSyncItem] = Field(
        default_factory=list,
        max_length=settings.max_poster_media_files,
    )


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


def _parse_json_field(raw_value: Any, *, field_name: str, draft_id: str | None) -> Any:
    if raw_value is None:
        return None
    if isinstance(raw_value, (dict, list)):
        return raw_value
    if isinstance(raw_value, str):
        try:
            return json.loads(raw_value)
        except json.JSONDecodeError as exc:
            logger.warning(
                "Failed to parse %s for draft_id=%s: %s",
                field_name,
                draft_id,
                exc,
            )
            return raw_value
    return raw_value


def _normalize_metadata(raw_value: Any, *, draft_id: str | None) -> dict[str, Any] | None:
    parsed = _parse_json_field(raw_value, field_name="metadata", draft_id=draft_id)
    if parsed is None:
        return None
    if isinstance(parsed, dict):
        return parsed
    logger.warning(
        "Unexpected metadata type for draft_id=%s: %s",
        draft_id,
        type(parsed).__name__,
    )
    return None


def _normalize_urls_output(raw_value: Any, *, draft_id: str | None) -> list[str]:
    parsed = _parse_json_field(raw_value, field_name="urls", draft_id=draft_id)
    if parsed is None:
        return []
    if isinstance(parsed, list):
        return [str(url) for url in parsed if isinstance(url, str) and url.strip()]
    if isinstance(parsed, str):
        trimmed = parsed.strip()
        if trimmed:
            return [trimmed]
    logger.warning(
        "Unexpected urls type for draft_id=%s: %s",
        draft_id,
        type(parsed).__name__,
    )
    return []


def _serialize_draft_row(row: dict[str, Any]) -> dict[str, Any]:
    draft_id = str(row.get("id")) if row.get("id") else None
    payload = dict(row)
    payload["urls"] = _normalize_urls_output(row.get("urls"), draft_id=draft_id)
    payload["metadata"] = _normalize_metadata(row.get("metadata"), draft_id=draft_id)
    return payload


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


def _build_update_params(
    update_fields: dict[str, Any],
    *,
    provided_fields: set[str],
    draft_id: UUID,
    user_email: str,
) -> list[Any]:
    def provided(field: str) -> bool:
        return field in provided_fields

    def value(field: str) -> Any:
        return update_fields.get(field)

    urls_payload = None
    if provided("urls"):
        urls_payload = json.dumps(update_fields.get("urls", []))

    return [
        provided("image_storage_path"),
        value("image_storage_path"),
        provided("urls"),
        urls_payload,
        provided("ticket_url"),
        value("ticket_url"),
        provided("location_hint"),
        value("location_hint"),
        provided("extra_context"),
        value("extra_context"),
        provided("status"),
        value("status"),
        provided("error_message"),
        value("error_message"),
        provided("metadata"),
        value("metadata"),
        draft_id,
        user_email,
    ]


def _validate_media_type(value: str) -> str:
    if value not in {"image", "video"}:
        raise HTTPException(status_code=400, detail="Invalid media type")
    return value


def _validate_sort_order(value: int) -> int:
    if value < 0:
        raise HTTPException(status_code=400, detail="Sort order must be >= 0")
    return value


async def _build_signed_media_url(path: str | None) -> str | None:
    if not path:
        return None
    try:
        return await create_signed_storage_url(settings.drafts_bucket_name, path)
    except Exception as exc:
        raise_internal_error(
            logger=logger,
            exc=exc,
            log_message="Failed to create signed draft media URL",
            detail="Failed to create signed media URL",
        )


async def _serialize_draft_media_row(row: dict[str, Any]) -> dict[str, Any]:
    media_url = await _build_signed_media_url(row.get("storage_path"))
    preview_path = row.get("preview_path")
    preview_url = await _build_signed_media_url(preview_path) if preview_path else None
    if not preview_url and row.get("media_type") == "image":
        preview_url = media_url
    payload = dict(row)
    payload["media_url"] = media_url
    payload["preview_url"] = preview_url
    return payload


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

    return [_serialize_draft_row(dict(row)) for row in rows]


@router.get("/api/drafts/{draft_id}")
async def get_draft(
    draft_id: UUID,
    user: dict = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Fetch a single draft for the current user."""
    user_email = _require_user_email(user)

    if not db.pool:
        raise HTTPException(status_code=500, detail="Database unavailable")

    async with db.pool.acquire() as conn:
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

    return _serialize_draft_row(dict(row))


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

    return _serialize_draft_row(dict(row))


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
    provided_fields = set(request.model_fields_set)

    if not update_fields:
        raise HTTPException(status_code=400, detail="No fields to update")

    if not db.pool:
        raise HTTPException(status_code=500, detail="Database unavailable")

    async with db.pool.acquire() as conn:
        params = _build_update_params(
            update_fields,
            provided_fields=provided_fields,
            draft_id=draft_id,
            user_email=user_email,
        )
        row = await conn.fetchrow(
            """
            UPDATE poster_drafts
            SET image_storage_path = CASE WHEN $1 THEN $2 ELSE image_storage_path END,
                urls = CASE WHEN $3 THEN $4::jsonb ELSE urls END,
                ticket_url = CASE WHEN $5 THEN $6 ELSE ticket_url END,
                location_hint = CASE WHEN $7 THEN $8 ELSE location_hint END,
                extra_context = CASE WHEN $9 THEN $10 ELSE extra_context END,
                status = CASE WHEN $11 THEN $12 ELSE status END,
                error_message = CASE WHEN $13 THEN $14 ELSE error_message END,
                metadata = CASE WHEN $15 THEN $16::jsonb ELSE metadata END,
                updated_at = NOW()
            WHERE id = $17
              AND user_email = $18
            RETURNING id, user_email, image_storage_path, urls, ticket_url,
                      location_hint, extra_context, status, error_message, metadata,
                      created_at, updated_at
            """,
            *params,
        )

    if not row:
        raise HTTPException(status_code=404, detail="Draft not found")

    return _serialize_draft_row(dict(row))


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
        media_rows = await conn.fetch(
            """
            SELECT m.storage_path, m.preview_path
            FROM poster_draft_media m
            JOIN poster_drafts d ON d.id = m.draft_id
            WHERE m.draft_id = $1
              AND d.user_email = $2
            ORDER BY m.created_at ASC
            LIMIT $3
            """,
            draft_id,
            user_email,
            settings.max_poster_media_files,
        )
        row = await conn.fetchrow(
            """
            DELETE FROM poster_drafts
            WHERE id = $1
              AND user_email = $2
            RETURNING image_storage_path, metadata
            """,
            draft_id,
            user_email,
        )
        if not row:
            raise HTTPException(status_code=404, detail="Draft not found")

        draft_metadata = _normalize_metadata(row.get("metadata"), draft_id=str(draft_id))
        poster_id = None
        if draft_metadata:
            poster_id = draft_metadata.get("poster_id")
        if poster_id:
            poster_row = await conn.fetchrow(
                "SELECT published FROM posters WHERE poster_id = $1 AND uploaded_by = $2",
                poster_id,
                user_email,
            )
            if poster_row and not poster_row.get("published"):
                await conn.execute(
                    "DELETE FROM posters WHERE poster_id = $1 AND uploaded_by = $2",
                    poster_id,
                    user_email,
                )

    media_paths: set[str] = set()
    for media_row in media_rows:
        storage_path = media_row.get("storage_path")
        preview_path = media_row.get("preview_path")
        if storage_path:
            media_paths.add(storage_path)
        if preview_path:
            media_paths.add(preview_path)

    if media_paths:
        try:
            await asyncio.gather(
                *[delete_storage_object(settings.drafts_bucket_name, path) for path in media_paths]
            )
        except Exception as exc:
            raise_internal_error(
                logger=logger,
                exc=exc,
                log_message="Failed to delete draft media",
                detail="Failed to delete draft media",
            )

    image_path = row.get("image_storage_path")
    if image_path:
        try:
            await delete_storage_object(settings.drafts_bucket_name, image_path)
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
            settings.drafts_bucket_name,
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


@router.get("/api/drafts/{draft_id}/media")
async def list_draft_media(
    draft_id: UUID,
    user: dict = Depends(get_current_user),  # noqa: B008
) -> list[dict[str, Any]]:
    """List media items for a draft."""
    user_email = _require_user_email(user)

    if not db.pool:
        raise HTTPException(status_code=500, detail="Database unavailable")

    async with db.pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT m.id, m.draft_id, m.media_type, m.storage_path, m.preview_path,
                   m.sort_order, m.is_primary
            FROM poster_draft_media m
            JOIN poster_drafts d ON d.id = m.draft_id
            WHERE m.draft_id = $1
              AND d.user_email = $2
            ORDER BY m.sort_order ASC, m.created_at ASC
            LIMIT $3
            """,
            draft_id,
            user_email,
            settings.max_poster_media_files,
        )
        if not rows:
            owner = await conn.fetchval(
                """
                SELECT 1
                FROM poster_drafts
                WHERE id = $1
                  AND user_email = $2
                """,
                draft_id,
                user_email,
            )
            if not owner:
                raise HTTPException(status_code=404, detail="Draft not found")

    return await asyncio.gather(*[_serialize_draft_media_row(dict(row)) for row in rows])


@router.post("/api/drafts/{draft_id}/media")
async def upload_draft_media(
    draft_id: UUID,
    file: UploadFile = File(...),  # noqa: B008
    media_type: str = Form(...),
    sort_order: int = Form(0),
    *,
    is_primary: bool = Form(default=False),
    user: dict = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Upload a media item to a draft."""
    user_email = _require_user_email(user)
    user_id = _require_user_id(user)
    media_type = _validate_media_type(media_type)
    sort_order = _validate_sort_order(sort_order)

    if not db.pool:
        raise HTTPException(status_code=500, detail="Database unavailable")

    async with db.pool.acquire() as conn:
        draft_row = await conn.fetchrow(
            """
            SELECT id
            FROM poster_drafts
            WHERE id = $1
              AND user_email = $2
            LIMIT 1
            """,
            draft_id,
            user_email,
        )

        if not draft_row:
            raise HTTPException(status_code=404, detail="Draft not found")

        counts = await conn.fetchrow(
            """
            SELECT COUNT(*) AS total,
                   COUNT(*) FILTER (WHERE media_type = 'video') AS videos
            FROM poster_draft_media
            WHERE draft_id = $1
            """,
            draft_id,
        )

    total_count = int(counts["total"] or 0) if counts else 0
    video_count = int(counts["videos"] or 0) if counts else 0

    if total_count + 1 > settings.max_poster_media_files:
        raise HTTPException(status_code=400, detail="Draft media limit reached")

    if media_type == "video" and video_count + 1 > settings.max_poster_video_files:
        raise HTTPException(status_code=400, detail="Draft video limit reached")

    try:
        if media_type == "video":
            suffix, content = await validate_video_upload(file)
        else:
            suffix, content = await validate_image_upload(file)
    except (ImageValidationError, VideoValidationError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    object_path = f"{user_id}/{uuid4().hex}{suffix}"
    content_type = file.content_type or "application/octet-stream"

    try:
        await upload_storage_object(
            settings.drafts_bucket_name,
            object_path,
            content,
            content_type,
        )
    except Exception as exc:
        raise_internal_error(
            logger=logger,
            exc=exc,
            log_message="Failed to upload draft media",
            detail="Failed to upload draft media",
        )

    async def _cleanup_orphaned_object() -> None:
        try:
            await delete_storage_object(settings.drafts_bucket_name, object_path)
        except Exception as exc:
            logger.error(
                "Failed to delete orphaned draft media object %s: %s",
                object_path,
                exc,
                exc_info=True,
            )

    try:
        async with db.pool.acquire() as conn, conn.transaction():
            owner = await conn.fetchval(
                """
                SELECT 1
                FROM poster_drafts
                WHERE id = $1
                  AND user_email = $2
                FOR UPDATE
                """,
                draft_id,
                user_email,
            )
            if not owner:
                raise HTTPException(status_code=404, detail="Draft not found")

            counts = await conn.fetchrow(
                """
                SELECT COUNT(*) AS total,
                       COUNT(*) FILTER (WHERE media_type = 'video') AS videos
                FROM poster_draft_media
                WHERE draft_id = $1
                """,
                draft_id,
            )
            total_count = int(counts["total"] or 0) if counts else 0
            video_count = int(counts["videos"] or 0) if counts else 0

            if total_count + 1 > settings.max_poster_media_files:
                raise HTTPException(status_code=400, detail="Draft media limit reached")

            if media_type == "video" and video_count + 1 > settings.max_poster_video_files:
                raise HTTPException(status_code=400, detail="Draft video limit reached")

            if is_primary:
                await conn.execute(
                    """
                        UPDATE poster_draft_media
                        SET is_primary = FALSE,
                            updated_at = NOW()
                        WHERE draft_id = $1
                        """,
                    draft_id,
                )
            row = await conn.fetchrow(
                """
                    INSERT INTO poster_draft_media (
                        draft_id,
                        media_type,
                        storage_path,
                        sort_order,
                        is_primary
                    ) VALUES ($1, $2, $3, $4, $5)
                    RETURNING id, draft_id, media_type, storage_path, preview_path,
                              sort_order, is_primary
                    """,
                draft_id,
                media_type,
                object_path,
                sort_order,
                is_primary,
            )
            if not row:
                raise HTTPException(status_code=500, detail="Failed to create draft media")
    except HTTPException:
        await _cleanup_orphaned_object()
        raise
    except Exception as exc:
        await _cleanup_orphaned_object()
        raise_internal_error(
            logger=logger,
            exc=exc,
            log_message="Failed to insert draft media",
            detail="Failed to upload draft media",
        )

    return await _serialize_draft_media_row(dict(row))


@router.put("/api/drafts/{draft_id}/media")
async def sync_draft_media(
    draft_id: UUID,
    request: DraftMediaSyncRequest,
    user: dict = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Sync draft media ordering and primary selection."""
    user_email = _require_user_email(user)

    if request.media:
        primary_count = sum(1 for item in request.media if item.is_primary)
        if primary_count != 1:
            raise HTTPException(status_code=400, detail="One primary media item is required")

    if not db.pool:
        raise HTTPException(status_code=500, detail="Database unavailable")

    async with db.pool.acquire() as conn:
        if not request.media:
            owner = await conn.fetchval(
                """
                SELECT 1
                FROM poster_drafts
                WHERE id = $1
                  AND user_email = $2
                """,
                draft_id,
                user_email,
            )
            if not owner:
                raise HTTPException(status_code=404, detail="Draft not found")
            return {"status": "success"}

        rows = await conn.fetch(
            """
            SELECT m.id
            FROM poster_draft_media m
            JOIN poster_drafts d ON d.id = m.draft_id
            WHERE m.draft_id = $1
              AND d.user_email = $2
            ORDER BY m.created_at ASC
            LIMIT $3
            """,
            draft_id,
            user_email,
            settings.max_poster_media_files,
        )

        existing_ids = {row["id"] for row in rows}
        requested_ids = {item.id for item in request.media}

        if not requested_ids.issubset(existing_ids):
            raise HTTPException(status_code=404, detail="Draft media not found")

        async with conn.transaction():
            await conn.execute(
                """
                UPDATE poster_draft_media
                SET is_primary = FALSE,
                    updated_at = NOW()
                WHERE draft_id = $1
                """,
                draft_id,
            )
            values = [
                (
                    _validate_sort_order(item.sort_order),
                    item.is_primary,
                    item.id,
                    draft_id,
                )
                for item in request.media
            ]
            if values:
                await conn.executemany(
                    """
                    UPDATE poster_draft_media
                    SET sort_order = $1,
                        is_primary = $2,
                        updated_at = NOW()
                    WHERE id = $3
                      AND draft_id = $4
                    """,
                    values,
                )

    return {"status": "success"}


@router.delete("/api/drafts/{draft_id}/media/{media_id}")
async def delete_draft_media(
    draft_id: UUID,
    media_id: UUID,
    user: dict = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Delete a single draft media item."""
    user_email = _require_user_email(user)

    if not db.pool:
        raise HTTPException(status_code=500, detail="Database unavailable")

    async with db.pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            DELETE FROM poster_draft_media
            WHERE id = $1
              AND draft_id = $2
              AND EXISTS (
                SELECT 1
                FROM poster_drafts d
                WHERE d.id = poster_draft_media.draft_id
                  AND d.user_email = $3
              )
            RETURNING storage_path, preview_path
            """,
            media_id,
            draft_id,
            user_email,
        )

    if not row:
        raise HTTPException(status_code=404, detail="Draft media not found")

    paths_to_delete = [row.get("storage_path"), row.get("preview_path")]
    deletions = [path for path in paths_to_delete if path]
    if deletions:
        try:
            await asyncio.gather(
                *[delete_storage_object(settings.drafts_bucket_name, path) for path in deletions]
            )
        except Exception as exc:
            raise_internal_error(
                logger=logger,
                exc=exc,
                log_message="Failed to delete draft media objects",
                detail="Failed to delete draft media",
            )

    return {"status": "success", "media_id": str(media_id)}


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
            settings.drafts_bucket_name,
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
