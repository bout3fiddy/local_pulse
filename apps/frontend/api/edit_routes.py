"""
Edit endpoints for event editing feature.

Allows poster uploaders to edit their events: update fields, replace images,
manage performers, and set status flags.

Uses abstracted validators and repositories for clean, maintainable code.
"""

import json
import logging
import os
from datetime import datetime
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from apps.enrichment.compiler.search_blob_extractor import extract_search_blob
from apps.enrichment.extractors.google_places_extractor import GooglePlacesExtractor
from apps.frontend.api.auth import verify_auth_token
from apps.frontend.config import get_google_places_api_key, get_settings
from apps.frontend.database import db
from apps.frontend.repositories import EventRepository, PerformerRepository
from apps.frontend.repositories.base import NOT_PROVIDED
from apps.frontend.validators import ValidationError, validate_datetime, validate_door_time
from apps.shared.html_sanitizer import sanitize_pulse_script
from apps.shared.image_validator import ImageValidationError, validate_image_upload

logger = logging.getLogger(__name__)
router = APIRouter()
settings = get_settings()
PUBLISHED_POSTER_STATUSES = ("compiled",)
USER_POSTERS_LIMIT = 50


class PerformerData(BaseModel):
    """Performer data model for rich editing."""

    name: str
    entity_id: str | None = (
        None  # Entity ID for updating existing performers (handles name changes)
    )
    entity_type: str | None = "Performer"
    description: str | None = None
    instagram_url: str | None = None
    facebook_url: str | None = None
    website_url: str | None = None
    spotify_url: str | None = None


class UpdatePosterRequest(BaseModel):
    """Request model for updating poster data."""

    event_id: str | None = None  # Target specific event for multi-day posters
    title: str | None = None
    description: str | None = None
    event_datetime: str | None = None
    door_time: str | None = None
    pricing: dict[str, Any] | None = None
    is_cancelled: bool | None = None
    is_sold_out: bool | None = None
    is_postponed: bool | None = None
    venue_name: str | None = None
    venue_address: str | None = None
    venue_place_id: str | None = None
    location: str | None = None
    ticketing_url: str | None = None
    event_page_url: str | None = None
    performers_add: list[dict[str, Any] | str] | None = (
        None  # Can be PerformerData objects or simple name strings
    )
    performers_remove: list[str] | None = None
    event_type: str | None = None
    genres: list[str] | None = None
    art_styles: list[str] | None = None


class UpdatePulseScriptRequest(BaseModel):
    """Request model for updating Pulse Script."""

    compiled_pulse_script: str


@router.get("/api/poster/{poster_id}/can-edit")
async def can_edit_poster(poster_id: str, user_email: str = Depends(verify_auth_token)):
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
        logger.error(f"Error checking edit permission: {e}", exc_info=True)
        raise HTTPException(
            status_code=500, detail=f"Failed to check edit permission: {str(e)}"
        ) from e


@router.get("/api/my-posters")
async def get_my_posters(user_email: str = Depends(verify_auth_token)):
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
        logger.error(f"Error fetching user posters: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to fetch posters: {str(e)}") from e


