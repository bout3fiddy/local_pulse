"""Edit endpoints used by the frontend (ownership + Pulse Script updates)."""

import json
import logging
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from apps.frontend.api.auth import verify_auth_token
from apps.frontend.database import db
from apps.frontend.services.indexnow_service import notify_path_published
from apps.frontend.services.seo_url_service import (
    build_event_path_from_detail,
    build_event_path_from_search_blob,
)
from apps.pipeline.compiler.search_blob_extractor import extract_search_blob
from apps.shared.constants import MAX_PULSE_SCRIPT_LENGTH
from apps.shared.html_sanitizer import sanitize_pulse_script

logger = logging.getLogger(__name__)
router = APIRouter()
PUBLISHED_POSTER_STATUSES = ("compiled",)
PUBLISHABLE_STATUSES = ("enriched", "compiled")
USER_POSTERS_LIMIT = 50
OWNERSHIP_ERROR_MESSAGE = "You do not have permission to edit this poster"


class UpdatePulseScriptRequest(BaseModel):
    """Request model for updating Pulse Script."""

    model_config = ConfigDict(str_strip_whitespace=True)

    compiled_pulse_script: str = Field(max_length=MAX_PULSE_SCRIPT_LENGTH)


async def require_poster_owner(poster_id: str, user_email: str) -> None:
    """
    Ensure the user owns the poster, otherwise raise 403.

    @param poster_id: Poster UUID
    @param user_email: Authenticated user email
    """
    can_edit = await db.verify_poster_ownership(poster_id, user_email)
    if not can_edit:
        raise HTTPException(status_code=403, detail=OWNERSHIP_ERROR_MESSAGE)


def _parse_json_object(raw_value: Any, *, poster_id: str, field_name: str) -> dict[str, Any] | None:
    if isinstance(raw_value, dict):
        return raw_value
    if isinstance(raw_value, str):
        try:
            parsed = json.loads(raw_value)
        except json.JSONDecodeError as exc:
            logger.warning(
                "Failed to parse %s for poster_id=%s: %s",
                field_name,
                poster_id,
                exc,
            )
            return None
        return parsed if isinstance(parsed, dict) else None
    return None


def _parse_search_blob(raw_value: Any, *, poster_id: str) -> dict[str, Any] | None:
    return _parse_json_object(raw_value, poster_id=poster_id, field_name="search_blob")


def _extract_event_date(search_blob: dict[str, Any] | None) -> str | None:
    if not search_blob:
        return None
    event_date = search_blob.get("event_datetime")
    if event_date:
        return event_date
    event_datetimes = search_blob.get("event_datetimes")
    if isinstance(event_datetimes, list):
        for value in event_datetimes:
            if value:
                return value
    return None


def _build_poster_summary(
    row: dict[str, Any], search_blob: dict[str, Any] | None, event_date: str | None
) -> dict[str, Any]:
    return {
        "poster_id": str(row["poster_id"]),
        "poster_url": db.get_poster_url(row["file_path"]) if row["file_path"] else None,
        "title": search_blob.get("title") if search_blob else None,
        "venue_name": search_blob.get("venue_name") if search_blob else None,
        "venue_city": search_blob.get("venue_city") if search_blob else None,
        "event_date": event_date,
        "status": row["status"],
        "published": row.get("published", True),
        "created_at": row["created_at"].isoformat() if row["created_at"] else None,
    }


def _build_poster_status_payload(row: dict[str, Any], poster_id: str) -> dict[str, Any]:
    status = row["status"]
    is_ready = status in ("enriched", "compiled")
    is_processing = status == "pending_enrichment"
    is_rejected = row["is_safe"] is False
    is_failed = status == "failed"
    published = row.get("published", True)

    return {
        "poster_id": poster_id,
        "status": status,
        "is_ready": is_ready,
        "is_processing": is_processing,
        "is_rejected": is_rejected,
        "rejection_reason": row["rejection_reason"] if is_rejected else None,
        "is_failed": is_failed,
        "failed_reason": row["failed_reason"] if is_failed else None,
        "title": row["title"],
        "published": published,
    }


