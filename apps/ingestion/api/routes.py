"""
Ingestion API Routes

Purpose:
    API endpoints for poster ingestion service.
"""

import asyncio
import json
import logging
import os
import tempfile
from dataclasses import dataclass
from typing import Any, Optional

from asyncpg import Pool
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from apps.ingestion.api.dependencies import (
    get_combined_processor,
    get_database_pool,
    get_db_pool,
    verify_upload_token,
)
from apps.ingestion.api.models import (
    HealthResponse,
    UploadRequest,
    UploadResponse,
)
from apps.ingestion.core.combined_processor import CombinedProcessor
from apps.shared.image_validator import ImageValidationError, validate_image_upload

logger = logging.getLogger(__name__)

# Polling configuration (configurable via environment)
ENRICHMENT_POLL_INTERVAL_SECONDS = float(os.getenv("ENRICHMENT_POLL_INTERVAL", "0.5"))
ENRICHMENT_TIMEOUT_SECONDS = float(os.getenv("ENRICHMENT_TIMEOUT", "60.0"))


@dataclass
class EnrichmentResult:
    """Result of waiting for enrichment completion."""

    completed: bool
    event_title: Optional[str] = None
    venue_name: Optional[str] = None
    wait_time: float = 0.0


async def wait_for_enrichment(poster_id: str, db_pool: Pool) -> EnrichmentResult:
    """
    Wait for enrichment to complete in LOCAL_MODE.

    Polls database until poster status becomes 'enriched' or timeout.

    @param poster_id: UUID of poster to wait for
    @param db_pool: Database connection pool
    @return: EnrichmentResult with event details if completed
    """
    waited = 0.0

    async with db_pool.acquire() as conn:
        while waited < ENRICHMENT_TIMEOUT_SECONDS:
            status_row = await conn.fetchrow(
                "SELECT status FROM posters WHERE poster_id = $1", poster_id
            )

            if status_row and status_row["status"] == "enriched":
                event_row = await conn.fetchrow(
                    """
                    SELECT e.title, ven.name as venue_name
                    FROM posters p
                    LEFT JOIN events e ON p.poster_id = e.poster_id
                    LEFT JOIN entities ven ON p.poster_id = ven.poster_id
                        AND ven.entity_type IN ('Venue', 'venue', 'VENUE')
                    WHERE p.poster_id = $1
                    ORDER BY ven.confidence DESC NULLS LAST
                    LIMIT 1
                    """,
                    poster_id,
                )

                return EnrichmentResult(
                    completed=True,
                    event_title=event_row.get("title") if event_row else None,
                    venue_name=event_row.get("venue_name") if event_row else None,
                    wait_time=waited,
                )

            await asyncio.sleep(ENRICHMENT_POLL_INTERVAL_SECONDS)
            waited += ENRICHMENT_POLL_INTERVAL_SECONDS

    return EnrichmentResult(completed=False, wait_time=waited)


router = APIRouter()


def _parse_upload_metadata(
    user_provided_urls: str | None,
    location_hint: str | None,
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
                raise ValueError("user_provided_urls must be a JSON array")
        except json.JSONDecodeError as e:
            raise HTTPException(
                status_code=400, detail=f"Invalid JSON in user_provided_urls: {e}"
            ) from e

    try:
        return UploadRequest(
            user_provided_urls=urls_list,
            location_hint=location_hint,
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
    # Build event URL
    event_url = None
    if result.poster_id:
        site_url = os.getenv("SITE_URL", "https://www.localpulse.nl")
        event_url = f"{site_url}/event/{result.poster_id}/"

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


@router.post("/upload", response_model=UploadResponse)
async def upload_poster(
    file: UploadFile = File(...),  # noqa: B008
    user_provided_urls: str = Form(None),
    location_hint: str = Form(None),
    extra_context: str = Form(None),
    ticketing_url: str = Form(None),
    processor: CombinedProcessor = Depends(get_combined_processor),  # noqa: B008
    user_email: str = Depends(verify_upload_token),  # noqa: B008
):
    """
    Upload and process a poster through Stage 1 ingestion pipeline.

    Requires Supabase authentication - only whitelisted emails can upload.

    Stage 1 Pipeline: SSCD Dedupe → QR Decode → Store (no vision)

    - **Authorization**: Bearer <supabase_jwt_token>
    - **file**: Image file (JPEG, PNG) max 20MB
    - **user_provided_urls**: Optional JSON array of website URLs (HTTP/HTTPS, max 2000 chars each)
    - **location_hint**: Optional location hint for venue resolution (max 255 chars)
    - **extra_context**: Optional additional context (max 5000 chars)
    - **ticketing_url**: Optional ticketing URL (HTTP/HTTPS, max 2000 chars)
    - **Returns**: UploadResponse with acceptance status and existing_event_url if duplicate
    """
    logger.info(f"📥 Received upload from {user_email}: {file.filename}")

    # Validate image upload (filename sanitization, extension allowlist, content verification)
    try:
        suffix, file_content = await validate_image_upload(file)
    except ImageValidationError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    # Parse and validate metadata
    metadata = _parse_upload_metadata(
        user_provided_urls, location_hint, extra_context, ticketing_url
    )

    temp_file_path = None
    try:
        with tempfile.NamedTemporaryFile(
            delete=False, suffix=suffix, dir=tempfile.gettempdir()
        ) as temp_file:
            # Write validated file content
            temp_file.write(file_content)
            temp_file_path = temp_file.name

        logger.info(f"💾 Saved to temp file: {temp_file_path}")

        # Run Stage 1 pipeline
        import time

        start_time = time.time()
        result = await processor.process_image(
            temp_file_path,
            metadata={
                "user_provided_urls": metadata.user_provided_urls,
                "location_hint": metadata.location_hint,
                "extra_context": metadata.extra_context,
                "ticketing_url": metadata.ticketing_url,
                "uploaded_by": user_email,
            },
        )
        processing_time = time.time() - start_time

        # In LOCAL_MODE, wait for enrichment to complete before returning
        event_title = result.event_title
        venue_name = result.venue_name

        if result.accepted and result.poster_id and os.getenv("LOCAL_MODE") == "true":
            db_pool = await get_database_pool()
            enrichment_result = await wait_for_enrichment(result.poster_id, db_pool)

            if enrichment_result.completed:
                event_title = enrichment_result.event_title
                venue_name = enrichment_result.venue_name
                logger.info(
                    f"✅ Enrichment completed for {result.poster_id} "
                    f"(waited {enrichment_result.wait_time:.1f}s)"
                )
            else:
                logger.warning(
                    f"⏱️  Enrichment timeout for {result.poster_id} "
                    f"after {ENRICHMENT_TIMEOUT_SECONDS}s"
                )

        # Build and return response
        response = _build_upload_response(result, processing_time, event_title, venue_name)

        logger.info(
            f"✅ Upload by {user_email} complete: "
            f"accepted={result.accepted}, "
            f"duplicate={result.is_duplicate}, "
            f"time={processing_time:.2f}s"
        )

        return response

    except Exception as e:
        logger.error(f"❌ Stage 1 pipeline failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Pipeline failed: {str(e)}") from e

    finally:
        # Cleanup temp file
        if temp_file_path and os.path.exists(temp_file_path):
            os.remove(temp_file_path)
            logger.debug(f"🗑️  Deleted temp file: {temp_file_path}")


@router.get("/health", response_model=HealthResponse)
async def health_check(db_pool: Pool = Depends(get_db_pool)):  # noqa: B008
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
