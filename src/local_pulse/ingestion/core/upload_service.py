"""Upload orchestration service.

Encapsulates the full upload pipeline: media processing, CombinedProcessor
invocation, poster media persistence, local-mode enrichment polling, and
draft status transitions.

Framework-agnostic: accepts an UploadCommand, returns an UploadResult.
"""

import asyncio
import contextlib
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

from local_pulse.ingestion.api.enrichment_poller import EnrichmentPoller
from local_pulse.ingestion.core.combined_processor import CombinedProcessor
from local_pulse.ingestion.core.database import get_database_pool
from local_pulse.ingestion.core.poster_media_repository import (
    PosterMediaInsert,
    PosterMediaRepository,
)
from local_pulse.ingestion.core.storage_utils import validate_destination_key
from local_pulse.ingestion.core.types import UploadCommand, UploadResult, ValidatedMedia
from local_pulse.ingestion.core.video_processor import (
    VideoProcessingError,
    extract_poster_frame,
    probe_video_metadata,
    transcode_video,
)
from local_pulse.shared.database import register_pgvector
from local_pulse.shared.settings import settings
from local_pulse.shared.status_constants import (
    DRAFT_READY_POSTER_STATUSES,
    DRAFT_STATUS_FAILED,
    DRAFT_STATUS_PROCESSING,
    DRAFT_STATUS_READY,
)

logger = logging.getLogger(__name__)


# =============================================================================
# Internal dataclasses
# =============================================================================


@dataclass
class _EnrichmentOutcome:
    """Result from enrichment polling in LOCAL_MODE."""

    event_title: str | None
    venue_name: str | None


@dataclass(frozen=True)
class _PosterMediaCandidate:
    poster_id: str
    media_type: str
    storage_path: str
    preview_path: str | None
    sort_order: int
    is_primary: bool
    video_metadata: dict[str, Any] | None = None


@dataclass(frozen=True)
class _MediaProcessingOutcome:
    result: Any
    processing_time: float
    poster_media_items: list[PosterMediaInsert]


# =============================================================================
# File-system helpers (pure infrastructure, no business logic)
# =============================================================================


@contextlib.asynccontextmanager
async def _temp_file_context(suffix: str, file_content: bytes) -> AsyncGenerator[str, None]:
    """Context manager for temporary file lifecycle."""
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


# =============================================================================
# Storage / media helpers
# =============================================================================


def _build_media_storage_key(poster_id: str, suffix: str) -> str:
    raw_key = f"{settings.poster_media_prefix}/{poster_id}/{uuid4().hex}{suffix}"
    return validate_destination_key(raw_key)


def _video_dimension(video_metadata: dict[str, Any] | None, key: str) -> Any:
    if not isinstance(video_metadata, dict):
        return None
    return video_metadata.get(key)


def _build_poster_media_insert(candidate: _PosterMediaCandidate) -> PosterMediaInsert:
    video_metadata = candidate.video_metadata if candidate.media_type == "video" else None
    return PosterMediaInsert(
        poster_id=candidate.poster_id,
        media_type=candidate.media_type,
        storage_path=candidate.storage_path,
        preview_path=candidate.preview_path,
        sort_order=candidate.sort_order,
        is_primary=candidate.is_primary,
        width=_video_dimension(video_metadata, "width"),
        height=_video_dimension(video_metadata, "height"),
        duration_seconds=_video_dimension(video_metadata, "duration_seconds"),
    )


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


# =============================================================================
# Media processing pipelines
# =============================================================================


async def _transcode_and_store_video(
    *,
    content: bytes,
    suffix: str,
    poster_id: str,
    sort_order: int,
    is_primary: bool,
    preview_path: str | None,
    storage_backend: Any,
) -> PosterMediaInsert:
    """Shared video pipeline: transcode, extract poster frame, probe metadata, store, and build insert."""
    async with (
        _temp_file_context(suffix, content) as temp_video_path,
        _temp_dir_context() as temp_dir,
    ):
        transcoded_path = await transcode_video(temp_video_path, temp_dir)
        poster_frame_path = await extract_poster_frame(transcoded_path, temp_dir)
        video_metadata = await probe_video_metadata(transcoded_path)

        video_url = await asyncio.to_thread(
            storage_backend.store_file,
            transcoded_path,
            _build_media_storage_key(poster_id, ".mp4"),
        )
        if preview_path is None:
            preview_path = await asyncio.to_thread(
                storage_backend.store_file,
                poster_frame_path,
                _build_media_storage_key(poster_id, ".jpg"),
            )

        return _build_poster_media_insert(
            _PosterMediaCandidate(
                poster_id=poster_id,
                media_type="video",
                storage_path=video_url,
                preview_path=preview_path,
                sort_order=sort_order,
                is_primary=is_primary,
                video_metadata=video_metadata,
            )
        )