def _build_pulse_script_update(
    *,
    sanitized_script: str,
    poster_id: str,
    user_email: str,
    search_blob: dict[str, Any] | None,
) -> tuple[str, tuple[Any, ...]]:
    has_valid_search_blob = bool(search_blob and search_blob.get("title"))
    if has_valid_search_blob:
        return (
            """
            UPDATE posters
            SET compiled_pulse_script = $1,
                search_blob = $2::jsonb,
                published = TRUE,
                last_edited_by = $3,
                last_edited_at = NOW(),
                updated_at = NOW()
            WHERE poster_id = $4
            """,
            (sanitized_script, json.dumps(search_blob), user_email, poster_id),
        )

    return (
        """
        UPDATE posters
        SET compiled_pulse_script = $1,
            published = TRUE,
            last_edited_by = $2,
            last_edited_at = NOW(),
            updated_at = NOW()
        WHERE poster_id = $3
        """,
        (sanitized_script, user_email, poster_id),
    )


@router.get("/api/poster/{poster_id}/can-edit")
async def can_edit_poster(
    poster_id: str, user_email: str = Depends(verify_auth_token)
) -> JSONResponse:
    """
    Check if user can edit this poster.

    @type poster_id: str
    @param poster_id: UUID of the poster

    @type user_email: str
    @param user_email: User email from auth token

    @rtype: JSONResponse
    @return: {can_edit: bool, reason: str}
    """
    try:
        can_edit = await db.verify_poster_ownership(poster_id, user_email)

        if can_edit:
            return JSONResponse(content={"can_edit": True, "reason": "User owns this poster"})
        else:
            return JSONResponse(
                content={"can_edit": False, "reason": "User does not own this poster"}
            )
    except Exception as e:
        logger.error("Error checking edit permission: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to check edit permission") from e


@router.get("/api/my-posters")
async def get_my_posters(user_email: str = Depends(verify_auth_token)) -> JSONResponse:
    """
    Get all posters uploaded by the current user.

    Returns list of poster summaries for the upload modal's published events view.
    """
    try:
        async with db.pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT
                    p.poster_id,
                    p.file_path,
                    p.status,
                    p.published,
                    p.created_at,
                    p.search_blob
                FROM posters p
                LEFT JOIN vision_analysis v ON p.poster_id = v.poster_id
                WHERE p.uploaded_by = $1
                    AND p.status = ANY($2)
                    AND p.search_blob IS NOT NULL
                    AND p.published = TRUE
                    AND (v.is_safe IS NULL OR v.is_safe = true)
                ORDER BY p.created_at DESC
                LIMIT $3
                """,
                user_email,
                list(PUBLISHED_POSTER_STATUSES),
                USER_POSTERS_LIMIT,
            )

            posters = []
            for row in rows:
                row_dict = dict(row)
                poster_id = str(row_dict["poster_id"])
                search_blob = _parse_search_blob(row_dict.get("search_blob"), poster_id=poster_id)
                event_date = _extract_event_date(search_blob)
                posters.append(_build_poster_summary(row_dict, search_blob, event_date))

            return JSONResponse(content=posters)
    except Exception as e:
        logger.error("Error fetching user posters: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to fetch posters") from e


@router.get("/api/poster/{poster_id}/status")
async def get_poster_status(
    poster_id: str, user_email: str = Depends(verify_auth_token)
) -> JSONResponse:
    """
    Get the enrichment status of a poster.

    Used by upload modal to poll until enrichment completes.
    Returns status and whether poster is ready to view.

    Status flow: pending_enrichment → enriched → compiled
    """
    # Validate UUID format before database query
    try:
        UUID(poster_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid poster ID format") from None

    try:
        async with db.pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                SELECT
                    p.poster_id,
                    p.status,
                    p.uploaded_by,
                    p.failed_reason,
                    p.published,
                    e.title,
                    va.is_safe,
                    va.rejection_reason
                FROM posters p
                LEFT JOIN events e ON p.poster_id = e.poster_id
                LEFT JOIN vision_analysis va ON p.poster_id = va.poster_id
                WHERE p.poster_id = $1
                LIMIT 1
                """,
                poster_id,
            )

            if not row:
                raise HTTPException(status_code=404, detail="Poster not found")

            # Check ownership
            if row["uploaded_by"] != user_email:
                raise HTTPException(status_code=403, detail="Not authorized to view this poster")

            payload = _build_poster_status_payload(dict(row), poster_id)
            return JSONResponse(content=payload)
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error fetching poster status: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to fetch poster status") from e


