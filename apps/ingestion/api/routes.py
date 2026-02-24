"""
Ingestion API Routes

Purpose:
    API endpoints for poster ingestion service.
"""

import asyncio
import contextlib
import hashlib
import json
import logging
import os
import shutil
import tempfile
import time
from collections.abc import AsyncGenerator
from dataclasses import dataclass
from typing import Any
from uuid import uuid4

import aiofiles
from asyncpg import Pool
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from apps.ingestion import __version__
from apps.ingestion.api.dependencies import (
    get_combined_processor,
    get_database_pool,
    get_db_pool,
    verify_upload_token,
)
from apps.ingestion.api.enrichment_poller import EnrichmentPoller
from apps.ingestion.api.models import (
    HealthResponse,
    UploadRequest,
    UploadResponse,
)
from apps.ingestion.core.combined_processor import CombinedProcessor
from apps.ingestion.core.poster_media_repository import (
    PosterMediaInsert,
    PosterMediaRepository,
)
from apps.ingestion.core.storage import validate_destination_key
from apps.ingestion.core.video_processor import (
    VideoProcessingError,
    extract_poster_frame,
    probe_video_metadata,
    transcode_video,
)
from apps.shared.constants import (
    DRAFT_READY_POSTER_STATUSES,
    DRAFT_STATUS_FAILED,
    DRAFT_STATUS_PROCESSING,
    DRAFT_STATUS_READY,
)
from apps.shared.database import register_pgvector
from apps.shared.image_validator import ImageValidationError, validate_image_upload
from apps.shared.settings import settings
from apps.shared.video_validator import VideoValidationError, validate_video_upload

logger = logging.getLogger(__name__)

router = APIRouter()


# =============================================================================
# Data Classes for Intermediate Results
# =============================================================================


@dataclass
class EnrichmentResult:
    """Result from enrichment polling in LOCAL_MODE."""

    event_title: str | None
    venue_name: str | None


@dataclass(frozen=True)
class ValidatedMedia:
    media_type: str
    suffix: str
    content: bytes
    sort_order: int
    is_primary: bool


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
# Helper Functions (SRP Extraction)
# =============================================================================


@contextlib.asynccontextmanager
async def _temp_file_context(suffix: str, file_content: bytes) -> AsyncGenerator[str, None]:
    """
    Context manager for temporary file lifecycle.

    Creates a temp file, yields its path, and ensures cleanup.

    @param suffix: File extension suffix
    @param file_content: Content to write to the temp file
    @yield: Path to the temporary file
    """
    temp_file_path = None
    try:
        fd, temp_file_path = await asyncio.to_thread(
            tempfile.mkstemp, suffix=suffix, dir=tempfile.gettempdir()
        )
        await asyncio.to_thread(os.close, fd)

        async with aiofiles.open(temp_file_path, "wb") as temp_file:
            await temp_file.write(file_content)

        logger.info(f"Saved to temp file: {temp_file_path}")
        yield temp_file_path
    finally:
        if temp_file_path and await asyncio.to_thread(os.path.exists, temp_file_path):
            await asyncio.to_thread(os.remove, temp_file_path)
            logger.debug(f"Deleted temp file: {temp_file_path}")


@contextlib.asynccontextmanager
async def _temp_dir_context() -> AsyncGenerator[str, None]:
    """Context manager for temporary directory lifecycle."""
    temp_dir = await asyncio.to_thread(tempfile.mkdtemp)
    try:
        yield temp_dir
    finally:
        await asyncio.to_thread(shutil.rmtree, temp_dir, ignore_errors=True)
        logger.debug("Deleted temp directory: %s", temp_dir)


def _is_local_mode() -> bool:
    env_value = os.getenv("LOCAL_MODE", "").strip().lower()
    if env_value:
        return env_value in {"1", "true", "yes", "on"}
    return settings.local_mode


