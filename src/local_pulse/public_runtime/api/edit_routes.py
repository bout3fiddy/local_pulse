"""Edit endpoints used by the frontend (ownership + structured event updates)."""

import json
import logging
import os
from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator

from local_pulse.public_runtime.api._route_helpers import validate_media_type_or_400
from local_pulse.public_runtime.api.auth import verify_auth_token
from local_pulse.public_runtime.database import db
from local_pulse.public_runtime.services.poster_urls import build_poster_url
from local_pulse.public_runtime.utils.json_object_coercion import coerce_json_object
from local_pulse.shared.image_validator import ImageValidationError, validate_image_upload
from local_pulse.shared.object_storage_client import get_object_storage_client
from local_pulse.shared.settings import settings as shared_settings
from local_pulse.shared.url_validator import ALLOWED_SCHEMES
from local_pulse.shared.video_validator import VideoValidationError, validate_video_upload

logger = logging.getLogger(__name__)
router = APIRouter()
_storage = get_object_storage_client()
PUBLISHED_POSTER_STATUSES = ("compiled",)
PUBLISHABLE_STATUSES = ("enriched", "compiled")
USER_POSTERS_LIMIT = 50
OWNERSHIP_ERROR_MESSAGE = "You do not have permission to edit this poster"


class PatchEventRequest(BaseModel):
    """Structured partial update for a published event.

    Each field is optional. Only provided fields are applied.
    This is the write surface that matches the structured read model
    rendered by the event page (EventDetail).
    """

    model_config = ConfigDict(str_strip_whitespace=True)

    title: str | None = Field(None, min_length=1, max_length=500)
    description: str | None = Field(None, max_length=5000)
    event_datetime: str | None = Field(None, max_length=40)
    event_datetimes: list[str] | None = None
    location: str | None = Field(None, max_length=500)
    ticketing_url: str | None = Field(None, max_length=2000)
    pricing: dict[str, Any] | None = None

    @field_validator("ticketing_url", mode="before")
    @classmethod
    def _validate_ticketing_url(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = v.strip()
        if not v:
            return None
        from urllib.parse import urlparse

        scheme = urlparse(v).scheme.lower()
        if scheme not in ALLOWED_SCHEMES:
            raise ValueError(
                f"Invalid ticketing URL: scheme '{scheme}' not allowed. Only http/https permitted."
            )
        return v

    is_cancelled: bool | None = None
    is_sold_out: bool | None = None
    is_postponed: bool | None = None
    atmosphere_tags: list[str] | None = None
    overall_theme: str | None = Field(None, max_length=200)
    venue_city: str | None = Field(None, max_length=200)
    # Structured enrichment fields
    description_paragraphs: list[str] | None = None
    genre_tags: list[str] | None = None
    vibe_tags: list[str] | None = None
    type_tags: list[str] | None = None
    event_type: str | None = Field(None, max_length=100)
    lineup_text: str | None = Field(None, max_length=5000)
    embed_urls: list[dict[str, Any]] | None = None

    @field_validator("event_datetime")
    @classmethod
    def validate_event_datetime(cls, value: str | None) -> str | None:
        if value in (None, ""):
            return value
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("event_datetime must be a valid ISO-8601 datetime") from exc
        if parsed.tzinfo is None:
            raise ValueError("event_datetime must include timezone information")
        return parsed.isoformat()

    @field_validator("event_datetimes")
    @classmethod
    def validate_event_datetimes(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return value
        result: list[str] = []
        for i, item in enumerate(value):
            if not item:
                continue
            try:
                parsed = datetime.fromisoformat(item.replace("Z", "+00:00"))
            except ValueError as exc:
                raise ValueError(f"event_datetimes[{i}] must be a valid ISO-8601 datetime") from exc
            if parsed.tzinfo is None:
                raise ValueError(f"event_datetimes[{i}] must include timezone information")
            result.append(parsed.isoformat())
        return result


async def require_poster_owner(poster_id: str, user_email: str) -> None:
    """
    Ensure the user owns the poster, otherwise raise 403.
    """
    can_edit = await db.verify_poster_ownership(poster_id, user_email)
    if not can_edit:
        raise HTTPException(status_code=403, detail=OWNERSHIP_ERROR_MESSAGE)


def _parse_json_object(raw_value: Any, *, poster_id: str, field_name: str) -> dict[str, Any] | None:
    return coerce_json_object(
        raw_value,
        field_name=field_name,
        record_id=poster_id,
        logger=logger,
    )


def _parse_search_blob(raw_value: Any, *, poster_id: str) -> dict[str, Any] | None:
    return _parse_json_object(raw_value, poster_id=poster_id, field_name="search_blob")


def _rebuild_full_text(blob: dict[str, Any]) -> str:
    """Concatenate all text-bearing search_blob fields into a single string.

    This drives the GENERATED ``search_tsv`` column used for full-text search.
    """
    parts: list[str] = []
    # Scalar text fields
    for key in (
        "title",
        "description",
        "lineup_text",
        "venue_name",
        "venue_city",
        "event_type",
        "ticketing_url",
    ):
        val = blob.get(key)
        if isinstance(val, str) and val.strip():
            parts.append(val.strip())
    # List-of-string fields
    for key in (
        "description_paragraphs",
        "artists",
        "participants",
        "tags",
        "genre_tags",
        "vibe_tags",
        "atmosphere_tags",
        "style_tags",
        "mood_tags",
        "type_tags",
    ):
        val = blob.get(key)
        if isinstance(val, list):
            parts.extend(s.strip() for s in val if isinstance(s, str) and s.strip())
    return " ".join(parts)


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


def _cleanup_poster_storage(
    file_path: str | None,
    media_rows: list[dict[str, Any]],
    poster_id_str: str,
) -> list[str]:
    """Delete poster file and related media objects from storage.

    Returns a list of error strings (empty means all deletions succeeded).
    """
    from local_pulse.ingestion.core.storage_registry import get_storage_backend

    errors: list[str] = []
    storage_backend = get_storage_backend()

    if file_path:
        deleted_file = storage_backend.delete_file(file_path)
        if not deleted_file:
            logger.warning(
                "Failed to delete poster file from storage for poster_id=%s",
                poster_id_str,
            )
            errors.append("poster_file_delete_failed")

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
                errors.append("poster_media_storage_delete_failed")
        if preview_path:
            deleted_preview_path = storage_backend.delete_file(preview_path)
            if not deleted_preview_path:
                logger.warning(
                    "Failed to delete poster media preview_path for poster_id=%s",
                    poster_id_str,
                )
                errors.append("poster_media_preview_delete_failed")

    return errors


def _compute_cleanup_status(*, attempted: bool, errors: list[str]) -> str:
    """Return a human-readable cleanup status string.

    * ``"not_required"`` – nothing to clean up and no errors.
    * ``"success"``      – cleanup was attempted and all deletions succeeded.
    * ``"failed"``       – cleanup was attempted (or pre-cleanup failed) with errors.
    """
    if attempted:
        return "failed" if errors else "success"
    if errors:
        return "failed"
    return "not_required"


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
                cleanup_errors.extend(_cleanup_poster_storage(file_path, media_rows, poster_id_str))
        except Exception:
            logger.warning(
                "Poster deleted in DB, but storage cleanup failed for poster_id=%s",
                poster_id_str,
                exc_info=True,
            )
            cleanup_errors.append("storage_cleanup_failed")

        cleanup_status = _compute_cleanup_status(attempted=cleanup_attempted, errors=cleanup_errors)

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


def _coerce_event_datetimes(event_scalar_fields: dict[str, Any]) -> None:
    """Convert ISO string datetimes to native objects for asyncpg."""
    if "event_datetime" in event_scalar_fields:
        raw_dt = event_scalar_fields["event_datetime"]
        if isinstance(raw_dt, str):
            from datetime import datetime as _dt

            event_scalar_fields["event_datetime"] = _dt.fromisoformat(raw_dt)

    if "event_datetimes" in event_scalar_fields:
        from datetime import datetime as _dt

        raw_dts = event_scalar_fields["event_datetimes"] or []
        event_scalar_fields["event_datetimes"] = [
            _dt.fromisoformat(d) if isinstance(d, str) else d for d in raw_dts
        ]


def _build_search_blob_patches(
    patch: dict[str, Any],
    blob_str_mapping: dict[str, str],
) -> dict[str, str]:
    """Build search_blob JSON patch dict from incoming patch fields.

    Returns {blob_key: json_string_value} for all blob keys that need updating.
    """
    blob_json_keys: dict[str, str] = {}
    if "pricing" in patch:
        blob_json_keys["pricing"] = json.dumps(patch["pricing"])
    if "atmosphere_tags" in patch:
        blob_json_keys["atmosphere_tags"] = json.dumps(patch["atmosphere_tags"])
    if "genre_tags" in patch:
        blob_json_keys["genre_tags"] = json.dumps(patch["genre_tags"])
    if "vibe_tags" in patch:
        blob_json_keys["vibe_tags"] = json.dumps(patch["vibe_tags"])
    if "type_tags" in patch:
        blob_json_keys["type_tags"] = json.dumps(patch["type_tags"])
    # Keep search_blob type_tags in sync when event_type is edited
    if "event_type" in patch and "type_tags" not in patch:
        et = patch["event_type"]
        blob_json_keys["type_tags"] = json.dumps([et] if et else [])
    # Keep event_datetime / event_datetimes in sync in search_blob
    if "event_datetimes" in patch:
        dts = patch["event_datetimes"] or []
        # Serialize original ISO strings for the blob (not native datetime objects)
        blob_dts = [d.isoformat() if hasattr(d, "isoformat") else d for d in dts]
        blob_json_keys["event_datetimes"] = json.dumps(blob_dts)
        first = blob_dts[0] if blob_dts else None
        blob_json_keys["event_datetime"] = json.dumps(first)
    elif "event_datetime" in patch:
        dt_val = patch["event_datetime"]
        if hasattr(dt_val, "isoformat"):
            dt_val = dt_val.isoformat()
        blob_json_keys["event_datetimes"] = json.dumps([dt_val] if dt_val else [])
        blob_json_keys["event_datetime"] = json.dumps(dt_val)
    for flag in ("is_cancelled", "is_sold_out", "is_postponed"):
        if flag in patch:
            blob_json_keys[flag] = "true" if patch[flag] else "false"

    blob_patches: dict[str, str] = {}
    for patch_key, blob_key in blob_str_mapping.items():
        if patch_key in patch:
            blob_patches[blob_key] = json.dumps(patch[patch_key])
    blob_patches.update(blob_json_keys)
    return blob_patches


async def _apply_blob_patches_and_embedding(
    conn: Any,
    poster_id: str,
    blob_patches: dict[str, str],
    poster_sets: list[str],
    poster_params: list[Any],
    pidx: int,
) -> int:
    """Merge blob patches into current search_blob, recompute full_text, chain jsonb_set calls.

    Returns updated pidx.
    """
    current_blob_row = await conn.fetchrow(
        "SELECT search_blob FROM posters WHERE poster_id = $1",
        poster_id,
    )
    current_blob = (
        _parse_search_blob(
            current_blob_row["search_blob"] if current_blob_row else None,
            poster_id=poster_id,
        )
        or {}
    )
    # Merge patch values into current blob (parse JSON strings back)
    for bk, bv in blob_patches.items():
        try:
            current_blob[bk] = json.loads(bv)
        except (json.JSONDecodeError, TypeError):
            current_blob[bk] = bv
    blob_patches["full_text"] = json.dumps(_rebuild_full_text(current_blob))

    # Chain jsonb_set calls: jsonb_set(jsonb_set(base, k1, v1), k2, v2)...
    expr = "COALESCE(search_blob, '{}'::jsonb)"
    for blob_key, blob_val in blob_patches.items():
        expr = f"jsonb_set({expr}, ${pidx}, ${pidx + 1}::jsonb)"
        poster_params.append([blob_key])
        poster_params.append(blob_val)
        pidx += 2
    poster_sets.append(f"search_blob = {expr}")
    return pidx


@router.patch("/api/events/{poster_id}")
async def patch_event(
    poster_id: str,
    request: PatchEventRequest,
    user_email: str = Depends(verify_auth_token),
) -> JSONResponse:
    """Structured partial update for a published event.

    Applies provided fields to both the events table and
    search_blob JSONB on the posters table, then returns
    the refreshed event detail.
    """
    try:
        await require_poster_owner(poster_id, user_email)

        poster = await db.get_poster_metadata(poster_id)
        if not poster:
            raise HTTPException(status_code=404, detail="Poster not found")
        if poster.get("status") and poster.get("status") not in PUBLISHABLE_STATUSES:
            raise HTTPException(status_code=409, detail="Poster is not ready for editing")

        # Collect non-None patch fields
        patch: dict[str, Any] = request.model_dump(exclude_unset=True)

        if "title" in patch and not patch["title"]:
            raise HTTPException(status_code=400, detail="Title cannot be blank")
        if patch.get("event_datetime") == "":
            patch["event_datetime"] = None

        # event_datetimes takes precedence — derive event_datetime from it
        if "event_datetimes" in patch:
            dts = patch["event_datetimes"] or []
            patch["event_datetime"] = dts[0] if dts else None

        if not patch:
            raise HTTPException(status_code=400, detail="No fields to update")

        async with db.pool.acquire() as conn, conn.transaction():
            # Update events table
            event_scalar_fields = {
                k: v
                for k, v in patch.items()
                if k
                in (
                    "title",
                    "description",
                    "event_datetime",
                    "event_datetimes",
                    "location",
                    "is_cancelled",
                    "is_sold_out",
                    "is_postponed",
                    "lineup_text",
                )
            }
            # Array/JSONB fields need special handling
            event_array_fields = {
                k: v
                for k, v in patch.items()
                if k
                in (
                    "description_paragraphs",
                    "genre_tags",
                    "vibe_tags",
                    "type_tags",
                )
            }
            event_json_fields = {k: v for k, v in patch.items() if k in ("embed_urls", "pricing")}
            # Fields that need SQL type casts
            event_cast_fields = {
                "event_datetime": "::timestamptz",
                "event_datetimes": "::timestamptz[]",
            }

            _coerce_event_datetimes(event_scalar_fields)

            # Sync event_type → type_tags so EventDetail reflects the edit
            if "event_type" in patch and "type_tags" not in event_array_fields:
                et = patch["event_type"]
                event_array_fields["type_tags"] = [et] if et else []

            all_event_fields = {**event_scalar_fields, **event_array_fields, **event_json_fields}
            if all_event_fields:
                sets = []
                params: list[Any] = []
                for idx, (col, val) in enumerate(all_event_fields.items(), start=1):
                    if col in event_json_fields:
                        sets.append(f"{col} = ${idx}::jsonb")
                        params.append(json.dumps(val))
                    elif col in event_cast_fields:
                        sets.append(f"{col} = ${idx}{event_cast_fields[col]}")
                        params.append(val)
                    else:
                        sets.append(f"{col} = ${idx}")
                        params.append(val)
                params.append(poster_id)
                await conn.execute(
                    f"UPDATE events SET {', '.join(sets)} WHERE poster_id = ${len(params)}",  # noqa: S608
                    *params,
                )

            # Build a single UPDATE for the posters table:
            # column sets + chained search_blob jsonb_set + edit metadata
            poster_sets: list[str] = [
                "last_edited_by = $1",
                "last_edited_at = NOW()",
            ]
            poster_params: list[Any] = [user_email]
            pidx = 2  # next parameter index

            # Direct column updates on posters
            poster_col_mapping: dict[str, str] = {
                "ticketing_url": "ticketing_url",
                "atmosphere_tags": "atmosphere_tags",
                "overall_theme": "overall_theme",
            }
            for patch_key, col in poster_col_mapping.items():
                if patch_key in patch:
                    poster_sets.append(f"{col} = ${pidx}")
                    poster_params.append(patch[patch_key])
                    pidx += 1

            # Chained search_blob updates (string-valued keys)
            blob_str_mapping: dict[str, str] = {
                "title": "title",
                "description": "description",
                "event_datetime": "event_datetime",
                "location": "venue_address",
                "ticketing_url": "ticketing_url",
                "overall_theme": "overall_theme",
                "venue_city": "venue_city",
                "event_type": "event_type",
            }
            blob_patches = _build_search_blob_patches(patch, blob_str_mapping)

            if blob_patches:
                pidx = await _apply_blob_patches_and_embedding(
                    conn, poster_id, blob_patches, poster_sets, poster_params, pidx
                )

            poster_params.append(poster_id)
            await conn.execute(
                f"UPDATE posters SET {', '.join(poster_sets)} WHERE poster_id = ${pidx}",  # noqa: S608
                *poster_params,
            )

            # Recompute embeddings after search_blob changes so semantic search stays current
            if blob_patches:
                from local_pulse.shared.embedding_service import safe_compute_and_store_embedding

                updated_blob_row = await conn.fetchrow(
                    "SELECT search_blob FROM posters WHERE poster_id = $1",
                    poster_id,
                )
                if updated_blob_row and updated_blob_row["search_blob"]:
                    updated_blob = _parse_search_blob(
                        updated_blob_row["search_blob"], poster_id=poster_id
                    )
                    if updated_blob:
                        await safe_compute_and_store_embedding(conn, poster_id, updated_blob)

        logger.info(
            "✅ Structured patch for poster %s by %s: %s",
            poster_id,
            user_email,
            list(patch.keys()),
        )

        # Return refreshed event detail
        event_detail = await db.get_event_detail(poster_id, owner_email=user_email)
        if not event_detail:
            return JSONResponse(content={"status": "success", "poster_id": poster_id})

        from local_pulse.public_runtime.services.serialization_service import serialize_event_detail

        response_data = serialize_event_detail(event_detail)
        return JSONResponse(content=response_data)

    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error patching event %s: %s", poster_id, e, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to update event") from e


async def _refresh_search_blob_after_entity_mutation(
    conn: Any,
    poster_id: str,
    user_email: str,
) -> None:
    """Rebuild participants/artists and full_text in search_blob after entity add/remove/patch."""
    rows = await conn.fetch(
        "SELECT name, entity_type FROM entities WHERE poster_id = $1",
        poster_id,
    )
    blob_row = await conn.fetchrow(
        "SELECT search_blob FROM posters WHERE poster_id = $1",
        poster_id,
    )
    blob = (
        _parse_search_blob(
            blob_row["search_blob"] if blob_row else None,
            poster_id=poster_id,
        )
        or {}
    )

    from local_pulse.shared.entity_types import EntityType

    all_names: list[str] = []
    artist_names: list[str] = []
    venue_name: str | None = None
    for row in rows:
        name = row["name"]
        et = row["entity_type"]
        all_names.append(name)
        try:
            normalized = EntityType.normalize(et)
            if normalized.is_performer:
                artist_names.append(name)
            if normalized.is_venue and venue_name is None:
                venue_name = name
        except Exception:
            pass

    blob["participants"] = all_names
    blob["artists"] = artist_names
    if venue_name is not None:
        blob["venue_name"] = venue_name
    elif "venue_name" in blob:
        del blob["venue_name"]
    blob["full_text"] = _rebuild_full_text(blob)

    await conn.execute(
        """
        UPDATE posters
        SET search_blob = $1::jsonb,
            last_edited_by = $2,
            last_edited_at = NOW()
        WHERE poster_id = $3
        """,
        json.dumps(blob),
        user_email,
        poster_id,
    )

    # Recompute embeddings so semantic search reflects entity changes
    from local_pulse.shared.embedding_service import safe_compute_and_store_embedding

    await safe_compute_and_store_embedding(conn, poster_id, blob)


class PatchEntityDescriptionRequest(BaseModel):
    """Update an entity's description on a published poster."""

    model_config = ConfigDict(str_strip_whitespace=True)

    entity_id: int | None = None
    entity_name: str = Field(..., min_length=1, max_length=300)
    description: str = Field(..., max_length=5000)


@router.patch("/api/poster/{poster_id}/entity-description")
async def patch_entity_description(
    poster_id: str,
    request: PatchEntityDescriptionRequest,
    user_email: str = Depends(verify_auth_token),
) -> JSONResponse:
    """Update an entity's description on a published poster."""
    await require_poster_owner(poster_id, user_email)

    async with db.pool.acquire() as conn, conn.transaction():
        target_entity_id = request.entity_id
        if target_entity_id is None:
            matches = await conn.fetch(
                """
                SELECT entity_id
                FROM entities
                WHERE poster_id = $1
                  AND LOWER(TRIM(name)) = LOWER(TRIM($2))
                """,
                poster_id,
                request.entity_name,
            )
            if not matches:
                raise HTTPException(status_code=404, detail="Entity not found on this poster")
            if len(matches) > 1:
                raise HTTPException(
                    status_code=409,
                    detail="Entity name is ambiguous; retry with entity_id",
                )
            target_entity_id = matches[0]["entity_id"]

        result = await conn.execute(
            """
            UPDATE entities
            SET description = $1
            WHERE entity_id = $2
              AND poster_id = $3
            """,
            request.description,
            target_entity_id,
            poster_id,
        )
        if result == "UPDATE 0":
            raise HTTPException(status_code=404, detail="Entity not found on this poster")

        await _refresh_search_blob_after_entity_mutation(conn, poster_id, user_email)

    logger.info(
        "Updated entity description for '%s' on poster %s by %s",
        request.entity_name,
        poster_id,
        user_email,
    )
    return JSONResponse(content={"status": "success"})


class PatchEntityRequest(BaseModel):
    """Unified entity patch: description, event_role, social_media, spotify, soundcloud."""

    model_config = ConfigDict(str_strip_whitespace=True)

    description: str | None = Field(None, max_length=5000)
    event_role: str | None = Field(None, max_length=200)
    social_media: dict[str, str] | None = None
    spotify: dict[str, Any] | None = None
    soundcloud: dict[str, Any] | None = None

    @field_validator("social_media", mode="before")
    @classmethod
    def _validate_social_media_urls(cls, v: dict[str, str] | None) -> dict[str, str] | None:
        if v is None:
            return None
        from urllib.parse import urlparse

        validated: dict[str, str] = {}
        for key, url in v.items():
            url = url.strip()
            if not url:
                validated[key] = url
                continue
            scheme = urlparse(url).scheme.lower()
            if scheme not in ALLOWED_SCHEMES:
                raise ValueError(
                    f"Invalid URL for {key}: scheme '{scheme}' not allowed. "
                    "Only http/https permitted."
                )
            validated[key] = url
        return validated


@router.patch("/api/poster/{poster_id}/entity/{entity_id}")
async def patch_entity(
    poster_id: str,
    entity_id: int,
    request: PatchEntityRequest,
    user_email: str = Depends(verify_auth_token),
) -> JSONResponse:
    """Unified entity update by ID: description, event_role, social_media."""
    await require_poster_owner(poster_id, user_email)

    sets: list[str] = []
    params: list[Any] = []
    idx = 1

    if request.description is not None:
        sets.append(f"description = ${idx}")
        params.append(request.description)
        idx += 1
    if request.event_role is not None:
        sets.append(f"event_role = ${idx}")
        params.append(request.event_role)
        idx += 1
    if request.social_media is not None:
        sets.append(f"social_media = ${idx}::jsonb")
        params.append(json.dumps(request.social_media))
        idx += 1
    if request.spotify is not None:
        sets.append(f"spotify = ${idx}::jsonb")
        params.append(json.dumps(request.spotify))
        idx += 1
    if request.soundcloud is not None:
        sets.append(f"soundcloud = ${idx}::jsonb")
        params.append(json.dumps(request.soundcloud))
        idx += 1

    if not sets:
        raise HTTPException(status_code=400, detail="No fields to update")

    params.append(entity_id)
    params.append(poster_id)

    async with db.pool.acquire() as conn, conn.transaction():
        result = await conn.execute(
            f"UPDATE entities SET {', '.join(sets)} "  # noqa: S608
            f"WHERE entity_id = ${idx} AND poster_id = ${idx + 1}",
            *params,
        )
        if result == "UPDATE 0":
            raise HTTPException(status_code=404, detail="Entity not found on this poster")

        await _refresh_search_blob_after_entity_mutation(conn, poster_id, user_email)

    logger.info(
        "Updated entity %s on poster %s by %s: %s",
        entity_id,
        poster_id,
        user_email,
        list(request.model_dump(exclude_none=True).keys()),
    )
    return JSONResponse(content={"status": "success"})


class CreateEntityRequest(BaseModel):
    """Request to add an entity to an event."""

    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(..., min_length=1, max_length=300)
    entity_type: str = Field(..., min_length=1, max_length=100)
    description: str | None = Field(None, max_length=5000)
    urls: list[dict[str, str]] | None = None


@router.post("/api/events/{poster_id}/entities")
async def add_entity(
    poster_id: str,
    request: CreateEntityRequest,
    user_email: str = Depends(verify_auth_token),
) -> JSONResponse:
    """Add a new entity to an event."""
    try:
        await require_poster_owner(poster_id, user_email)

        from local_pulse.shared.entity_types import EntityType

        canonical_type = EntityType.normalize(request.entity_type).value

        async with db.pool.acquire() as conn, conn.transaction():
            # Check for duplicate (name + type) within transaction to prevent TOCTOU race
            existing = await conn.fetchrow(
                "SELECT entity_id FROM entities WHERE poster_id = $1 AND LOWER(TRIM(name)) = LOWER(TRIM($2)) AND entity_type = $3",
                poster_id,
                request.name,
                canonical_type,
            )
            if existing:
                raise HTTPException(status_code=409, detail="Entity with this name already exists")

            row = await conn.fetchrow(
                """
                INSERT INTO entities (poster_id, name, entity_type, description, urls)
                VALUES ($1, $2, $3, $4, $5::jsonb)
                RETURNING entity_id
                """,
                poster_id,
                request.name,
                canonical_type,
                request.description,
                json.dumps(request.urls or []),
            )

            await _refresh_search_blob_after_entity_mutation(conn, poster_id, user_email)

        entity_id = row["entity_id"] if row else None
        logger.info("Added entity '%s' to poster %s by %s", request.name, poster_id, user_email)
        return JSONResponse(
            content={"status": "success", "entity_id": entity_id},
            status_code=201,
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error adding entity to poster %s: %s", poster_id, e, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to add entity") from e


@router.delete("/api/events/{poster_id}/entities/{entity_id}")
async def remove_entity(
    poster_id: str,
    entity_id: int,
    user_email: str = Depends(verify_auth_token),
) -> JSONResponse:
    """Remove an entity from an event."""
    try:
        await require_poster_owner(poster_id, user_email)

        async with db.pool.acquire() as conn, conn.transaction():
            result = await conn.execute(
                "DELETE FROM entities WHERE entity_id = $1 AND poster_id = $2",
                entity_id,
                poster_id,
            )
            if result == "DELETE 0":
                raise HTTPException(status_code=404, detail="Entity not found on this poster")

            await _refresh_search_blob_after_entity_mutation(conn, poster_id, user_email)

        logger.info("Removed entity %s from poster %s by %s", entity_id, poster_id, user_email)
        return JSONResponse(content={"status": "success"})
    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            "Error removing entity %s from poster %s: %s", entity_id, poster_id, e, exc_info=True
        )
        raise HTTPException(status_code=500, detail="Failed to remove entity") from e