async def _process_primary_media(
    *,
    processor: CombinedProcessor,
    primary_media: ValidatedMedia,
    processing_metadata: dict[str, Any],
    published: bool,
    storage_backend: Any,
) -> _MediaProcessingOutcome:
    poster_media_items: list[PosterMediaInsert] = []

    if primary_media.media_type == "video":
        logger.info(
            "Processing primary video upload (size=%s bytes)",
            len(primary_media.content),
        )
        async with (
            _temp_file_context(primary_media.suffix, primary_media.content) as temp_video_path,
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
                published=published,
            )
            processing_time = time.time() - start_time

            if result.accepted and result.poster_id and not result.is_duplicate:
                video_url = await asyncio.to_thread(
                    storage_backend.store_file,
                    transcoded_path,
                    _build_media_storage_key(result.poster_id, ".mp4"),
                )
                poster_media_items.append(
                    _build_poster_media_insert(
                        _PosterMediaCandidate(
                            poster_id=result.poster_id,
                            media_type="video",
                            storage_path=video_url,
                            preview_path=result.poster_url,
                            sort_order=primary_media.sort_order,
                            is_primary=True,
                            video_metadata=video_metadata,
                        )
                    )
                )
    else:
        logger.info(
            "Processing primary image upload (size=%s bytes)",
            len(primary_media.content),
        )
        async with _temp_file_context(
            primary_media.suffix, primary_media.content
        ) as temp_file_path:
            start_time = time.time()
            result = await processor.process_image(
                temp_file_path,
                metadata=processing_metadata,
                image_bytes=primary_media.content,
                published=published,
            )
            processing_time = time.time() - start_time

            if result.accepted and result.poster_id and not result.is_duplicate:
                poster_media_items.append(
                    _build_poster_media_insert(
                        _PosterMediaCandidate(
                            poster_id=result.poster_id,
                            media_type="image",
                            storage_path=result.poster_url,
                            preview_path=None,
                            sort_order=primary_media.sort_order,
                            is_primary=True,
                        )
                    )
                )

    return _MediaProcessingOutcome(
        result=result,
        processing_time=processing_time,
        poster_media_items=poster_media_items,
    )


async def _process_additional_media(
    *,
    result: Any,
    additional_media: list[ValidatedMedia],
    storage_backend: Any,
) -> list[PosterMediaInsert]:
    if not (result.accepted and result.poster_id and not result.is_duplicate and additional_media):
        return []

    poster_media_items: list[PosterMediaInsert] = []
    for media in additional_media:
        if media.media_type == "image":
            stored_path = await _store_media_content(
                media.content,
                suffix=media.suffix,
                poster_id=result.poster_id,
                storage_backend=storage_backend,
            )
            poster_media_items.append(
                _build_poster_media_insert(
                    _PosterMediaCandidate(
                        poster_id=result.poster_id,
                        media_type="image",
                        storage_path=stored_path,
                        preview_path=None,
                        sort_order=media.sort_order,
                        is_primary=False,
                    )
                )
            )
            continue

        poster_media_items.append(
            await _transcode_and_store_video(
                content=media.content,
                suffix=media.suffix,
                poster_id=result.poster_id,
                sort_order=media.sort_order,
                is_primary=False,
                preview_path=None,
                storage_backend=storage_backend,
            )
        )
    return poster_media_items


# =============================================================================
# Draft status helpers
# =============================================================================


def _is_local_mode() -> bool:
    env_value = os.getenv("LOCAL_MODE", "").strip().lower()
    if env_value:
        return env_value in {"1", "true", "yes", "on"}
    return settings.local_mode


async def _poll_enrichment_if_local_mode(
    poster_id: str, event_title: str | None, venue_name: str | None
) -> _EnrichmentOutcome:
    """Poll for enrichment completion in LOCAL_MODE."""
    if not _is_local_mode():
        return _EnrichmentOutcome(event_title=event_title, venue_name=venue_name)

    db_pool = await get_database_pool()
    poller = EnrichmentPoller(db_pool)
    enrichment_result = await poller.wait_for_completion(poster_id)

    if enrichment_result.completed:
        logger.info(
            f"Enrichment completed for {poster_id} (waited {enrichment_result.wait_time:.1f}s)"
        )
        return _EnrichmentOutcome(
            event_title=enrichment_result.event_title,
            venue_name=enrichment_result.venue_name,
        )

    logger.warning(
        "Enrichment timeout for %s after %.1fs",
        poster_id,
        settings.enrichment_timeout_seconds,
    )
    return _EnrichmentOutcome(event_title=event_title, venue_name=venue_name)


async def _mark_draft_status(
    draft_id: str,
    *,
    status: str,
    error_message: str | None,
    metadata: dict[str, Any] | None,
) -> None:
    """Update poster_drafts.status/error_message/metadata for background processing."""
    db_pool = await get_database_pool()
    async with db_pool.acquire() as conn:
        await register_pgvector(conn)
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


