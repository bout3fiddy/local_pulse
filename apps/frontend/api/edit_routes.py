"""
Edit endpoints for event editing feature.

Allows poster uploaders to edit their events: update fields, replace images,
manage performers, and set status flags.

Uses abstracted validators and repositories for clean, maintainable code.
"""

import asyncio
import json
import logging
import os
from datetime import datetime
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator

from apps.enrichment.compiler.search_blob_extractor import extract_search_blob
from apps.enrichment.extractors.spotify_extractor import SpotifyExtractor
from apps.frontend.api.auth import verify_auth_token
from apps.frontend.config import get_settings
from apps.frontend.database import db
from apps.frontend.services.edit_service import (
    apply_update_request,
    validate_update_fields,
)
from apps.frontend.validators import ValidationError
from apps.shared.constants import (
    MAX_EVENT_DESCRIPTION_LENGTH,
    MAX_EVENT_TITLE_LENGTH,
    MAX_EVENT_TYPE_LENGTH,
    MAX_LOCATION_HINT_LENGTH,
    MAX_PERFORMER_NAME_LENGTH,
    MAX_PULSE_SCRIPT_LENGTH,
    MAX_TAG_LENGTH,
    MAX_URL_LENGTH,
    MAX_VENUE_ADDRESS_LENGTH,
    MAX_VENUE_NAME_LENGTH,
    SPOTIFY_DEFAULT_SEARCH_LIMIT,
    SPOTIFY_MAX_SEARCH_LIMIT,
)
from apps.shared.html_sanitizer import sanitize_pulse_script
from apps.shared.image_validator import ImageValidationError, validate_image_upload

logger = logging.getLogger(__name__)
router = APIRouter()
settings = get_settings()
PUBLISHED_POSTER_STATUSES = ("compiled",)
USER_POSTERS_LIMIT = 50
OWNERSHIP_ERROR_MESSAGE = "You do not have permission to edit this poster"
TagValue = Annotated[str, Field(min_length=1, max_length=MAX_TAG_LENGTH)]
PerformerName = Annotated[str, Field(min_length=1, max_length=MAX_PERFORMER_NAME_LENGTH)]


class PerformerData(BaseModel):
    """Performer data model for rich editing."""

    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=MAX_PERFORMER_NAME_LENGTH)
    entity_id: str | None = (
        None  # Entity ID for updating existing performers (handles name changes)
    )
    entity_type: str | None = Field(default="Performer", max_length=MAX_EVENT_TYPE_LENGTH)
    description: str | None = Field(default=None, max_length=MAX_EVENT_DESCRIPTION_LENGTH)
    instagram_url: HttpUrl | None = Field(default=None, max_length=MAX_URL_LENGTH)
    facebook_url: HttpUrl | None = Field(default=None, max_length=MAX_URL_LENGTH)
    website_url: HttpUrl | None = Field(default=None, max_length=MAX_URL_LENGTH)
    spotify_url: HttpUrl | None = Field(default=None, max_length=MAX_URL_LENGTH)

    @field_validator(
        "entity_id",
        "entity_type",
        "description",
        "instagram_url",
        "facebook_url",
        "website_url",
        "spotify_url",
        mode="before",
    )
    @classmethod
    def _normalize_optional_fields(cls, value: Any) -> Any:
        if value is None:
            return None
        if isinstance(value, str) and not value.strip():
            return None
        return value