# ---- Published-poster media mutations ----

MAX_POSTER_MEDIA_FILES = shared_settings.max_poster_media_files
MAX_POSTER_VIDEO_FILES = shared_settings.max_poster_video_files
POSTER_MEDIA_BUCKET = shared_settings.r2_bucket_name


class PosterMediaSyncItem(BaseModel):
    id: UUID
    sort_order: int = Field(..., ge=0)
    is_primary: bool


class PosterMediaSyncRequest(BaseModel):
    media: list[PosterMediaSyncItem] = Field(
        default_factory=list,
        max_length=MAX_POSTER_MEDIA_FILES,
    )


def _serialize_poster_media_row(row: dict[str, Any]) -> dict[str, Any]:
    storage_path = row.get("storage_path")
    preview_path = row.get("preview_path")
    return {
        "id": str(row["id"]),
        "poster_id": str(row["poster_id"]),
        "media_type": row.get("media_type", "image"),
        "sort_order": row.get("sort_order", 0),
        "is_primary": row.get("is_primary", False),
        "width": row.get("width"),
        "height": row.get("height"),
        "duration_seconds": row.get("duration_seconds"),
        "media_url": build_poster_url(storage_path) if storage_path else None,
        "preview_url": build_poster_url(preview_path) if preview_path else None,
    }


