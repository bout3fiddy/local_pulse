"""Stage 1 ingestion pipeline orchestration."""

import asyncio
import hashlib
import logging
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import asyncpg

from local_pulse.ingestion.core.cost_formatter import CostSummaryFormatter
from local_pulse.ingestion.core.duplicate_checker import DuplicateMatch
from local_pulse.ingestion.core.enrichment_trigger import EnrichmentTrigger
from local_pulse.ingestion.core.poster_repository import InsertPosterResult, PosterRepository
from local_pulse.ingestion.core.storage_protocols import StorageBackendProtocol
from local_pulse.ingestion.core.storage_registry import get_storage_backend
from local_pulse.ingestion.core.storage_writer import StorageWriter
from local_pulse.ingestion.core.structured_dedupe_service import StructuredDedupeService
from local_pulse.ingestion.core.types import IngestionMetadata, ProcessingResult
from local_pulse.shared.settings import settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PersistedPoster:
    """Persistence-stage output used by subsequent enrichment stage."""

    stored_path: str
    insert_result: InsertPosterResult

    @property
    def poster_id(self) -> str:
        return self.insert_result.poster_id


class CombinedProcessor:
    """Stage 1 ingestion pipeline orchestrator."""

    def __init__(
        self,
        db_pool: asyncpg.Pool,
        config: Any,
        storage_backend: StorageBackendProtocol | None = None,
        cost_formatter: CostSummaryFormatter | None = None,
        structured_dedupe_service: StructuredDedupeService | None = None,
        storage_writer: StorageWriter | None = None,
        poster_repository: PosterRepository | None = None,
        enrichment_trigger: EnrichmentTrigger | None = None,
    ) -> None:
        self.db_pool = db_pool
        self.config = config

        backend = storage_backend
        if backend is None and storage_writer is not None:
            backend = storage_writer.backend
        if backend is None:
            backend = get_storage_backend()

        self.storage_backend = backend
        self.storage_writer = storage_writer or StorageWriter(backend)
        self.poster_repository = poster_repository or PosterRepository(db_pool, backend)
        self.structured_dedupe_service = structured_dedupe_service or StructuredDedupeService(
            db_pool=db_pool
        )
        self.enrichment_trigger = enrichment_trigger or EnrichmentTrigger(
            db_pool=db_pool,
            cost_formatter=cost_formatter or CostSummaryFormatter(),
            pubsub_timeout=settings.pubsub_timeout_seconds,
        )

        self.stats = {
            "total_processed": 0,
            "accepted": 0,
            "duplicates_found": 0,
        }

        logger.info("Stage 1 processor initialized")
        logger.info("   Structured dedupe threshold: %s", settings.dedup_strong_match_threshold)

    async def process_image(
        self,
        image_path: str,
        metadata: dict[str, Any] | None = None,
        *,
        image_bytes: bytes | None = None,
        published: bool = True,
    ) -> ProcessingResult:
        start_time = time.time()
        ingestion_metadata = self._build_metadata(metadata)

        if not self._validate_image_path(image_path):
            return self._failure_result(
                f"Image file not found: {image_path}",
                start_time,
            )

        try:
            content_bytes = await self._load_content_bytes(
                image_path=image_path,
                image_bytes=image_bytes,
            )

            duplicate_result = await self._run_structured_dedupe_stage(
                ingestion_metadata=ingestion_metadata,
                start_time=start_time,
            )
            if duplicate_result is not None:
                return duplicate_result

            persisted = await self._run_persistence_stage(
                image_path=image_path,
                content_bytes=content_bytes,
                ingestion_metadata=ingestion_metadata,
                start_time=start_time,
                published=published,
            )
            if persisted.insert_result.should_skip_enrichment:
                return await self._handle_hash_duplicate(
                    persisted.poster_id,
                    persisted.insert_result.status,
                    start_time,
                )

            self._record_accepted_upload()
            enrichment_failure = await self._run_enrichment_stage(
                poster_id=persisted.poster_id,
                stored_path=persisted.stored_path,
                start_time=start_time,
            )
            if enrichment_failure is not None:
                return enrichment_failure

            return self._build_success_result(
                poster_id=persisted.poster_id,
                stored_path=persisted.stored_path,
                start_time=start_time,
            )
        except Exception as exc:
            logger.error("Pipeline failed: %s", exc, exc_info=True)
            self.stats["total_processed"] += 1
            return self._failure_result(f"Pipeline error: {exc}", start_time)

    def _build_metadata(self, metadata: dict[str, Any] | None) -> IngestionMetadata:
        if not metadata:
            return IngestionMetadata()
        return IngestionMetadata(
            user_provided_urls=metadata.get("user_provided_urls"),
            location_hint=metadata.get("location_hint"),
            venue_place_id=metadata.get("venue_place_id"),
            extra_context=metadata.get("extra_context"),
            ticketing_url=metadata.get("ticketing_url"),
            event_title=metadata.get("event_title"),
            event_datetime=self._parse_event_datetime(metadata.get("event_datetime")),
            venue_name=metadata.get("venue_name"),
            venue_city=metadata.get("venue_city"),
            uploaded_by=metadata.get("uploaded_by"),
        )

    def _parse_event_datetime(self, value: Any) -> datetime | None:
        if isinstance(value, datetime):
            if value.tzinfo is None:
                return value.replace(tzinfo=timezone.utc)
            return value
        if isinstance(value, str) and value.strip():
            normalized = value.strip().replace("Z", "+00:00")
            try:
                parsed = datetime.fromisoformat(normalized)
            except ValueError:
                logger.warning("Invalid event_datetime supplied for dedupe hint: %s", value)
                return None
            if parsed.tzinfo is None:
                return parsed.replace(tzinfo=timezone.utc)
            return parsed
        return None

    def _validate_image_path(self, image_path: str) -> bool:
        return Path(image_path).exists()

    def _hash_content(self, content_bytes: bytes) -> str:
        return hashlib.sha256(content_bytes).hexdigest()

    async def _load_content_bytes(
        self,
        *,
        image_path: str,
        image_bytes: bytes | None,
    ) -> bytes:
        if image_bytes is not None:
            return image_bytes
        return await self._read_image_bytes(image_path)

    async def _run_structured_dedupe_stage(
        self,
        *,
        ingestion_metadata: IngestionMetadata,
        start_time: float,
    ) -> ProcessingResult | None:
        duplicate = await self.structured_dedupe_service.find_best_match(ingestion_metadata)
        if duplicate is None:
            return None
        return await self._handle_duplicate(duplicate, start_time)

    async def _run_persistence_stage(
        self,
        *,
        image_path: str,
        content_bytes: bytes,
        ingestion_metadata: IngestionMetadata,
        start_time: float,
        published: bool,
    ) -> PersistedPoster:
        content_hash = self._hash_content(content_bytes)
        stored_path = await self.storage_writer.store(image_path, content_hash)
        insert_result = await self.poster_repository.insert_poster(
            stored_path=stored_path,
            content_hash=content_hash,
            qr_url=None,
            metadata=ingestion_metadata,
            processing_time=time.time() - start_time,
            vision_model=self.config.vision_model,
            published=published,
        )
        return PersistedPoster(
            stored_path=stored_path,
            insert_result=insert_result,
        )

    def _record_accepted_upload(self) -> None:
        self.stats["accepted"] += 1
        self.stats["total_processed"] += 1

    async def _run_enrichment_stage(
        self,
        *,
        poster_id: str,
        stored_path: str,
        start_time: float,
    ) -> ProcessingResult | None:
        if await self.enrichment_trigger.trigger(poster_id):
            return None

        await self.poster_repository.mark_failed(
            poster_id,
            "Enrichment failed - poster not processed",
        )
        await self._cleanup_failed_upload(stored_path)
        return self._failure_result("Enrichment failed - poster not saved", start_time)

    def _build_success_result(
        self,
        *,
        poster_id: str,
        stored_path: str,
        start_time: float,
    ) -> ProcessingResult:
        return ProcessingResult(
            accepted=True,
            poster_id=poster_id,
            poster_url=stored_path,
            is_duplicate=False,
            processing_time=time.time() - start_time,
            message="Poster uploaded successfully",
        )

    async def _handle_duplicate(
        self,
        duplicate: DuplicateMatch,
        start_time: float,
    ) -> ProcessingResult:
        poster_url = await self.poster_repository.get_public_url(duplicate.poster_id)
        existing_event_url = f"{settings.site_url}/event/{duplicate.poster_id}/"

        self.stats["duplicates_found"] += 1
        self.stats["total_processed"] += 1

        return ProcessingResult(
            accepted=True,
            poster_id=duplicate.poster_id,
            poster_url=poster_url,
            is_duplicate=True,
            duplicate_similarity=duplicate.similarity,
            existing_event_url=existing_event_url,
            processing_time=time.time() - start_time,
            message=f"Duplicate detected (score: {duplicate.similarity:.1%})",
        )

    async def _handle_hash_duplicate(
        self,
        poster_id: str,
        status: str | None,
        start_time: float,
    ) -> ProcessingResult:
        poster_url = await self.poster_repository.get_public_url(poster_id)
        existing_event_url = f"{settings.site_url}/event/{poster_id}/"

        self.stats["duplicates_found"] += 1
        self.stats["total_processed"] += 1

        return ProcessingResult(
            accepted=True,
            poster_id=poster_id,
            poster_url=poster_url,
            is_duplicate=True,
            existing_event_url=existing_event_url,
            processing_time=time.time() - start_time,
            message=f"Duplicate detected (hash match, status: {status})",
        )

    def _failure_result(self, message: str, start_time: float) -> ProcessingResult:
        return ProcessingResult(
            accepted=False,
            message=message,
            processing_time=time.time() - start_time,
        )

    def get_stats(self) -> dict[str, int]:
        return self.stats.copy()

    async def _read_image_bytes(self, image_path: str) -> bytes:
        import aiofiles

        async with aiofiles.open(image_path, "rb") as file_handle:
            return await file_handle.read()

    async def _cleanup_failed_upload(self, stored_path: str) -> None:
        try:
            await asyncio.to_thread(self.storage_backend.delete_file, stored_path)
        except Exception as exc:
            logger.warning("Failed to delete stored file %s: %s", stored_path, exc)
