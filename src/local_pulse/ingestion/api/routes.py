"""
Ingestion API Routes

Purpose:
    API endpoints for poster ingestion service.
    Thin HTTP adapter: parses requests, delegates to UploadService, maps results.
"""

import json
import logging
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from asyncpg import Pool
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from local_pulse.ingestion import __version__
from local_pulse.ingestion.api.auth import authenticate_token, verify_upload_token
from local_pulse.ingestion.api.requests import UploadRequest
from local_pulse.ingestion.api.responses import (
    HealthResponse,
    RunStatusResponse,
    TokenVerificationResponse,
    UploadResponse,
)
from local_pulse.ingestion.api.state import get_db_pool, get_upload_service
from local_pulse.ingestion.core.types import UploadCommand, UploadResult, ValidatedMedia
from local_pulse.ingestion.core.upload_service import UploadService
from local_pulse.ingestion.core.video_processor import VideoProcessingError
from local_pulse.shared.image_validator import ImageValidationError, validate_image_upload
from local_pulse.shared.settings import settings
from local_pulse.shared.video_validator import VideoValidationError, validate_video_upload

logger = logging.getLogger(__name__)

router = APIRouter()


# =============================================================================
# Data Classes for Request Parsing
# =============================================================================


@dataclass(frozen=True)
class UploadMetadataInput:
    user_provided_urls: Any
    location_hint: Any
    venue_place_id: Any
    extra_context: Any
    ticketing_url: Any
    event_title: Any
    event_datetime: Any
    venue_name: Any
    venue_city: Any


@dataclass(frozen=True)
class UploadMediaInput:
    primary_file: UploadFile
    primary_media_type: str | None
    primary_sort_order: int | None
    additional_files: list[UploadFile] | None
    media_types: str | None
    media_order: str | None