class UpdatePosterRequest(BaseModel):
    """Request model for updating poster data."""

    model_config = ConfigDict(str_strip_whitespace=True)

    event_id: str | None = None  # Target specific event for multi-day posters
    title: str | None = Field(default=None, max_length=MAX_EVENT_TITLE_LENGTH)
    description: str | None = Field(default=None, max_length=MAX_EVENT_DESCRIPTION_LENGTH)
    event_datetime: str | None = None
    door_time: str | None = None
    pricing: dict[str, Any] | None = None
    is_cancelled: bool | None = None
    is_sold_out: bool | None = None
    is_postponed: bool | None = None
    venue_name: str | None = Field(default=None, max_length=MAX_VENUE_NAME_LENGTH)
    venue_address: str | None = Field(default=None, max_length=MAX_VENUE_ADDRESS_LENGTH)
    venue_place_id: str | None = None
    location: str | None = Field(default=None, max_length=MAX_LOCATION_HINT_LENGTH)
    ticketing_url: HttpUrl | None = Field(default=None, max_length=MAX_URL_LENGTH)
    event_page_url: HttpUrl | None = Field(default=None, max_length=MAX_URL_LENGTH)
    performers_add: list[PerformerData | PerformerName] | None = (
        None  # Can be PerformerData objects or simple name strings
    )
    performers_remove: list[PerformerName] | None = None
    event_type: str | None = Field(default=None, max_length=MAX_EVENT_TYPE_LENGTH)
    genres: list[TagValue] | None = None
    art_styles: list[TagValue] | None = None

    @field_validator(
        "title",
        "description",
        "event_datetime",
        "door_time",
        "venue_name",
        "venue_address",
        "location",
        "ticketing_url",
        "event_page_url",
        "event_type",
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
                    p.created_at,
                    p.search_blob
                FROM posters p
                LEFT JOIN vision_analysis v ON p.poster_id = v.poster_id
                WHERE p.uploaded_by = $1
                    AND p.status = ANY($2)
                    AND p.search_blob IS NOT NULL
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
                search_blob = row.get("search_blob")
                if isinstance(search_blob, str):
                    try:
                        search_blob = json.loads(search_blob)
                    except json.JSONDecodeError as e:
                        logger.warning(
                            "Failed to parse search_blob for poster_id=%s: %s",
                            row["poster_id"],
                            e,
                        )
                        search_blob = None

                event_date = None
                if isinstance(search_blob, dict):
                    event_date = search_blob.get("event_datetime")
                    if not event_date:
                        event_datetimes = search_blob.get("event_datetimes")
                        if isinstance(event_datetimes, list) and event_datetimes:
                            event_date = event_datetimes[0]

                posters.append(
                    {
                        "poster_id": str(row["poster_id"]),
                        "poster_url": db.get_poster_url(row["file_path"])
                        if row["file_path"]
                        else None,
                        "title": search_blob.get("title")
                        if isinstance(search_blob, dict)
                        else None,
                        "venue_name": search_blob.get("venue_name")
                        if isinstance(search_blob, dict)
                        else None,
                        "venue_city": search_blob.get("venue_city")
                        if isinstance(search_blob, dict)
                        else None,
                        "event_date": event_date,
                        "status": row["status"],
                        "created_at": row["created_at"].isoformat() if row["created_at"] else None,
                    }
                )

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

            status = row["status"]
            is_ready = status in ("enriched", "compiled")
            is_processing = status == "pending_enrichment"
            is_rejected = row["is_safe"] is False
            is_failed = status == "failed"

            return JSONResponse(
                content={
                    "poster_id": poster_id,
                    "status": status,
                    "is_ready": is_ready,
                    "is_processing": is_processing,
                    "is_rejected": is_rejected,
                    "rejection_reason": row["rejection_reason"] if is_rejected else None,
                    "is_failed": is_failed,
                    "failed_reason": row["failed_reason"] if is_failed else None,
                    "title": row["title"],
                }
            )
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

    Removes poster, embeddings, and event data, while preserving entities/venues.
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
        if file_path:
            from apps.ingestion.core.storage import get_storage_backend

            storage_backend = get_storage_backend()
            deleted_file = storage_backend.delete_file(file_path)
            if not deleted_file:
                logger.warning(
                    "Failed to delete poster file from storage for poster_id=%s",
                    poster_id_str,
                )

        deleted = await db.delete_poster(poster_id_str)
        if not deleted:
            raise HTTPException(status_code=404, detail="Poster not found")

        return JSONResponse(content={"status": "success", "poster_id": poster_id_str})
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error deleting poster %s: %s", poster_id_str, e, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to delete poster") from e


@router.patch("/api/poster/{poster_id}")
async def update_poster(
    poster_id: str, request: UpdatePosterRequest, user_email: str = Depends(verify_auth_token)
) -> JSONResponse:
    """
    Update event data. Only the poster uploader can edit.

    @type poster_id: str
    @param poster_id: UUID of the poster

    @type user_email: str
    @param user_email: User email from auth token

    @rtype: JSONResponse
    @return: Success status
    """
    try:
        await require_poster_owner(poster_id, user_email)

        try:
            event_datetime_val, door_time_val = validate_update_fields(request)
        except ValidationError as e:
            raise HTTPException(status_code=400, detail=e.message) from e

        async with db.pool.acquire() as conn, conn.transaction():
            await apply_update_request(
                conn=conn,
                poster_id=poster_id,
                user_email=user_email,
                payload=request,
                event_datetime_val=event_datetime_val,
                door_time_val=door_time_val,
            )

        logger.info(f"✅ Updated poster {poster_id} by {user_email}")
        return JSONResponse(content={"status": "success", "poster_id": poster_id})

    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error updating poster: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to update poster") from e