async def _is_poster_ready(db_pool: Pool, poster_id: str) -> bool:
    async with db_pool.acquire() as conn:
        status = await conn.fetchval(
            "SELECT status FROM posters WHERE poster_id = $1 LIMIT 1",
            poster_id,
        )
    return status in DRAFT_READY_POSTER_STATUSES


# =============================================================================
# UploadService
# =============================================================================


class UploadService:
    """Application service that orchestrates the full upload pipeline.

    Accepts an UploadCommand, returns an UploadResult.  Framework-agnostic --
    the FastAPI route becomes a thin HTTP adapter that builds the command and
    maps the result to a response model.
    """

    def __init__(
        self,
        processor: CombinedProcessor,
        db_pool: Pool,
    ) -> None:
        self._processor = processor
        self._db_pool = db_pool

    async def execute(self, command: UploadCommand) -> UploadResult:
        """Run the full upload pipeline for the given command."""
        logger.info(f"Received upload from {command.user_email}")

        draft_id = command.draft_id
        is_draft_upload = draft_id is not None

        # Mark draft as processing
        if draft_id:
            await _mark_draft_status(
                draft_id,
                status=DRAFT_STATUS_PROCESSING,
                error_message=None,
                metadata=None,
            )

        try:
            # --- Media processing ---
            storage_backend = self._processor.storage_backend
            primary_outcome = await _process_primary_media(
                processor=self._processor,
                primary_media=command.primary_media,
                processing_metadata=command.processing_metadata,
                published=not is_draft_upload,
                storage_backend=storage_backend,
            )
            additional_items = await _process_additional_media(
                result=primary_outcome.result,
                additional_media=command.additional_media,
                storage_backend=storage_backend,
            )
            all_media_items = [*primary_outcome.poster_media_items, *additional_items]

            # --- Persist poster media rows ---
            if all_media_items:
                poster_media_repo = PosterMediaRepository(self._db_pool)
                await poster_media_repo.insert_media(all_media_items)

            # --- Enrichment polling ---
            result = primary_outcome.result
            enrichment = _EnrichmentOutcome(
                event_title=result.event_title, venue_name=result.venue_name
            )
            if result.accepted and result.poster_id:
                enrichment = await _poll_enrichment_if_local_mode(
                    result.poster_id,
                    result.event_title,
                    result.venue_name,
                )

            # --- Build upload result ---
            event_url = (
                f"{settings.site_url}/event/{result.poster_id}/" if result.poster_id else None
            )
            upload_result = UploadResult(
                success=result.accepted,
                accepted=result.accepted,
                poster_id=result.poster_id,
                poster_url=result.poster_url,
                event_url=event_url,
                existing_event_url=result.existing_event_url,
                event_title=enrichment.event_title,
                venue_name=enrichment.venue_name,
                is_duplicate=result.is_duplicate,
                duplicate_similarity=result.duplicate_similarity,
                processing_time=primary_outcome.processing_time,
                vision_completed=result.vision_completed,
                message=result.message,
            )

            # --- Draft status completion ---
            await self._complete_draft_status(
                draft_id=draft_id,
                result=result,
                processing_time=primary_outcome.processing_time,
                upload_result=upload_result,
                enrichment=enrichment,
            )

            logger.info(
                f"Upload by {command.user_email} complete: "
                f"accepted={result.accepted}, "
                f"duplicate={result.is_duplicate}, "
                f"time={primary_outcome.processing_time:.2f}s"
            )

            return upload_result

        except VideoProcessingError as exc:
            await self._fail_draft(draft_id, "Video processing failed")
            logger.error("Video processing failed: %s", exc)
            raise
        except Exception as exc:
            await self._fail_draft(draft_id, str(exc))
            logger.error(f"Stage 1 pipeline failed: {exc}", exc_info=True)
            raise

    # -----------------------------------------------------------------
    # Draft helpers
    # -----------------------------------------------------------------

    async def _complete_draft_status(
        self,
        *,
        draft_id: str | None,
        result: Any,
        processing_time: float,
        upload_result: UploadResult,
        enrichment: _EnrichmentOutcome,
    ) -> None:
        if not draft_id:
            return

        draft_status = DRAFT_STATUS_FAILED
        if result.accepted:
            draft_status = DRAFT_STATUS_PROCESSING
            if result.poster_id and await _is_poster_ready(self._db_pool, result.poster_id):
                draft_status = DRAFT_STATUS_READY

        await _mark_draft_status(
            draft_id,
            status=draft_status,
            error_message=None if result.accepted else upload_result.message,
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

    async def _fail_draft(self, draft_id: str | None, error_message: str) -> None:
        if not draft_id:
            return
        await _mark_draft_status(
            draft_id,
            status=DRAFT_STATUS_FAILED,
            error_message=error_message,
            metadata=None,
        )