@router.delete("/api/poster/{poster_id}")
async def delete_poster(
    poster_id: UUID, user_email: str = Depends(verify_auth_token)
) -> JSONResponse:
    """
    Delete a published poster and related event data.

    Removes poster and event data while preserving entities/venues.
    """
    poster_id_str = str(poster_id)
    try:
        poster = await db.get_poster_metadata(poster_id_str)
        if not poster:
            raise HTTPException(status_code=404, detail="Poster not found")

        owner_email = poster.get("uploaded_by")
        if not owner_email or owner_email.lower().strip() != user_email.lower().strip():
            raise HTTPException(
                status_code=403, detail="You do not have permission to delete this poster"
            )

        status = poster.get("status")
        if status not in PUBLISHED_POSTER_STATUSES:
            raise HTTPException(status_code=409, detail="Poster is not published yet")

        file_path = poster.get("file_path")

        cleanup_errors: list[str] = []
        media_rows: list[dict[str, Any]] = []

        # Capture related media paths before DB delete so post-delete cleanup can be attempted.
        try:
            async with db.pool.acquire() as conn:
                media_rows_result = await conn.fetch(
                    """
                    SELECT storage_path, preview_path
                    FROM poster_media
                    WHERE poster_id = $1
                    """,
                    poster_id_str,
                )
            media_rows = [dict(row) for row in media_rows_result]
        except Exception:
            logger.warning(
                "Poster media lookup failed before delete for poster_id=%s",
                poster_id_str,
                exc_info=True,
            )
            cleanup_errors.append("media_lookup_failed")

        deleted = await db.delete_poster(poster_id_str)
        if not deleted:
            raise HTTPException(status_code=404, detail="Poster not found")

        cleanup_attempted = bool(file_path or media_rows)
        try:
            if cleanup_attempted:
                from apps.ingestion.core.storage import get_storage_backend

                storage_backend = get_storage_backend()

                if file_path:
                    deleted_file = storage_backend.delete_file(file_path)
                    if not deleted_file:
                        logger.warning(
                            "Failed to delete poster file from storage for poster_id=%s",
                            poster_id_str,
                        )
                        cleanup_errors.append("poster_file_delete_failed")

                for row in media_rows:
                    storage_path = row.get("storage_path")
                    preview_path = row.get("preview_path")
                    if storage_path:
                        deleted_storage_path = storage_backend.delete_file(storage_path)
                        if not deleted_storage_path:
                            logger.warning(
                                "Failed to delete poster media storage_path for poster_id=%s",
                                poster_id_str,
                            )
                            cleanup_errors.append("poster_media_storage_delete_failed")
                    if preview_path:
                        deleted_preview_path = storage_backend.delete_file(preview_path)
                        if not deleted_preview_path:
                            logger.warning(
                                "Failed to delete poster media preview_path for poster_id=%s",
                                poster_id_str,
                            )
                            cleanup_errors.append("poster_media_preview_delete_failed")
        except Exception:
            logger.warning(
                "Poster deleted in DB, but storage cleanup failed for poster_id=%s",
                poster_id_str,
                exc_info=True,
            )
            cleanup_errors.append("storage_cleanup_failed")

        cleanup_status = "not_required"
        if cleanup_attempted:
            cleanup_status = "failed" if cleanup_errors else "success"
        elif cleanup_errors:
            cleanup_status = "failed"

        return JSONResponse(
            content={
                "status": "success",
                "poster_id": poster_id_str,
                "cleanup_status": cleanup_status,
                "cleanup_errors": cleanup_errors,
            }
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error deleting poster %s: %s", poster_id_str, e, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to delete poster") from e


