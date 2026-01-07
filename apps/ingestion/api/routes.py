"""
Ingestion API Routes

Purpose:
    API endpoints for poster ingestion service.
"""

import asyncio
import contextlib
import json
import logging
import os
import tempfile
import time
from collections.abc import AsyncGenerator
from dataclasses import dataclass
from typing import Any

import aiofiles
from asyncpg import Pool
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from apps.ingestion.api.auth import is_admin_uploader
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
from apps.shared.constants import (
    DRAFT_READY_POSTER_STATUSES,
    DRAFT_STATUS_FAILED,
    DRAFT_STATUS_PROCESSING,
    DRAFT_STATUS_READY,
    MAX_POSTERS_PER_USER,
    SITE_URL,
)
from apps.shared.database import register_pgvector
from apps.shared.error_messages import AuthErrorMessages
from apps.shared.image_validator import ImageValidationError, validate_image_upload
from apps.shared.settings import settings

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
    if not settings.local_mode:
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
    urls_list = None
    if user_provided_urls:
        try:
            urls_list = json.loads(user_provided_urls)
            if not isinstance(urls_list, list):
                raise HTTPException(
                    status_code=400, detail="user_provided_urls must be a JSON array"
                )
        except json.JSONDecodeError as e:
            raise HTTPException(
                status_code=400, detail=f"Invalid JSON in user_provided_urls: {e}"
            ) from e

    try:
        return UploadRequest(
            user_provided_urls=urls_list,
            location_hint=location_hint,
            venue_place_id=venue_place_id,
            extra_context=extra_context,
            ticketing_url=ticketing_url,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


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
    event_url = f"{SITE_URL}/event/{result.poster_id}/" if result.poster_id else None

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


async def _enforce_upload_quota(user_email: str, db_pool: Pool) -> None:
    """Enforce per-user upload quota unless user is an admin."""
    if is_admin_uploader(user_email):
        return

    async with db_pool.acquire() as conn:
        count = await conn.fetchval(
            "SELECT COUNT(*) FROM posters WHERE uploaded_by = $1",
            user_email,
        )

    if count is None:
        count = 0

    if count >= MAX_POSTERS_PER_USER:
        raise HTTPException(status_code=403, detail=AuthErrorMessages.UPLOAD_LIMIT_REACHED)


@router.post("/upload", response_model=UploadResponse)
async def upload_poster(
    file: UploadFile = File(...),  # noqa: B008
    user_provided_urls: str = Form(None),
    location_hint: str = Form(None),
    venue_place_id: str = Form(None),
    extra_context: str = Form(None),
    ticketing_url: str = Form(None),
    draft_id: str | None = Form(None),
    processor: CombinedProcessor = Depends(get_combined_processor),  # noqa: B008
    user_email: str = Depends(verify_upload_token),  # noqa: B008
    db_pool: Pool = Depends(get_db_pool),  # noqa: B008
) -> UploadResponse:
    """
    Upload and process a poster through Stage 1 ingestion pipeline.

    Requires Supabase authentication. Non-admin users are limited to a maximum
    number of uploads; admin allowlist users can upload without limits.

    Stage 1 Pipeline: SSCD Dedupe → QR Decode → Store (no vision)

    - **Authorization**: Bearer <supabase_jwt_token>
    - **file**: Image file (JPEG, PNG) max 20MB
    - **user_provided_urls**: Optional JSON array of website URLs (HTTP/HTTPS, max 2000 chars each)
    - **location_hint**: Optional location hint for venue resolution (max 255 chars)
    - **venue_place_id**: Optional Google Places place ID from autocomplete (max 255 chars)
    - **extra_context**: Optional additional context (max 5000 chars)
    - **ticketing_url**: Optional ticketing URL (HTTP/HTTPS, max 2000 chars)
    - **Returns**: UploadResponse with acceptance status and existing_event_url if duplicate
    """
    logger.info(f"Received upload from {user_email}: {file.filename}")
    await _enforce_upload_quota(user_email, db_pool)

    # Validate image upload (filename sanitization, extension allowlist, content verification)
    try:
        suffix, file_content = await validate_image_upload(file)
    except ImageValidationError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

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
        )
    except HTTPException as e:
        logger.error(f"Metadata validation failed: {e.detail}")
        raise

    try:
        logger.info(f"Creating temp file with suffix={suffix}, content_length={len(file_content)}")
        async with _temp_file_context(suffix, file_content) as temp_file_path:
            # Run Stage 1 pipeline
            start_time = time.time()
            result = await processor.process_image(
                temp_file_path,
                metadata={
                    "user_provided_urls": metadata.user_provided_urls,
                    "location_hint": metadata.location_hint,
                    "venue_place_id": metadata.venue_place_id,
                    "extra_context": metadata.extra_context,
                    "ticketing_url": metadata.ticketing_url,
                    "uploaded_by": user_email,
                },
                image_bytes=file_content,
                published=not is_draft_upload,
            )
            processing_time = time.time() - start_time

            # Poll enrichment if in LOCAL_MODE
            enrichment = EnrichmentResult(
                event_title=result.event_title, venue_name=result.venue_name
            )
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
        version="1.0.0",
        database_connected=db_connected,
    )
