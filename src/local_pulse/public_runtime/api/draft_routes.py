"""Poster draft routes for the frontend API."""

import asyncio
import logging
from typing import Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator

from local_pulse.ingestion.core.publish_service import (
    PublishError,
    PublishService,
)
from local_pulse.public_runtime.api._route_helpers import (
    get_current_runtime_user as get_current_user,
)
from local_pulse.public_runtime.api._route_helpers import (
    require_db_pool,
    require_user_email,
    require_user_id,
    validate_media_type_or_400,
)
from local_pulse.public_runtime.api.error_responses import raise_internal_error
from local_pulse.public_runtime.database import db
from local_pulse.public_runtime.services.draft_media_preview import build_draft_image_preview
from local_pulse.public_runtime.services.draft_service import (
    DraftService,
    build_draft_update_fields,
    serialize_draft_row,
)
from local_pulse.shared.entity_limits import (
    MAX_EXTRA_CONTEXT_LENGTH,
    MAX_LOCATION_HINT_LENGTH,
    MAX_URL_LENGTH,
)
from local_pulse.shared.image_validator import ImageValidationError, validate_image_upload
from local_pulse.shared.object_storage_client import get_object_storage_client
from local_pulse.shared.settings import settings
from local_pulse.shared.status_constants import DRAFT_SIGNED_URL_TTL_SECONDS, DRAFTS_PAGE_LIMIT
from local_pulse.shared.video_validator import VideoValidationError, validate_video_upload

logger = logging.getLogger(__name__)
router = APIRouter()
_draft_service = DraftService()
_storage = get_object_storage_client()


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
    event_data: dict[str, Any] | None = None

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


def _validate_sort_order(value: int) -> int:
    if value < 0:
        raise HTTPException(status_code=400, detail="Sort order must be >= 0")
    return value


async def _build_signed_media_url(path: str | None) -> str | None:
    if not path:
        return None
    try:
        return await _storage.create_signed_url(settings.drafts_bucket_name, path)
    except Exception as exc:
        raise_internal_error(
            logger=logger,
            exc=exc,
            log_message="Failed to create signed draft media URL",
            detail="Failed to create signed media URL",
        )


async def _signed_media_url_pair(
    storage_path: str | None,
    preview_path: str | None,
    media_type: str | None,
) -> tuple[str | None, str | None]:
    """Return ``(media_url, preview_url)`` for a media row, with the image
    fallback of reusing ``media_url`` as the preview when no preview path exists."""
    media_url = await _build_signed_media_url(storage_path) if storage_path else None
    preview_url = await _build_signed_media_url(preview_path) if preview_path else None
    if not preview_url and media_type == "image":
        preview_url = media_url
    return media_url, preview_url


async def _serialize_draft_media_row(row: dict[str, Any]) -> dict[str, Any]:
    media_url, preview_url = await _signed_media_url_pair(
        row.get("storage_path"),
        row.get("preview_path"),
        row.get("media_type"),
    )
    payload = dict(row)
    payload["media_url"] = media_url
    payload["preview_url"] = preview_url
    return payload


_DRAFT_COLUMNS = """
    d.id, d.user_email, d.image_storage_path, d.urls, d.ticket_url,
    d.location_hint, d.extra_context, d.status, d.error_message, d.metadata,
    d.event_data,
    d.created_at, d.updated_at,
    pm.storage_path AS primary_media_storage_path,
    pm.preview_path AS primary_media_preview_path,
    pm.media_type   AS primary_media_type
"""

_PRIMARY_MEDIA_JOIN = """
    LEFT JOIN LATERAL (
        SELECT m.storage_path, m.preview_path, m.media_type
        FROM poster_draft_media m
        WHERE m.draft_id = d.id
        ORDER BY m.is_primary DESC, m.sort_order ASC, m.created_at ASC
        LIMIT 1
    ) pm ON TRUE
"""


async def _serialize_draft_row_with_primary_media(row: dict[str, Any]) -> dict[str, Any]:
    # Strip the query-alias columns before delegating, so they never leak to the client.
    storage_path = row.pop("primary_media_storage_path", None)
    preview_path = row.pop("primary_media_preview_path", None)
    media_type = row.pop("primary_media_type", None)

    media_url, preview_url = await _signed_media_url_pair(storage_path, preview_path, media_type)
    payload = serialize_draft_row(row)
    # ``primary_media_url`` is the full-resolution original (for lightbox / click-through).
    # ``primary_media_preview_url`` is the 480px WebP thumb (for fast dashboard cards).
    # Fall back to the original only for image media — video drafts without
    # a generated preview would otherwise expose the MP4 URL as a "preview"
    # image, which the dashboard renders via ``<img>`` and breaks.
    is_image_media = media_type is None or media_type == "image"
    payload["primary_media_url"] = media_url
    payload["primary_media_preview_url"] = preview_url or (media_url if is_image_media else None)
    return payload