async def _cleanup_uploaded_media_object(object_path: str) -> None:
    if shared_settings.local_mode:
        from local_pulse.ingestion.core.storage_registry import get_storage_backend

        get_storage_backend().delete_file(object_path)
        return
    await _storage.delete_object(POSTER_MEDIA_BUCKET, object_path)


async def _store_uploaded_media_object(
    poster_id: str,
    file: UploadFile,
    media_type: str,
) -> str:
    try:
        if media_type == "video":
            suffix, content = await validate_video_upload(file)
        else:
            suffix, content = await validate_image_upload(file)
    except (ImageValidationError, VideoValidationError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    object_path = f"posters/{poster_id}/{uuid4().hex}{suffix}"
    content_type = file.content_type or "application/octet-stream"

    temp_path: str | None = None
    try:
        if shared_settings.local_mode:
            import tempfile

            from local_pulse.ingestion.core.storage_registry import get_storage_backend

            with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
                tmp.write(content)
                temp_path = tmp.name
            storage_backend = get_storage_backend()
            object_path = storage_backend.store_file(temp_path, object_path)
        else:
            await _storage.upload_object(POSTER_MEDIA_BUCKET, object_path, content, content_type)
    except Exception as exc:
        logger.error("Failed to upload poster media: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to upload media") from exc
    finally:
        if temp_path:
            try:
                os.unlink(temp_path)
            except FileNotFoundError:
                pass
            except OSError:
                logger.warning("Failed to delete temp upload file %s", temp_path, exc_info=True)

    return object_path


@router.post("/api/poster/{poster_id}/media")
async def upload_poster_media(
    poster_id: str,
    file: UploadFile = File(...),  # noqa: B008
    media_type: str = Form(...),
    sort_order: int = Form(0),
    *,
    is_primary: bool = Form(default=False),
    user_email: str = Depends(verify_auth_token),  # noqa: B008
) -> JSONResponse:
    """Upload a media item to a published poster."""
    media_type = validate_media_type_or_400(media_type)
    if sort_order < 0:
        raise HTTPException(status_code=400, detail="Sort order must be >= 0")

    await require_poster_owner(poster_id, user_email)

    object_path = await _store_uploaded_media_object(poster_id, file, media_type)

    try:
        async with db.pool.acquire() as conn, conn.transaction():
            await conn.execute(
                "SELECT pg_advisory_xact_lock(hashtext($1))",
                poster_id,
            )
            counts = await conn.fetchrow(
                """
                SELECT COUNT(*) AS total,
                       COUNT(*) FILTER (WHERE media_type = 'video') AS videos
                FROM poster_media
                WHERE poster_id = $1
                """,
                poster_id,
            )
            total_count = int(counts["total"] or 0) if counts else 0
            video_count = int(counts["videos"] or 0) if counts else 0

            if total_count + 1 > MAX_POSTER_MEDIA_FILES:
                raise HTTPException(status_code=400, detail="Poster media limit reached")
            if media_type == "video" and video_count + 1 > MAX_POSTER_VIDEO_FILES:
                raise HTTPException(status_code=400, detail="Poster video limit reached")

            if is_primary:
                await conn.execute(
                    "UPDATE poster_media SET is_primary = FALSE WHERE poster_id = $1",
                    poster_id,
                )
            row = await conn.fetchrow(
                """
                INSERT INTO poster_media (
                    poster_id, media_type, storage_path, sort_order, is_primary
                ) VALUES ($1, $2, $3, $4, $5)
                RETURNING id, poster_id, media_type, storage_path, preview_path,
                          sort_order, is_primary, width, height, duration_seconds
                """,
                poster_id,
                media_type,
                object_path,
                sort_order,
                is_primary,
            )
            if not row:
                raise HTTPException(status_code=500, detail="Failed to create media record")
    except HTTPException:
        try:
            await _cleanup_uploaded_media_object(object_path)
        except Exception:
            logger.warning(
                "Failed to clean up uploaded media object %s after request failure",
                object_path,
                exc_info=True,
            )
        raise
    except Exception as exc:
        logger.error("Failed to insert poster media: %s", exc, exc_info=True)
        try:
            await _cleanup_uploaded_media_object(object_path)
        except Exception:
            logger.warning(
                "Failed to clean up uploaded media object %s after DB failure",
                object_path,
                exc_info=True,
            )
        raise HTTPException(status_code=500, detail="Failed to upload media") from exc

    return JSONResponse(content=_serialize_poster_media_row(dict(row)))


async def _validate_media_replacement_row(
    existing_row: Any,
    new_media_type: str,
    conn: Any,
    poster_id: str,
) -> dict[str, Any]:
    """Validate the existing media row for a replacement operation.

    Raises ``HTTPException`` if the row is missing or the replacement would
    exceed the video-per-poster limit.  Returns the row as a plain dict.
    """
    if not existing_row:
        raise HTTPException(status_code=404, detail="Media item not found")

    existing_media = dict(existing_row)
    if new_media_type == "video" and existing_media.get("media_type") != "video":
        counts = await conn.fetchrow(
            """
            SELECT COUNT(*) FILTER (WHERE media_type = 'video') AS videos
            FROM poster_media
            WHERE poster_id = $1
            """,
            poster_id,
        )
        video_count = int(counts["videos"] or 0) if counts else 0
        if video_count + 1 > MAX_POSTER_VIDEO_FILES:
            raise HTTPException(status_code=400, detail="Poster video limit reached")

    return existing_media


@router.post("/api/poster/{poster_id}/media/{media_id}/replace")
async def replace_poster_media(
    poster_id: str,
    media_id: UUID,
    file: UploadFile = File(...),  # noqa: B008
    media_type: str = Form(...),
    sort_order: int = Form(0),
    *,
    is_primary: bool = Form(default=False),
    user_email: str = Depends(verify_auth_token),  # noqa: B008
) -> JSONResponse:
    """Replace a single published-poster media item without deleting it first."""
    media_type = validate_media_type_or_400(media_type)
    if sort_order < 0:
        raise HTTPException(status_code=400, detail="Sort order must be >= 0")

    await require_poster_owner(poster_id, user_email)

    object_path = await _store_uploaded_media_object(poster_id, file, media_type)

    old_paths: list[str] = []
    try:
        async with db.pool.acquire() as conn, conn.transaction():
            await conn.execute(
                "SELECT pg_advisory_xact_lock(hashtext($1))",
                poster_id,
            )
            existing_row = await conn.fetchrow(
                """
                SELECT media_type, storage_path, preview_path
                FROM poster_media
                WHERE id = $1 AND poster_id = $2
                FOR UPDATE
                """,
                media_id,
                poster_id,
            )
            existing_media = await _validate_media_replacement_row(
                existing_row, media_type, conn, poster_id
            )

            if is_primary:
                await conn.execute(
                    "UPDATE poster_media SET is_primary = FALSE WHERE poster_id = $1",
                    poster_id,
                )

            row = await conn.fetchrow(
                """
                UPDATE poster_media
                SET media_type = $1,
                    storage_path = $2,
                    preview_path = NULL,
                    width = NULL,
                    height = NULL,
                    duration_seconds = NULL,
                    sort_order = $3,
                    is_primary = $4
                WHERE id = $5 AND poster_id = $6
                RETURNING id, poster_id, media_type, storage_path, preview_path,
                          sort_order, is_primary, width, height, duration_seconds
                """,
                media_type,
                object_path,
                sort_order,
                is_primary,
                media_id,
                poster_id,
            )
            if not row:
                raise HTTPException(status_code=500, detail="Failed to replace media record")

            old_paths = [
                path
                for path in [existing_media.get("storage_path"), existing_media.get("preview_path")]
                if path and path != object_path
            ]
    except HTTPException:
        try:
            await _cleanup_uploaded_media_object(object_path)
        except Exception:
            logger.warning(
                "Failed to clean up uploaded replacement object %s after request failure",
                object_path,
                exc_info=True,
            )
        raise
    except Exception as exc:
        logger.error("Failed to replace poster media: %s", exc, exc_info=True)
        try:
            await _cleanup_uploaded_media_object(object_path)
        except Exception:
            logger.warning(
                "Failed to clean up uploaded replacement object %s after DB failure",
                object_path,
                exc_info=True,
            )
        raise HTTPException(status_code=500, detail="Failed to upload media") from exc

    for path in old_paths:
        try:
            await _cleanup_uploaded_media_object(path)
        except Exception:
            logger.warning(
                "Failed to delete replaced media object %s for poster %s",
                path,
                poster_id,
                exc_info=True,
            )

    return JSONResponse(content=_serialize_poster_media_row(dict(row)))


@router.put("/api/poster/{poster_id}/media")
async def sync_poster_media(
    poster_id: str,
    request: PosterMediaSyncRequest,
    user_email: str = Depends(verify_auth_token),
) -> JSONResponse:
    """Sync published-poster media ordering and primary selection."""
    await require_poster_owner(poster_id, user_email)

    if not request.media:
        return JSONResponse(content={"status": "success"})

    primary_count = sum(1 for item in request.media if item.is_primary)
    if primary_count != 1:
        raise HTTPException(status_code=400, detail="Exactly one primary media item required")

    async with db.pool.acquire() as conn, conn.transaction():
        await conn.execute(
            "SELECT pg_advisory_xact_lock(hashtext($1))",
            poster_id,
        )
        rows = await conn.fetch(
            "SELECT id FROM poster_media WHERE poster_id = $1 FOR UPDATE",
            poster_id,
        )
        existing_ids = {row["id"] for row in rows}
        requested_ids = {item.id for item in request.media}

        if not requested_ids.issubset(existing_ids):
            raise HTTPException(status_code=404, detail="Media item not found")
        if requested_ids != existing_ids:
            raise HTTPException(
                status_code=400,
                detail="Sync payload must include every media item for the poster",
            )

        await conn.execute(
            "UPDATE poster_media SET is_primary = FALSE WHERE poster_id = $1",
            poster_id,
        )
        values = [(item.sort_order, item.is_primary, item.id, poster_id) for item in request.media]
        if values:
            await conn.executemany(
                """
                    UPDATE poster_media
                    SET sort_order = $1, is_primary = $2
                    WHERE id = $3 AND poster_id = $4
                    """,
                values,
            )

    return JSONResponse(content={"status": "success"})


@router.delete("/api/poster/{poster_id}/media/{media_id}")
async def delete_poster_media(
    poster_id: str,
    media_id: UUID,
    user_email: str = Depends(verify_auth_token),
) -> JSONResponse:
    """Delete a single media item from a published poster."""
    await require_poster_owner(poster_id, user_email)

    async with db.pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            DELETE FROM poster_media
            WHERE id = $1 AND poster_id = $2
            RETURNING storage_path, preview_path
            """,
            media_id,
            poster_id,
        )

    if not row:
        raise HTTPException(status_code=404, detail="Media item not found")

    # Best-effort storage cleanup — don't fail the request on cleanup errors
    paths = [p for p in [row.get("storage_path"), row.get("preview_path")] if p]
    for path in paths:
        try:
            await _cleanup_uploaded_media_object(path)
        except Exception:
            logger.warning(
                "Failed to delete media object %s for poster %s",
                path,
                poster_id,
                exc_info=True,
            )
    return JSONResponse(content={"status": "success"})