class UploadMetadataParser:
    """Typed parser for upload metadata form fields."""

    def __init__(self, raw: UploadMetadataInput) -> None:
        self._raw = raw

    def parse(self) -> UploadRequest:
        try:
            return UploadRequest(
                user_provided_urls=self._parse_urls(self._raw.user_provided_urls),
                location_hint=self._optional_text(self._raw.location_hint),
                venue_place_id=self._optional_text(self._raw.venue_place_id),
                extra_context=self._optional_text(self._raw.extra_context),
                ticketing_url=self._optional_text(self._raw.ticketing_url),
                event_title=self._optional_text(self._raw.event_title),
                event_datetime=self._optional_text(self._raw.event_datetime),
                venue_name=self._optional_text(self._raw.venue_name),
                venue_city=self._optional_text(self._raw.venue_city),
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    def _parse_urls(self, value: Any) -> list[Any] | None:
        raw_urls = self._unwrap_form_default(value)
        if isinstance(raw_urls, list):
            return raw_urls
        if not raw_urls:
            return None
        try:
            parsed_urls = json.loads(str(raw_urls))
        except json.JSONDecodeError as exc:
            raise HTTPException(
                status_code=400, detail=f"Invalid JSON in user_provided_urls: {exc}"
            ) from exc
        if not isinstance(parsed_urls, list):
            raise HTTPException(status_code=400, detail="user_provided_urls must be a JSON array")
        return parsed_urls

    def _optional_text(self, value: Any) -> str | None:
        normalized = self._unwrap_form_default(value)
        if normalized is None:
            return None
        if isinstance(normalized, str):
            return normalized
        return str(normalized)

    @staticmethod
    def _unwrap_form_default(value: Any) -> Any:
        if value is None:
            return None
        if value.__class__.__name__ == "Form" and hasattr(value, "default"):
            return value.default
        return value


# =============================================================================
# Request Parsing Helpers
# =============================================================================


def _parse_upload_metadata(
    user_provided_urls: str | None,
    location_hint: str | None,
    venue_place_id: str | None,
    extra_context: str | None,
    ticketing_url: str | None,
    event_title: str | None = None,
    event_datetime: str | None = None,
    venue_name: str | None = None,
    venue_city: str | None = None,
) -> UploadRequest:
    """Parse and validate upload metadata from form fields."""
    parser = UploadMetadataParser(
        UploadMetadataInput(
            user_provided_urls=user_provided_urls,
            location_hint=location_hint,
            venue_place_id=venue_place_id,
            extra_context=extra_context,
            ticketing_url=ticketing_url,
            event_title=event_title,
            event_datetime=event_datetime,
            venue_name=venue_name,
            venue_city=venue_city,
        )
    )
    return parser.parse()


def _parse_json_list(raw_value: str | None, *, field_name: str) -> list[Any] | None:
    if raw_value is None:
        return None
    try:
        parsed = json.loads(raw_value)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid JSON in {field_name}: {exc}") from exc
    if not isinstance(parsed, list):
        raise HTTPException(status_code=400, detail=f"{field_name} must be a JSON array")
    return parsed


def _normalize_media_type(value: str | None, *, fallback: str) -> str:
    if value is None:
        return fallback
    if value not in {"image", "video"}:
        raise HTTPException(status_code=400, detail="Invalid media type")
    return value


def _infer_media_type(file: UploadFile) -> str:
    content_type = (file.content_type or "").lower()
    if content_type.startswith("video/"):
        return "video"
    if content_type.startswith("image/"):
        return "image"
    filename = (file.filename or "").lower()
    if filename.endswith(".mp4"):
        return "video"
    return "image"


def _build_processing_metadata(
    metadata: UploadRequest,
    *,
    user_email: str,
) -> dict[str, Any]:
    return {
        "user_provided_urls": metadata.user_provided_urls,
        "location_hint": metadata.location_hint,
        "venue_place_id": metadata.venue_place_id,
        "extra_context": metadata.extra_context,
        "ticketing_url": metadata.ticketing_url,
        "event_title": metadata.event_title,
        "event_datetime": metadata.event_datetime,
        "venue_name": metadata.venue_name,
        "venue_city": metadata.venue_city,
        "uploaded_by": user_email,
    }


def _build_additional_media_payload(
    media_input: UploadMediaInput,
) -> list[tuple[UploadFile, str, int]]:
    additional_files = media_input.additional_files or []
    media_types_list = _parse_json_list(media_input.media_types, field_name="media_types")
    media_order_list = _parse_json_list(media_input.media_order, field_name="media_order")

    if media_types_list and len(media_types_list) != len(additional_files):
        raise HTTPException(status_code=400, detail="media_types length mismatch")
    if media_order_list and len(media_order_list) != len(additional_files):
        raise HTTPException(status_code=400, detail="media_order length mismatch")

    additional_payload: list[tuple[UploadFile, str, int]] = []
    for index, media_file in enumerate(additional_files):
        inferred_type = _infer_media_type(media_file)
        media_type = _normalize_media_type(
            media_types_list[index] if media_types_list else None,
            fallback=inferred_type,
        )
        sort_value = index + 1
        if media_order_list:
            try:
                sort_value = int(media_order_list[index])
            except (TypeError, ValueError) as exc:
                raise HTTPException(status_code=400, detail="Invalid media_order value") from exc
        if sort_value < 0:
            raise HTTPException(status_code=400, detail="media_order values must be >= 0")
        additional_payload.append((media_file, media_type, sort_value))
    return additional_payload


async def _validate_media_upload(
    file: UploadFile,
    *,
    media_type: str,
) -> tuple[str, bytes]:
    try:
        if media_type == "video":
            return await validate_video_upload(file)
        return await validate_image_upload(file)
    except (ImageValidationError, VideoValidationError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


async def _build_upload_command(
    *,
    media_input: UploadMediaInput,
    metadata_input: UploadMetadataInput,
    draft_id: str | None,
    user_email: str,
) -> UploadCommand:
    """Parse and validate HTTP inputs into an UploadCommand for the service."""
    primary_media_type = _normalize_media_type(
        media_input.primary_media_type,
        fallback=_infer_media_type(media_input.primary_file),
    )
    primary_sort = (
        media_input.primary_sort_order if media_input.primary_sort_order is not None else 0
    )
    if primary_sort < 0:
        raise HTTPException(status_code=400, detail="primary_sort_order must be >= 0")

    additional_payload = _build_additional_media_payload(media_input)

    total_files = 1 + len(additional_payload)
    if total_files > settings.max_poster_media_files:
        raise HTTPException(status_code=400, detail="Too many media files uploaded")

    video_count = (1 if primary_media_type == "video" else 0) + sum(
        1 for _, media_type, _ in additional_payload if media_type == "video"
    )
    if video_count > settings.max_poster_video_files:
        raise HTTPException(status_code=400, detail="Too many video files uploaded")

    # Validate and read primary media
    primary_suffix, primary_content = await _validate_media_upload(
        media_input.primary_file,
        media_type=primary_media_type,
    )
    primary_media = ValidatedMedia(
        media_type=primary_media_type,
        suffix=primary_suffix,
        content=primary_content,
        sort_order=primary_sort,
        is_primary=True,
    )

    # Validate and read additional media
    validated_additional: list[ValidatedMedia] = []
    for media_file, media_type, sort_order in additional_payload:
        suffix, content = await _validate_media_upload(
            media_file,
            media_type=media_type,
        )
        validated_additional.append(
            ValidatedMedia(
                media_type=media_type,
                suffix=suffix,
                content=content,
                sort_order=sort_order,
                is_primary=False,
            )
        )

    # Parse metadata
    try:
        metadata = _parse_upload_metadata(
            metadata_input.user_provided_urls,
            metadata_input.location_hint,
            metadata_input.venue_place_id,
            metadata_input.extra_context,
            metadata_input.ticketing_url,
            metadata_input.event_title,
            metadata_input.event_datetime,
            metadata_input.venue_name,
            metadata_input.venue_city,
        )
    except HTTPException as e:
        logger.error(f"Metadata validation failed: {e.detail}")
        raise

    processing_metadata = _build_processing_metadata(metadata, user_email=user_email)

    return UploadCommand(
        primary_media=primary_media,
        additional_media=validated_additional,
        processing_metadata=processing_metadata,
        draft_id=draft_id,
        user_email=user_email,
    )


def _upload_result_to_response(result: UploadResult) -> UploadResponse:
    """Map a framework-agnostic UploadResult to an HTTP UploadResponse."""
    return UploadResponse(
        success=result.success,
        accepted=result.accepted,
        run_id=result.poster_id,
        poster_id=result.poster_id,
        poster_url=result.poster_url,
        event_url=result.event_url,
        existing_event_url=result.existing_event_url,
        event_title=result.event_title,
        venue_name=result.venue_name,
        is_duplicate=result.is_duplicate,
        duplicate_similarity=result.duplicate_similarity,
        processing_time=result.processing_time,
        vision_completed=result.vision_completed,
        message=result.message,
    )


def _build_run_status_response(row: dict[str, Any], run_id: str) -> RunStatusResponse:
    status = str(row["status"])
    is_ready = status in ("enriched", "compiled")
    is_processing = status == "pending_enrichment"
    is_rejected = row["is_safe"] is False
    is_failed = status == "failed"
    published = True if row["published"] is None else bool(row["published"])
    event_url = f"{settings.site_url.rstrip('/')}/event/{run_id}/" if is_ready else None

    return RunStatusResponse(
        run_id=run_id,
        poster_id=run_id,
        status=status,
        is_ready=is_ready,
        is_processing=is_processing,
        is_rejected=is_rejected,
        rejection_reason=row["rejection_reason"] if is_rejected else None,
        is_failed=is_failed,
        failed_reason=row["failed_reason"] if is_failed else None,
        title=row["title"],
        published=published,
        event_url=event_url,
        terminal=is_ready or is_rejected or is_failed,
    )


# =============================================================================
# Route Handlers
# =============================================================================


@router.get("/token/verify", response_model=TokenVerificationResponse)
async def verify_cli_token(
    user_email: str = Depends(authenticate_token),  # noqa: B008
) -> TokenVerificationResponse:
    """Validate the bearer token without enforcing the upload allowlist."""

    return TokenVerificationResponse(email=user_email)


@router.post("/upload", response_model=UploadResponse)
async def upload_poster(
    file: UploadFile = File(...),  # noqa: B008
    user_provided_urls: str = Form(None),
    location_hint: str = Form(None),
    venue_place_id: str = Form(None),
    extra_context: str = Form(None),
    ticketing_url: str = Form(None),
    event_title: str | None = Form(None),
    event_datetime: str | None = Form(None),
    venue_name: str | None = Form(None),
    venue_city: str | None = Form(None),
    draft_id: str | None = Form(None),
    primary_media_type: str | None = Form(None),
    primary_sort_order: int | None = Form(None),
    media_files: list[UploadFile] | None = File(None),  # noqa: B008
    media_types: str | None = Form(None),
    media_order: str | None = Form(None),
    service: UploadService = Depends(get_upload_service),  # noqa: B008
    user_email: str = Depends(verify_upload_token),  # noqa: B008
) -> UploadResponse:
    """
    Upload and process a poster through Stage 1 ingestion pipeline.

    Requires Supabase authentication.

    Stage 1 Pipeline: structured dedupe (when hints exist) -> store -> enrichment trigger

    - **Authorization**: Bearer <supabase_jwt_token>
    - **file**: Primary media file (JPEG, PNG, WebP, or MP4)
    - **primary_media_type**: Optional "image" or "video" to disambiguate primary media
    - **primary_sort_order**: Optional sort order index for primary media
    - **media_files**: Optional additional media files (max 2)
    - **media_types**: Optional JSON array of media types for additional files
    - **media_order**: Optional JSON array of sort orders for additional files
    - **user_provided_urls**: Optional JSON array of website URLs (HTTP/HTTPS, max 2000 chars each)
    - **location_hint**: Optional location hint for venue resolution (max 255 chars)
    - **venue_place_id**: Optional Google Places place ID from autocomplete (max 255 chars)
    - **extra_context**: Optional additional context (max 20000 chars)
    - **ticketing_url**: Optional ticketing URL (HTTP/HTTPS, max 2000 chars)
    - **Returns**: UploadResponse with acceptance status and existing_event_url if duplicate
    """
    logger.info(f"Received upload from {user_email}: {file.filename}")

    # --- Parse HTTP request into typed command ---
    media_input = UploadMediaInput(
        primary_file=file,
        primary_media_type=primary_media_type,
        primary_sort_order=primary_sort_order,
        additional_files=media_files,
        media_types=media_types,
        media_order=media_order,
    )
    metadata_input = UploadMetadataInput(
        user_provided_urls=user_provided_urls,
        location_hint=location_hint,
        venue_place_id=venue_place_id,
        extra_context=extra_context,
        ticketing_url=ticketing_url,
        event_title=event_title,
        event_datetime=event_datetime,
        venue_name=venue_name,
        venue_city=venue_city,
    )

    command = await _build_upload_command(
        media_input=media_input,
        metadata_input=metadata_input,
        draft_id=draft_id,
        user_email=user_email,
    )

    # --- Delegate to service, translate errors to HTTP ---
    try:
        result = await service.execute(command)
        return _upload_result_to_response(result)
    except HTTPException:
        raise
    except VideoProcessingError as exc:
        raise HTTPException(status_code=500, detail="Video processing failed") from exc
    except Exception as e:
        logger.exception("Upload pipeline failed")
        raise HTTPException(status_code=500, detail="Pipeline failed") from e


@router.get("/runs/{run_id}/status", response_model=RunStatusResponse)
async def get_run_status(
    run_id: UUID,
    db_pool: Pool = Depends(get_db_pool),  # noqa: B008
    user_email: str = Depends(verify_upload_token),  # noqa: B008
) -> RunStatusResponse:
    """Return CLI polling status for a previously accepted upload."""

    normalized_run_id = str(run_id)

    try:
        async with db_pool.acquire() as conn:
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
                normalized_run_id,
            )
    except Exception as exc:
        logger.error("Error fetching CLI run status: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to fetch run status") from exc

    if not row:
        raise HTTPException(status_code=404, detail="Ingest run not found")

    owner_email = str(row["uploaded_by"] or "").strip().lower()
    if owner_email != user_email.strip().lower():
        raise HTTPException(status_code=403, detail="Not authorized to view this ingest run")

    return _build_run_status_response(dict(row), normalized_run_id)


@router.get("/health", response_model=HealthResponse)
async def health_check(db_pool: Pool = Depends(get_db_pool)) -> HealthResponse:  # noqa: B008
    """
    Health check endpoint.

    Verifies:
    - API is running
    - Database is connected
    """
    # Check database connection
    try:
        async with db_pool.acquire() as conn:
            await conn.fetchval("SELECT 1")
        db_connected = True
    except Exception as e:
        logger.error(f"Database health check failed: {e}")
        db_connected = False

    return HealthResponse(
        status="healthy" if db_connected else "degraded",
        version=__version__,
        database_connected=db_connected,
    )