@router.put("/api/events/{poster_id}/pulse-script")
async def update_pulse_script(
    poster_id: str,
    request: UpdatePulseScriptRequest,
    user_email: str = Depends(verify_auth_token),
) -> JSONResponse:
    """
    Update the Pulse Script for a poster.

    Sanitizes input to prevent stored XSS attacks.
    Re-extracts search_blob from the updated Pulse Script for efficient querying.

    @type poster_id: str
    @param poster_id: UUID of the poster

    @type request: UpdatePulseScriptRequest
    @param request: Request containing new Pulse Script

    @type user_email: str
    @param user_email: User email from auth token

    @rtype: JSONResponse
    @return: Success status
    """
    try:
        await require_poster_owner(poster_id, user_email)

        # Ensure poster exists and is in a publishable state; tolerate missing fields in older schemas
        poster = await db.get_poster_metadata(poster_id)
        if not poster:
            raise HTTPException(status_code=404, detail="Poster not found")
        if poster.get("status") and poster.get("status") not in PUBLISHABLE_STATUSES:
            raise HTTPException(status_code=409, detail="Poster is not ready to publish")

        # Sanitize input to prevent stored XSS (CWE-79)
        sanitized_script = sanitize_pulse_script(
            request.compiled_pulse_script,
            log_context=f"poster_id={poster_id}, user={user_email}",
        )

        # Re-extract search_blob from the updated Pulse Script
        # Only update search_blob if extraction produced a valid title
        # This prevents overwriting valid search data with null values when
        # the edited content can't be parsed (matching pulse_compiler.py behavior)
        search_blob = extract_search_blob(sanitized_script)
        has_valid_search_blob = bool(search_blob and search_blob.get("title"))

        update_query, params = _build_pulse_script_update(
            sanitized_script=sanitized_script,
            poster_id=poster_id,
            user_email=user_email,
            search_blob=search_blob,
        )

        async with db.pool.acquire() as conn, conn.transaction():
            await conn.execute(update_query, *params)

        if has_valid_search_blob:
            logger.info(
                "✅ Updated Pulse Script + search_blob for poster %s by %s",
                poster_id,
                user_email,
            )
        else:
            logger.warning(
                "⚠️  Updated Pulse Script for poster %s by %s, "
                "but preserved existing search_blob (extraction failed to find title)",
                poster_id,
                user_email,
            )

        # IndexNow notification must not fail the request after the write is committed.
        try:
            previous_search_blob = _parse_search_blob(
                poster.get("search_blob"), poster_id=poster_id
            )
            effective_search_blob = search_blob if has_valid_search_blob else previous_search_blob
            venue_google_places = _parse_json_object(
                poster.get("venue_google_places_text"),
                poster_id=poster_id,
                field_name="venue_google_places",
            )
            event_detail = await db.get_event_detail(poster_id, owner_email=user_email)
            if event_detail:
                canonical_path = build_event_path_from_detail(event_detail)
            else:
                canonical_path = build_event_path_from_search_blob(
                    poster_id=poster_id,
                    search_blob=effective_search_blob,
                    venue_google_places=venue_google_places,
                )
            notify_path_published(canonical_path)
        except Exception as indexnow_error:
            logger.warning(
                "IndexNow notify skipped for poster %s after successful update: %s",
                poster_id,
                indexnow_error,
                exc_info=True,
            )

        return JSONResponse(content={"status": "success", "poster_id": poster_id})

    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error updating Pulse Script: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to update Pulse Script") from e