@router.get("/api/poster/{poster_id}/status")
async def get_poster_status(poster_id: str, user_email: str = Depends(verify_auth_token)):
    """
    Get the enrichment status of a poster.

    Used by upload modal to poll until enrichment completes.
    Returns status and whether poster is ready to view.

    Status flow: pending_pre_enrichment → pending_enrichment → enriched → compiled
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
                    e.title,
                    va.is_safe,
                    va.rejection_reason
                FROM posters p
                LEFT JOIN events e ON p.poster_id = e.poster_id
                LEFT JOIN vision_analysis va ON p.poster_id = va.poster_id
                WHERE p.poster_id = $1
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
            is_processing = status in ("pending_pre_enrichment", "pending_enrichment")
            is_rejected = row["is_safe"] is False

            return JSONResponse(
                content={
                    "poster_id": poster_id,
                    "status": status,
                    "is_ready": is_ready,
                    "is_processing": is_processing,
                    "is_rejected": is_rejected,
                    "rejection_reason": row["rejection_reason"] if is_rejected else None,
                    "title": row["title"],
                }
            )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching poster status: {e}", exc_info=True)
        raise HTTPException(
            status_code=500, detail=f"Failed to fetch poster status: {str(e)}"
        ) from e


@router.delete("/api/poster/{poster_id}")
async def delete_poster(poster_id: UUID, user_email: str = Depends(verify_auth_token)):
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
        logger.error(f"Error deleting poster {poster_id_str}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to delete poster: {str(e)}") from e


async def lookup_and_update_venue(
    poster_id: str, venue_name: str, venue_address: str, conn, place_id: str | None = None
) -> dict[str, Any] | None:
    """
    Lookup venue using Google Places API and update entities table.

    @type poster_id: str
    @param poster_id: UUID of the poster

    @type venue_name: str
    @param venue_name: Name of the venue

    @type venue_address: str
    @param venue_address: Address of the venue

    @type conn: asyncpg.Connection
    @param conn: Database connection

    @type place_id: Optional[str]
    @param place_id: Google Places place_id if available from autocomplete

    @rtype: Optional[Dict[str, Any]]
    @return: Google Places data if found, None otherwise
    """
    try:
        # Initialize Google Places extractor
        # Use centralized function that checks env vars and falls back to GCP Secret Manager
        api_key = get_google_places_api_key()

        if not api_key:
            logger.warning("Google Places API key not configured, skipping venue lookup")
            return None

        extractor = GooglePlacesExtractor(api_key=api_key)

        # Build search query - if place_id is provided, use venue_name/address for search
        # (The place_id will be stored from autocomplete selection)
        query = f"{venue_name}, {venue_address}" if venue_address else venue_name

        if not query.strip():
            logger.warning("No venue query provided")
            return None

        # Search for venue
        places = await extractor.search_places(
            query=query,
            max_results=1,
            region_code="NL",  # Netherlands
        )

        if not places:
            logger.warning(f"No Google Places results for: {query}")
            return None

        place = places[0]

        # If place_id was provided from autocomplete, prefer it over search result
        if place_id:
            place["id"] = place_id

        # Parse Google Places response into our format
        # Use place_id from parameter if provided (from autocomplete), otherwise use search result id
        final_place_id = place_id or place.get("id")

        google_places_data = {
            "name": place.get("displayName", {}).get("text", venue_name)
            if isinstance(place.get("displayName"), dict)
            else (place.get("name") or venue_name),
            "address": place.get("formattedAddress", venue_address)
            if place.get("formattedAddress")
            else (place.get("address") or venue_address),
            "rating": place.get("rating"),
            "website": place.get("websiteUri") or place.get("website"),
            "phone": place.get("internationalPhoneNumber")
            or place.get("nationalPhoneNumber")
            or place.get("phone"),
            "google_maps_uri": place.get("googleMapsUri") or place.get("google_maps_uri"),
            "place_id": final_place_id,
            "addressComponents": place.get("addressComponents", [])
            or place.get("address_components", []),
        }

        # Update or create venue entity atomically
        # Use CTE to delete old venue entities and insert new one in single transaction
        # Use google_places_data["name"] instead of venue_name to ensure we use the name
        # extracted from Google Places API (which has fallback to venue_name if API doesn't return one)
        entity_name = google_places_data["name"]
        await conn.execute(
            """
            WITH deleted AS (
                DELETE FROM entities
                WHERE poster_id = $1
                AND entity_type IN ('Venue', 'venue', 'VENUE')
                RETURNING poster_id
            )
            INSERT INTO entities (
                poster_id, name, entity_type, confidence,
                google_places, enriched_at, enrichment_version
            ) VALUES ($1, $2, $3, $4, $5, NOW(), 'v3_manual_edit')
        """,
            poster_id,
            entity_name,
            "Venue",
            0.95,
            json.dumps(google_places_data),
        )

        logger.info(f"✅ Updated venue entity for poster {poster_id}: {entity_name}")
        return google_places_data

    except Exception as e:
        # Re-raise exceptions to properly abort the transaction
        # This prevents "transaction is aborted" errors from subsequent SQL commands
        logger.error(f"Error looking up venue: {e}", exc_info=True)
        raise


@router.patch("/api/poster/{poster_id}")
async def update_poster(
    poster_id: str, request: UpdatePosterRequest, user_email: str = Depends(verify_auth_token)
):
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
        # Verify ownership
        can_edit = await db.verify_poster_ownership(poster_id, user_email)
        if not can_edit:
            raise HTTPException(
                status_code=403, detail="You do not have permission to edit this poster"
            )

        async with db.pool.acquire() as conn, conn.transaction():
            # Prepare validated values for event update
            event_datetime_val = NOT_PROVIDED
            door_time_val = NOT_PROVIDED

            # Validate datetime if provided
            if request.event_datetime is not None:
                try:
                    event_datetime_val = validate_datetime(request.event_datetime)
                except ValidationError as e:
                    raise HTTPException(status_code=400, detail=e.message) from e

            # Validate door_time if provided
            if request.door_time is not None:
                try:
                    door_time_val = validate_door_time(request.door_time)
                except ValidationError as e:
                    raise HTTPException(status_code=400, detail=e.message) from e

            # Update events table using repository
            await EventRepository.update_event(
                conn=conn,
                poster_id=poster_id,
                user_email=user_email,
                event_id=request.event_id if request.event_id is not None else NOT_PROVIDED,
                title=request.title if request.title is not None else NOT_PROVIDED,
                description=request.description
                if request.description is not None
                else NOT_PROVIDED,
                event_datetime=event_datetime_val,
                door_time=door_time_val,
                pricing=request.pricing if request.pricing is not None else NOT_PROVIDED,
                is_cancelled=request.is_cancelled
                if request.is_cancelled is not None
                else NOT_PROVIDED,
                is_sold_out=request.is_sold_out
                if request.is_sold_out is not None
                else NOT_PROVIDED,
                is_postponed=request.is_postponed
                if request.is_postponed is not None
                else NOT_PROVIDED,
                location=request.location if request.location is not None else NOT_PROVIDED,
                event_page_url=request.event_page_url
                if request.event_page_url is not None
                else NOT_PROVIDED,
            )

            # Update posters table using repository
            if request.ticketing_url is not None:
                await EventRepository.update_poster(
                    conn=conn,
                    poster_id=poster_id,
                    user_email=user_email,
                    ticketing_url=request.ticketing_url,
                )

            # Handle venue lookup if venue_name, venue_address, or venue_place_id provided
            if request.venue_place_id or request.venue_name or request.venue_address:
                venue_data = await lookup_and_update_venue(
                    poster_id,
                    request.venue_name or "",
                    request.venue_address or "",
                    conn,
                    place_id=request.venue_place_id,
                )

                location_value = (
                    venue_data["address"]
                    if venue_data and venue_data.get("address")
                    else request.venue_name
                )

                if (venue_data and venue_data.get("address")) or request.venue_name:
                    if request.event_id is not None:
                        event_id = request.event_id
                        try:
                            if isinstance(event_id, str) and event_id.isdigit():
                                event_id = int(event_id)
                        except (ValueError, TypeError):
                            pass
                        await conn.execute(
                            "UPDATE events SET location = $1 WHERE poster_id = $2 AND event_id = $3",
                            location_value,
                            poster_id,
                            event_id,
                        )
                    else:
                        await conn.execute(
                            "UPDATE events SET location = $1 WHERE poster_id = $2",
                            location_value,
                            poster_id,
                        )

            # Handle performers using repository
            if request.performers_add:
                performer_names = await _process_performers_add(
                    conn, poster_id, request.performers_add
                )

                # Update events.performers array
                if performer_names:
                    await EventRepository.update_performers_array(
                        conn,
                        poster_id,
                        performer_names,
                        action="add",
                        event_id=request.event_id if request.event_id is not None else NOT_PROVIDED,
                    )

            if request.performers_remove:
                # Remove from entities
                await PerformerRepository.delete_performers(
                    conn, poster_id, request.performers_remove
                )

                # Update events.performers array
                await EventRepository.update_performers_array(
                    conn,
                    poster_id,
                    request.performers_remove,
                    action="remove",
                    event_id=request.event_id if request.event_id is not None else NOT_PROVIDED,
                )

            # Handle vision_context updates (event_type, genres, art_styles)
            if (
                request.event_type is not None
                or request.genres is not None
                or request.art_styles is not None
            ):
                # Fetch existing vision_context - only update if row exists
                # We cannot create new vision_analysis rows without vision_model (NOT NULL constraint)
                existing_vc = await conn.fetchrow(
                    """
                        SELECT vision_context FROM vision_analysis WHERE poster_id = $1
                    """,
                    poster_id,
                )

                if existing_vc:
                    # Parse existing vision_context safely using database helper
                    vc_raw = existing_vc["vision_context"]
                    vc_data = db._parse_json(vc_raw) or {}

                    # Ensure we have a dict to work with (if _parse_json returned a list)
                    if not isinstance(vc_data, dict):
                        logger.warning(
                            f"vision_context for poster {poster_id} is not a dict: {type(vc_data)}"
                        )
                        vc_data = {}

                    # Update only provided fields
                    if request.event_type is not None:
                        vc_data["event_type"] = request.event_type if request.event_type else None
                    if request.genres is not None:
                        vc_data["genre_hints"] = request.genres if request.genres else []
                    if request.art_styles is not None:
                        vc_data["art_style_tags"] = request.art_styles if request.art_styles else []

                    # Update existing row (don't create new one - requires vision_model)
                    await conn.execute(
                        """
                            UPDATE vision_analysis
                            SET vision_context = $1::jsonb,
                                updated_at = NOW()
                            WHERE poster_id = $2
                        """,
                        json.dumps(vc_data),
                        poster_id,
                    )

                    logger.info(f"✅ Updated vision_context for poster {poster_id}")
                else:
                    # No existing vision_analysis row - log warning but don't fail
                    # Manual edits can't create vision_analysis rows without vision_model
                    logger.warning(
                        f"⚠️  Cannot update vision_context for poster {poster_id}: no existing vision_analysis row"
                    )

        logger.info(f"✅ Updated poster {poster_id} by {user_email}")
        return JSONResponse(content={"status": "success", "poster_id": poster_id})

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating poster: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to update poster: {str(e)}") from e


async def _process_performers_add(
    conn, poster_id: str, performers: list[dict[str, Any] | str]
) -> list[str]:
    """
    Process performer additions - handles both dict and string formats.

    @type conn: asyncpg.Connection
    @param conn: Database connection

    @type poster_id: str
    @param poster_id: UUID of the poster

    @type performers: List[Union[Dict[str, Any], str]]
    @param performers: List of performers (dicts with rich data or simple name strings)

    @rtype: List[str]
    @return: List of performer names that were processed
    """
    performer_names = []

    for performer in performers:
        if isinstance(performer, dict):
            # Rich performer data
            name = performer.get("name", "").strip()
            if not name:
                continue

            entity_id = performer.get("entity_id")

            if entity_id:
                # Update existing performer (preserves data not in request)
                success = await PerformerRepository.update_performer(
                    conn=conn,
                    entity_id=entity_id,
                    poster_id=poster_id,
                    performer_data=performer,
                    preserve_missing=True,
                )
                if success:
                    performer_names.append(name)
            else:
                # Insert new performer (uses COALESCE to preserve existing on conflict)
                try:
                    name = await PerformerRepository.upsert_performer(
                        conn=conn, poster_id=poster_id, performer_data=performer
                    )
                    performer_names.append(name)
                except ValueError as e:
                    logger.warning(f"Skipping invalid performer: {e}")
                    continue

        elif isinstance(performer, str):
            # Simple string name
            name = performer.strip()
            if not name:
                continue

            try:
                name = await PerformerRepository.insert_simple_performer(
                    conn=conn, poster_id=poster_id, name=name
                )
                performer_names.append(name)
            except ValueError as e:
                logger.warning(f"Skipping invalid performer: {e}")
                continue

    return performer_names


@router.post("/api/poster/{poster_id}/replace-image")
async def replace_poster_image(
    poster_id: str,
    file: UploadFile = File(...),  # noqa: B008 - FastAPI pattern for required file upload
    user_email: str = Depends(verify_auth_token),  # noqa: B008
):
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
        # Verify ownership
        can_edit = await db.verify_poster_ownership(poster_id, user_email)
        if not can_edit:
            raise HTTPException(
                status_code=403, detail="You do not have permission to edit this poster"
            )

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
            poster_url = db.get_signed_url(new_file_path)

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
        logger.error(f"Error replacing image: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to replace image: {str(e)}") from e


@router.put("/api/events/{poster_id}/pulse-script")
async def update_pulse_script(
    poster_id: str,
    request: UpdatePulseScriptRequest,
    user_email: str = Depends(verify_auth_token),
):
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
        # Verify ownership
        can_edit = await db.verify_poster_ownership(poster_id, user_email)
        if not can_edit:
            raise HTTPException(
                status_code=403, detail="You do not have permission to edit this poster"
            )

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
        logger.error(f"Error updating Pulse Script: {e}", exc_info=True)
        raise HTTPException(
            status_code=500, detail=f"Failed to update Pulse Script: {str(e)}"
        ) from e


@router.get("/api/spotify/search")
async def search_spotify_artists(query: str, limit: int = 10):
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
        from apps.enrichment.extractors.spotify_extractor import SpotifyExtractor

        if not query or not query.strip():
            raise HTTPException(status_code=400, detail="Query parameter is required")

        # Limit maximum results
        limit = min(limit, 20)

        # Initialize Spotify extractor
        extractor = SpotifyExtractor()

        # Search for artists
        artists = extractor.search_artists(query.strip(), limit=limit)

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

    except ImportError as e:
        logger.error("SpotifyExtractor not available")
        raise HTTPException(status_code=503, detail="Spotify search service not available") from e
    except Exception as e:
        logger.error(f"Error searching Spotify: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to search Spotify: {str(e)}") from e