@router.get("/api/drafts")
async def list_drafts(
    user: dict = Depends(get_current_user),  # noqa: B008
) -> list[dict[str, Any]]:
    """List draft uploads for the current user."""
    user_email = require_user_email(user)

    require_db_pool()

    async with db.pool.acquire() as conn:
        rows = await conn.fetch(
            f"""
            SELECT {_DRAFT_COLUMNS}
            FROM poster_drafts d
            {_PRIMARY_MEDIA_JOIN}
            WHERE d.user_email = $1
            ORDER BY d.updated_at DESC
            LIMIT $2
            """,
            user_email,
            DRAFTS_PAGE_LIMIT,
        )

    return await asyncio.gather(
        *[_serialize_draft_row_with_primary_media(dict(row)) for row in rows]
    )


@router.get("/api/drafts/by-poster/{poster_id}")
async def get_draft_by_poster_id(
    poster_id: str,
    user: dict = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Fetch the draft whose ``metadata->>'poster_id'`` matches.

    Used by ``/publish/preview/:posterId`` in the frontend so older drafts
    (past the ``DRAFTS_PAGE_LIMIT`` window) can still be published from the
    preview route without scanning the full list.
    """
    user_email = require_user_email(user)

    require_db_pool()

    async with db.pool.acquire() as conn:
        row = await conn.fetchrow(
            f"""
            SELECT {_DRAFT_COLUMNS}
            FROM poster_drafts d
            {_PRIMARY_MEDIA_JOIN}
            WHERE d.metadata ->> 'poster_id' = $1
              AND d.user_email = $2
            ORDER BY d.updated_at DESC
            LIMIT 1
            """,
            poster_id,
            user_email,
        )

    if not row:
        raise HTTPException(status_code=404, detail="Draft not found")

    return await _serialize_draft_row_with_primary_media(dict(row))


@router.get("/api/drafts/{draft_id}")
async def get_draft(
    draft_id: UUID,
    user: dict = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Fetch a single draft for the current user."""
    user_email = require_user_email(user)

    require_db_pool()

    async with db.pool.acquire() as conn:
        row = await conn.fetchrow(
            f"""
            SELECT {_DRAFT_COLUMNS}
            FROM poster_drafts d
            {_PRIMARY_MEDIA_JOIN}
            WHERE d.id = $1
              AND d.user_email = $2
            LIMIT 1
            """,
            draft_id,
            user_email,
        )

    if not row:
        raise HTTPException(status_code=404, detail="Draft not found")

    return await _serialize_draft_row_with_primary_media(dict(row))


@router.post("/api/drafts")
async def create_draft(
    request: DraftRequest,
    user: dict = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Create a new draft for the current user."""
    user_email = require_user_email(user)
    user_id = require_user_id(user)

    require_db_pool()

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
    user_email = require_user_email(user)
    user_id = require_user_id(user)
    update_fields = build_draft_update_fields(request, user_id)
    provided_fields = set(request.model_fields_set)
    if not update_fields:
        raise HTTPException(status_code=400, detail="No fields to update")

    require_db_pool()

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
    user_email = require_user_email(user)

    require_db_pool()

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
                *[_storage.delete_object(settings.drafts_bucket_name, path) for path in media_paths]
            )
        except Exception as exc:
            raise_internal_error(
                logger=logger,
                exc=exc,
                log_message="Failed to delete draft media",
                detail="Failed to delete draft media",
            )

    return {"status": "success", "draft_id": str(draft_id)}


@router.post("/api/drafts/{draft_id}/retry")
async def retry_draft(
    draft_id: UUID,
    user: dict = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Retry processing for a failed draft (alias for publish)."""
    user_email = require_user_email(user)
    require_db_pool()
    return await _publish_draft_v2(draft_id=draft_id, user_email=user_email)


@router.post("/api/drafts/{draft_id}/publish")
async def publish_draft(
    draft_id: UUID,
    user: dict = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """
    Publish a ready draft.

    Runs ``PublishService`` synchronously: validate → dedupe → upsert
    poster + media + event → search blob → return canonical event URL.
    """
    user_email = require_user_email(user)
    require_db_pool()
    return await _publish_draft_v2(draft_id=draft_id, user_email=user_email)


async def _publish_draft_v2(*, draft_id: UUID, user_email: str) -> dict[str, Any]:
    """v2 publish handler — calls PublishService synchronously inside the request."""
    service = PublishService(db_pool=db.pool, storage=_storage)
    try:
        result = await service.publish(draft_id=draft_id, user_email=user_email)
    except PublishError as exc:
        detail: dict[str, Any] = {"error": exc.error_code, "message": exc.message}
        if exc.details:
            detail["details"] = exc.details
        raise HTTPException(status_code=exc.status_code, detail=detail) from exc
    except Exception as exc:  # noqa: BLE001
        raise_internal_error(
            logger=logger,
            exc=exc,
            log_message=f"PublishService failed for draft {draft_id}",
            detail="Failed to publish draft",
        )
    return {
        "status": "published",
        "poster_id": result.poster_id,
        "event_url": result.event_url,
        "is_duplicate": result.is_duplicate,
    }


@router.post("/api/drafts/image")
async def upload_draft_image(
    file: UploadFile = File(...),  # noqa: B008
    user: dict = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Upload a draft image to R2 storage."""
    user_id = require_user_id(user)

    try:
        suffix, content = await validate_image_upload(file)
    except ImageValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    object_path = f"{user_id}/{uuid4().hex}{suffix}"
    content_type = file.content_type or "application/octet-stream"

    try:
        await _storage.upload_object(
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
    user_email = require_user_email(user)

    require_db_pool()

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


def _check_draft_media_limits(
    total_count: int,
    video_count: int,
    media_type: str,
    max_total: int,
    max_video: int,
) -> None:
    """Raise ``HTTPException`` if adding one more item would exceed draft media limits."""
    if total_count + 1 > max_total:
        raise HTTPException(status_code=400, detail="Draft media limit reached")
    if media_type == "video" and video_count + 1 > max_video:
        raise HTTPException(status_code=400, detail="Draft video limit reached")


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
    user_email = require_user_email(user)
    user_id = require_user_id(user)
    media_type = validate_media_type_or_400(media_type)
    sort_order = _validate_sort_order(sort_order)

    require_db_pool()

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

    _check_draft_media_limits(
        total_count,
        video_count,
        media_type,
        settings.max_poster_media_files,
        settings.max_poster_video_files,
    )

    try:
        if media_type == "video":
            suffix, content = await validate_video_upload(file)
        else:
            suffix, content = await validate_image_upload(file)
    except (ImageValidationError, VideoValidationError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    object_key = uuid4().hex
    object_path = f"{user_id}/{object_key}{suffix}"
    content_type = file.content_type or "application/octet-stream"

    try:
        await _storage.upload_object(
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

    preview_path: str | None = None
    if media_type == "image":
        preview = await asyncio.to_thread(build_draft_image_preview, content)
        if preview is not None:
            candidate = f"{user_id}/{object_key}_preview{preview.suffix}"
            try:
                await _storage.upload_object(
                    settings.drafts_bucket_name,
                    candidate,
                    preview.content,
                    preview.content_type,
                )
                preview_path = candidate
            except Exception as exc:
                logger.warning("Failed to upload draft media preview: %s", exc)

    async def _cleanup_orphaned_object() -> None:
        paths = [object_path] + ([preview_path] if preview_path else [])
        try:
            await asyncio.gather(
                *[_storage.delete_object(settings.drafts_bucket_name, path) for path in paths]
            )
        except Exception as exc:
            logger.error(
                "Failed to delete orphaned draft media objects %s: %s",
                paths,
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

            _check_draft_media_limits(
                total_count,
                video_count,
                media_type,
                settings.max_poster_media_files,
                settings.max_poster_video_files,
            )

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
                        preview_path,
                        sort_order,
                        is_primary
                    ) VALUES ($1, $2, $3, $4, $5, $6)
                    RETURNING id, draft_id, media_type, storage_path, preview_path,
                              sort_order, is_primary
                    """,
                draft_id,
                media_type,
                object_path,
                preview_path,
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
    user_email = require_user_email(user)

    if request.media:
        primary_count = sum(1 for item in request.media if item.is_primary)
        if primary_count != 1:
            raise HTTPException(status_code=400, detail="One primary media item is required")

    require_db_pool()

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
    user_email = require_user_email(user)

    require_db_pool()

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
                *[_storage.delete_object(settings.drafts_bucket_name, path) for path in deletions]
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
    user_email = require_user_email(user)

    require_db_pool()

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
        signed_url = await _storage.create_signed_url(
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