@router.post("/api/poster/{poster_id}/replace-image")
async def replace_poster_image(
    poster_id: str,
    file: UploadFile = File(...),  # noqa: B008 - FastAPI pattern for required file upload
    user_email: str = Depends(verify_auth_token),  # noqa: B008
) -> JSONResponse:
    """
    Replace poster image while keeping all event data intact.

    @type poster_id: str
    @param poster_id: UUID of the poster

    @type file: UploadFile
    @param file: New image file

    @type user_email: str
    @param user_email: User email from auth token

    @rtype: JSONResponse
    @return: New poster URL
    """
    try:
        await require_poster_owner(poster_id, user_email)

        # Validate image upload (filename sanitization, extension allowlist, content verification)
        try:
            suffix, content = await validate_image_upload(file)
        except ImageValidationError as e:
            raise HTTPException(status_code=400, detail=str(e)) from e

        # Store new image (reuse storage backend from ingestion)
        import hashlib
        import tempfile

        from apps.ingestion.core.storage import get_storage_backend

        # Create temp file with context manager to ensure cleanup
        temp_file_path = None
        try:
            with tempfile.NamedTemporaryFile(
                delete=False, suffix=suffix, dir=tempfile.gettempdir()
            ) as temp_file:
                temp_file.write(content)
                temp_file_path = temp_file.name

            # Generate new file path (keep same structure)
            # MD5 used only for filename generation, not security
            embedding_hash = hashlib.md5(content, usedforsecurity=False).hexdigest()[:8]
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"{timestamp}_{embedding_hash}{suffix}"
            destination_key = f"accepted/{filename}"

            # Store using storage backend
            storage_backend = get_storage_backend()
            new_file_path = storage_backend.store_file(temp_file_path, destination_key)

            # Update database
            async with db.pool.acquire() as conn:
                await conn.execute(
                    """
                    UPDATE posters
                    SET file_path = $1,
                        last_edited_by = $2,
                        last_edited_at = NOW()
                    WHERE poster_id = $3
                """,
                    new_file_path,
                    user_email,
                    poster_id,
                )

            # Generate signed URL
            poster_url = db.get_poster_url(new_file_path)

            logger.info(f"✅ Replaced image for poster {poster_id} by {user_email}")
            return JSONResponse(
                content={"status": "success", "poster_id": poster_id, "poster_url": poster_url}
            )

        finally:
            # Clean up temp file - ensure cleanup even if exceptions occur
            if temp_file_path and os.path.exists(temp_file_path):
                try:
                    os.unlink(temp_file_path)
                except Exception as cleanup_error:
                    logger.warning(f"Failed to cleanup temp file {temp_file_path}: {cleanup_error}")

    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error replacing image: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to replace image") from e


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

        async with db.pool.acquire() as conn:
            if has_valid_search_blob:
                # Update both pulse script and search_blob
                await conn.execute(
                    """
                    UPDATE posters
                    SET compiled_pulse_script = $1,
                        search_blob = $2::jsonb,
                        last_edited_by = $3,
                        last_edited_at = NOW(),
                        updated_at = NOW()
                    WHERE poster_id = $4
                    """,
                    sanitized_script,
                    json.dumps(search_blob),
                    user_email,
                    poster_id,
                )
                logger.info(
                    f"✅ Updated Pulse Script + search_blob for poster {poster_id} by {user_email}"
                )
            else:
                # Update only pulse script, preserve existing search_blob
                await conn.execute(
                    """
                    UPDATE posters
                    SET compiled_pulse_script = $1,
                        last_edited_by = $2,
                        last_edited_at = NOW(),
                        updated_at = NOW()
                    WHERE poster_id = $3
                    """,
                    sanitized_script,
                    user_email,
                    poster_id,
                )
                logger.warning(
                    f"⚠️  Updated Pulse Script for poster {poster_id} by {user_email}, "
                    "but preserved existing search_blob (extraction failed to find title)"
                )

        return JSONResponse(content={"status": "success", "poster_id": poster_id})

    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error updating Pulse Script: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to update Pulse Script") from e


@router.get("/api/spotify/search")
async def search_spotify_artists(
    query: str = Query(..., min_length=1),
    limit: int = Query(SPOTIFY_DEFAULT_SEARCH_LIMIT, ge=1, le=SPOTIFY_MAX_SEARCH_LIMIT),
    user_email: str = Depends(verify_auth_token),  # noqa: ARG001, B008 - auth enforcement
) -> JSONResponse:
    """
    Search for artists on Spotify.

    @type query: str
    @param query: Artist name to search for

    @type limit: int
    @param limit: Maximum number of results (default: 10, max: 20)

    @rtype: JSONResponse
    @return: List of matching artists with metadata
    """
    try:
        if not query or not query.strip():
            raise HTTPException(status_code=400, detail="Query parameter is required")

        # Clamp limit for safety when called outside FastAPI validation
        if limit < 1:
            raise HTTPException(status_code=400, detail="Limit must be at least 1")
        limit = min(limit, SPOTIFY_MAX_SEARCH_LIMIT)

        # Initialize Spotify extractor
        extractor = SpotifyExtractor()

        # Search for artists without blocking the event loop
        artists = await asyncio.to_thread(
            extractor.search_artists,
            query.strip(),
            limit=limit,
        )

        if not artists:
            return JSONResponse(content={"artists": []})

        # Format results for frontend
        results = []
        for artist in artists:
            # Get artist images
            images = artist.get("images", [])
            image_url = images[0]["url"] if images else None

            # Get genres
            genres = artist.get("genres", [])

            results.append(
                {
                    "id": artist.get("id"),
                    "name": artist.get("name"),
                    "url": artist.get("external_urls", {}).get("spotify"),
                    "image_url": image_url,
                    "followers": artist.get("followers", {}).get("total", 0),
                    "popularity": artist.get("popularity", 0),
                    "genres": genres[:3],  # Limit to 3 genres for display
                }
            )

        return JSONResponse(content={"artists": results})

    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error searching Spotify: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to search Spotify") from e