async def _poll_enrichment_if_local_mode(
    poster_id: str, event_title: str | None, venue_name: str | None
) -> EnrichmentResult:
    """
    Poll for enrichment completion in LOCAL_MODE.

    In LOCAL_MODE, waits for enrichment to complete before returning.
    In production, returns immediately with original values.

    @param poster_id: ID of the poster to poll for
    @param event_title: Original event title from processing result
    @param venue_name: Original venue name from processing result
    @return: EnrichmentResult with potentially updated title/venue
    """
    if not _is_local_mode():
        return EnrichmentResult(event_title=event_title, venue_name=venue_name)

    db_pool = await get_database_pool()
    poller = EnrichmentPoller(db_pool)
    enrichment_result = await poller.wait_for_completion(poster_id)

    if enrichment_result.completed:
        logger.info(
            f"Enrichment completed for {poster_id} (waited {enrichment_result.wait_time:.1f}s)"
        )
        return EnrichmentResult(
            event_title=enrichment_result.event_title,
            venue_name=enrichment_result.venue_name,
        )

    logger.warning(
        "Enrichment timeout for %s after %.1fs",
        poster_id,
        settings.enrichment_timeout_seconds,
    )
    return EnrichmentResult(event_title=event_title, venue_name=venue_name)


async def _is_poster_ready(db_pool: Pool, poster_id: str) -> bool:
    """
    Check if a poster is ready for event detail retrieval.

    @param db_pool: Database pool
    @param poster_id: Poster UUID
    @return: True if poster status is in DRAFT_READY_POSTER_STATUSES
    """
    async with db_pool.acquire() as conn:
        status = await conn.fetchval(
            "SELECT status FROM posters WHERE poster_id = $1 LIMIT 1",
            poster_id,
        )
    return status in DRAFT_READY_POSTER_STATUSES


async def _mark_draft_status(
    draft_id: str,
    *,
    status: str,
    error_message: str | None,
    metadata: dict[str, Any] | None,
) -> None:
    """
    Update poster_drafts.status/error_message/metadata for background processing.
    """
    db_pool = await get_database_pool()
    async with db_pool.acquire() as conn:
        await register_pgvector(conn)  # ensure extensions loaded; safe no-op
        await conn.execute(
            """
            UPDATE poster_drafts
            SET status = $1,
                error_message = $2,
                metadata = COALESCE($3::jsonb, metadata),
                updated_at = NOW()
            WHERE id = $4
            """,
            status,
            error_message,
            json.dumps(metadata) if metadata is not None else None,
            draft_id,
        )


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
    """
    Parse and validate upload metadata from form fields.

    @param user_provided_urls: JSON string of URLs or None
    @param location_hint: Location hint string or None
    @param extra_context: Extra context string or None
    @param ticketing_url: Ticketing URL string or None
    @return: Validated UploadRequest
    @raises HTTPException: If JSON parsing or validation fails
    """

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


