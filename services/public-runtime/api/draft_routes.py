"""Poster draft routes for the frontend API."""

import asyncio
import logging
from typing import Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator

from local_pulse.public_runtime.api.error_responses import raise_internal_error
from local_pulse.public_runtime.database import db
from local_pulse.public_runtime.services.draft_service import (
    DraftService,
)
from local_pulse.public_runtime.services.draft_service import (
    build_draft_update_fields as _service_build_draft_update_fields,
)
from local_pulse.public_runtime.services.draft_service import (
    build_update_params as _service_build_update_params,
)
from local_pulse.public_runtime.services.draft_service import (
    normalize_draft_urls as _service_normalize_draft_urls,
)
from local_pulse.public_runtime.services.draft_service import (
    normalize_metadata as _service_normalize_metadata,
)
from local_pulse.public_runtime.services.draft_service import (
    normalize_urls_output as _service_normalize_urls_output,
)
from local_pulse.public_runtime.services.draft_service import (
    parse_json_field as _service_parse_json_field,
)
from local_pulse.public_runtime.services.draft_service import (
    serialize_draft_row as _service_serialize_draft_row,
)
from local_pulse.public_runtime.services.draft_service import (
    validate_draft_image_path as _service_validate_draft_image_path,
)
from local_pulse.shared.auth import get_current_user
from local_pulse.shared.constants import (
    MAX_EXTRA_CONTEXT_LENGTH,
    MAX_LOCATION_HINT_LENGTH,
    MAX_URL_LENGTH,
)
from local_pulse.shared.image_validator import ImageValidationError, validate_image_upload
from local_pulse.shared.settings import settings
from local_pulse.shared.status_constants import (
    DRAFT_SIGNED_URL_TTL_SECONDS,
    DRAFTS_PAGE_LIMIT,
)
from local_pulse.shared.supabase_client import (
    create_signed_storage_url,
    delete_storage_object,
    upload_storage_object,
)
from local_pulse.shared.video_validator import VideoValidationError, validate_video_upload

logger = logging.getLogger(__name__)
router = APIRouter()
_draft_service = DraftService()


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
    return _service_normalize_draft_urls(urls)


def _parse_json_field(raw_value: Any, *, field_name: str, draft_id: str | None) -> Any:
    return _service_parse_json_field(raw_value, field_name=field_name, draft_id=draft_id)


def _normalize_metadata(raw_value: Any, *, draft_id: str | None) -> dict[str, Any] | None:
    return _service_normalize_metadata(raw_value, draft_id=draft_id)


def _normalize_urls_output(raw_value: Any, *, draft_id: str | None) -> list[str]:
    return _service_normalize_urls_output(raw_value, draft_id=draft_id)


def _serialize_draft_row(row: dict[str, Any]) -> dict[str, Any]:
    return _service_serialize_draft_row(row)


def _validate_draft_image_path(path: str | None, user_id: str) -> str | None:
    return _service_validate_draft_image_path(path, user_id)


def _build_draft_update_fields(request: DraftRequest, user_id: str) -> dict[str, Any]:
    return _service_build_draft_update_fields(request, user_id)


def _build_update_params(
    update_fields: dict[str, Any],
    *,
    provided_fields: set[str],
    draft_id: UUID,
    user_email: str,
) -> list[Any]:
    return _service_build_update_params(
        update_fields,
        provided_fields=provided_fields,
        draft_id=draft_id,
        user_email=user_email,
    )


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

    if not db.pool:
        raise HTTPException(status_code=500, detail="Database unavailable")

    async with db.pool.acquire() as conn:
        row = await _draft_service.create_draft(
            conn=conn,
            request=request,
            user_email=user_email,
            user_id=user_id,
        )

    if not row:
        raise HTTPException(status_code=500, detail="Failed to create draft")

    return row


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
        row = await _draft_service.update_draft(
            conn=conn,
            draft_id=draft_id,
            user_email=user_email,
            user_id=user_id,
            request=request,
            update_fields=update_fields,
            provided_fields=provided_fields,
        )

    if not row:
        raise HTTPException(status_code=404, detail="Draft not found")

    return row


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
        deletion_plan = await _draft_service.delete_draft(
            conn=conn,
            draft_id=draft_id,
            user_email=user_email,
        )
        if not deletion_plan:
            raise HTTPException(status_code=404, detail="Draft not found")
    media_paths = set(deletion_plan.media_paths)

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

    image_path = deletion_plan.image_storage_path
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