def _hash_content(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def _build_media_storage_key(poster_id: str, suffix: str) -> str:
    raw_key = f"{settings.poster_media_prefix}/{poster_id}/{uuid4().hex}{suffix}"
    return validate_destination_key(raw_key)


async def _store_media_content(
    content: bytes,
    *,
    suffix: str,
    poster_id: str,
    storage_backend: Any,
) -> str:
    async with _temp_file_context(suffix, content) as temp_path:
        destination_key = _build_media_storage_key(poster_id, suffix)
        return await asyncio.to_thread(
            storage_backend.store_file,
            temp_path,
            destination_key,
        )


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


def _build_upload_response(
    result: Any,  # ProcessingResult from CombinedProcessor
    processing_time: float,
    event_title: str | None,
    venue_name: str | None,
) -> UploadResponse:
    """
    Build the upload response from processing result.

    @param result: Processing result from CombinedProcessor
    @param processing_time: Time taken to process the image
    @param event_title: Event title (may be updated from enrichment)
    @param venue_name: Venue name (may be updated from enrichment)
    @return: UploadResponse with all fields populated
    """
    event_url = f"{settings.site_url}/event/{result.poster_id}/" if result.poster_id else None

    return UploadResponse(
        success=result.accepted,
        accepted=result.accepted,
        poster_id=result.poster_id,
        poster_url=result.poster_url,
        event_url=event_url,
        existing_event_url=result.existing_event_url,
        event_title=event_title,
        venue_name=venue_name,
        is_duplicate=result.is_duplicate,
        duplicate_similarity=result.duplicate_similarity,
        processing_time=processing_time,
        vision_completed=result.vision_completed,
        message=result.message,
    )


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
    processor: CombinedProcessor = Depends(get_combined_processor),  # noqa: B008
    user_email: str = Depends(verify_upload_token),  # noqa: B008
    db_pool: Pool = Depends(get_db_pool),  # noqa: B008
) -> UploadResponse:
    """
    Upload and process a poster through Stage 1 ingestion pipeline.

    Requires Supabase authentication.

    Stage 1 Pipeline: structured dedupe (when hints exist) → store → enrichment trigger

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

    primary_media_type = _normalize_media_type(
        primary_media_type,
        fallback=_infer_media_type(file),
    )
    primary_sort = primary_sort_order if primary_sort_order is not None else 0
    if primary_sort < 0:
        raise HTTPException(status_code=400, detail="primary_sort_order must be >= 0")

    additional_files = media_files or []
    media_types_list = _parse_json_list(media_types, field_name="media_types")
    media_order_list = _parse_json_list(media_order, field_name="media_order")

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

    total_files = 1 + len(additional_payload)
    if total_files > settings.max_poster_media_files:
        raise HTTPException(status_code=400, detail="Too many media files uploaded")

    video_count = (1 if primary_media_type == "video" else 0) + sum(
        1 for _, media_type, _ in additional_payload if media_type == "video"
    )
    if video_count > settings.max_poster_video_files:
        raise HTTPException(status_code=400, detail="Too many video files uploaded")

    primary_suffix, primary_content = await _validate_media_upload(
        file,
        media_type=primary_media_type,
    )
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

    if draft_id:
        await _mark_draft_status(
            draft_id,
            status=DRAFT_STATUS_PROCESSING,
            error_message=None,
            metadata=None,
        )
    # Draft uploads should not be publicly visible until user publishes
    is_draft_upload = draft_id is not None

    # Parse and validate metadata
    try:
        metadata = _parse_upload_metadata(
            user_provided_urls,
            location_hint,
            venue_place_id,
            extra_context,
            ticketing_url,
            event_title,
            event_datetime,
            venue_name,
            venue_city,
        )
    except HTTPException as e:
        logger.error(f"Metadata validation failed: {e.detail}")
        raise

    processing_metadata = _build_processing_metadata(metadata, user_email=user_email)

    try:
        poster_media_repo = PosterMediaRepository(db_pool)
        storage_backend = processor.storage_backend

        poster_media_items: list[PosterMediaInsert] = []
        video_metadata: dict[str, Any] | None = None
        video_url: str | None = None

        if primary_media_type == "video":
            logger.info(
                "Processing primary video upload (size=%s bytes)",
                len(primary_content),
            )
            async with (
                _temp_file_context(primary_suffix, primary_content) as temp_video_path,
                _temp_dir_context() as temp_dir,
            ):
                transcoded_path = await transcode_video(temp_video_path, temp_dir)
                poster_frame_path = await extract_poster_frame(transcoded_path, temp_dir)
                video_metadata = await probe_video_metadata(transcoded_path)

                async with aiofiles.open(poster_frame_path, "rb") as poster_file:
                    poster_bytes = await poster_file.read()

                start_time = time.time()
                result = await processor.process_image(
                    poster_frame_path,
                    metadata=processing_metadata,
                    image_bytes=poster_bytes,
                    published=not is_draft_upload,
                )
                processing_time = time.time() - start_time

                if result.accepted and result.poster_id and not result.is_duplicate:
                    video_url = await asyncio.to_thread(
                        storage_backend.store_file,
                        transcoded_path,
                        _build_media_storage_key(result.poster_id, ".mp4"),
                    )
                    poster_media_items.append(
                        PosterMediaInsert(
                            poster_id=result.poster_id,
                            media_type="video",
                            storage_path=video_url,
                            preview_path=result.poster_url,
                            sort_order=primary_sort,
                            is_primary=True,
                            width=video_metadata.get("width")
                            if isinstance(video_metadata, dict)
                            else None,
                            height=video_metadata.get("height")
                            if isinstance(video_metadata, dict)
                            else None,
                            duration_seconds=video_metadata.get("duration_seconds")
                            if isinstance(video_metadata, dict)
                            else None,
                        )
                    )
        else:
            logger.info(
                "Processing primary image upload (size=%s bytes)",
                len(primary_content),
            )
            async with _temp_file_context(primary_suffix, primary_content) as temp_file_path:
                start_time = time.time()
                result = await processor.process_image(
                    temp_file_path,
                    metadata=processing_metadata,
                    image_bytes=primary_content,
                    published=not is_draft_upload,
                )
                processing_time = time.time() - start_time

                if result.accepted and result.poster_id and not result.is_duplicate:
                    poster_media_items.append(
                        PosterMediaInsert(
                            poster_id=result.poster_id,
                            media_type="image",
                            storage_path=result.poster_url,
                            preview_path=None,
                            sort_order=primary_sort,
                            is_primary=True,
                            width=None,
                            height=None,
                            duration_seconds=None,
                        )
                    )

        if (
            result.accepted
            and result.poster_id
            and not result.is_duplicate
            and validated_additional
        ):
            for media in validated_additional:
                if media.media_type == "image":
                    stored_path = await _store_media_content(
                        media.content,
                        suffix=media.suffix,
                        poster_id=result.poster_id,
                        storage_backend=storage_backend,
                    )
                    poster_media_items.append(
                        PosterMediaInsert(
                            poster_id=result.poster_id,
                            media_type="image",
                            storage_path=stored_path,
                            preview_path=None,
                            sort_order=media.sort_order,
                            is_primary=False,
                            width=None,
                            height=None,
                            duration_seconds=None,
                        )
                    )
                else:
                    async with (
                        _temp_file_context(media.suffix, media.content) as temp_video_path,
                        _temp_dir_context() as temp_dir,
                    ):
                        transcoded_path = await transcode_video(temp_video_path, temp_dir)
                        poster_frame_path = await extract_poster_frame(transcoded_path, temp_dir)
                        metadata_payload = await probe_video_metadata(transcoded_path)
                        video_url = await asyncio.to_thread(
                            storage_backend.store_file,
                            transcoded_path,
                            _build_media_storage_key(result.poster_id, ".mp4"),
                        )
                        preview_url = await asyncio.to_thread(
                            storage_backend.store_file,
                            poster_frame_path,
                            _build_media_storage_key(result.poster_id, ".jpg"),
                        )
                        poster_media_items.append(
                            PosterMediaInsert(
                                poster_id=result.poster_id,
                                media_type="video",
                                storage_path=video_url,
                                preview_path=preview_url,
                                sort_order=media.sort_order,
                                is_primary=False,
                                width=metadata_payload.get("width")
                                if isinstance(metadata_payload, dict)
                                else None,
                                height=metadata_payload.get("height")
                                if isinstance(metadata_payload, dict)
                                else None,
                                duration_seconds=metadata_payload.get("duration_seconds")
                                if isinstance(metadata_payload, dict)
                                else None,
                            )
                        )

        if poster_media_items:
            await poster_media_repo.insert_media(poster_media_items)

        # Poll enrichment if in LOCAL_MODE
        enrichment = EnrichmentResult(event_title=result.event_title, venue_name=result.venue_name)
        if result.accepted and result.poster_id:
            enrichment = await _poll_enrichment_if_local_mode(
                result.poster_id, result.event_title, result.venue_name
            )

        # Build and return response
        response = _build_upload_response(
            result, processing_time, enrichment.event_title, enrichment.venue_name
        )

        if draft_id:
            draft_status = DRAFT_STATUS_FAILED
            if result.accepted:
                draft_status = DRAFT_STATUS_PROCESSING
                if result.poster_id and await _is_poster_ready(db_pool, result.poster_id):
                    draft_status = DRAFT_STATUS_READY

            await _mark_draft_status(
                draft_id,
                status=draft_status,
                error_message=None if result.accepted else response.message,
                metadata={
                    "poster_id": result.poster_id,
                    "poster_url": result.poster_url,
                    "event_title": enrichment.event_title,
                    "venue_name": enrichment.venue_name,
                    "existing_event_url": result.existing_event_url,
                    "duplicate_similarity": result.duplicate_similarity,
                    "processing_time": processing_time,
                },
            )

        logger.info(
            f"Upload by {user_email} complete: "
            f"accepted={result.accepted}, "
            f"duplicate={result.is_duplicate}, "
            f"time={processing_time:.2f}s"
        )

        return response

    except HTTPException as he:
        if draft_id:
            await _mark_draft_status(
                draft_id, status="failed", error_message=he.detail, metadata=None
            )
        logger.error(f"HTTP {he.status_code} error: {he.detail}")
        raise
    except VideoProcessingError as exc:
        if draft_id:
            await _mark_draft_status(
                draft_id, status="failed", error_message="Video processing failed", metadata=None
            )
        logger.error("Video processing failed: %s", exc)
        raise HTTPException(status_code=500, detail="Video processing failed") from exc
    except Exception as e:
        if draft_id:
            await _mark_draft_status(draft_id, status="failed", error_message=str(e), metadata=None)
        logger.error(f"Stage 1 pipeline failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Pipeline failed: {str(e)}") from e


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
