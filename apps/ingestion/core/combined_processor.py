"""Stage 1 ingestion pipeline orchestration."""

from __future__ import annotations

import hashlib
import logging
import os
import time
from pathlib import Path
from typing import Any

import asyncpg

from apps.ingestion.core.cost_formatter import CostSummaryFormatter
from apps.ingestion.core.duplicate_checker import DuplicateChecker, DuplicateMatch
from apps.ingestion.core.embedding_service import EmbeddingService, EmbeddingServiceConfig
from apps.ingestion.core.enrichment_trigger import EnrichmentTrigger
from apps.ingestion.core.poster_repository import PosterRepository
from apps.ingestion.core.storage import StorageBackendProtocol, get_storage_backend
from apps.ingestion.core.storage_writer import StorageWriter
from apps.ingestion.core.types import IngestionMetadata, ProcessingResult
from apps.ingestion.extractors.qr_decoder import decode_qr_code
from apps.shared.constants import SITE_URL

logger = logging.getLogger(__name__)

MODEL_SERVICE_TIMEOUT = float(os.getenv("MODEL_SERVICE_TIMEOUT", "60.0"))
PUBSUB_TIMEOUT = float(os.getenv("PUBSUB_TIMEOUT", "2.0"))


class QRCodeDecoder:
    """Decode QR codes using the model service."""

    def __init__(self, model_service_url: str | None) -> None:
        self._model_service_url = model_service_url

    async def decode(self, image_path: str) -> str | None:
        return await decode_qr_code(image_path, self._model_service_url)


class CombinedProcessor:
    """Stage 1 ingestion pipeline orchestrator."""

    def __init__(
        self,
        db_pool: asyncpg.Pool,
        config: Any,
        storage_backend: StorageBackendProtocol | None = None,
        cost_formatter: CostSummaryFormatter | None = None,
        embedding_service: EmbeddingService | None = None,
        duplicate_checker: DuplicateChecker | None = None,
        storage_writer: StorageWriter | None = None,
        poster_repository: PosterRepository | None = None,
        enrichment_trigger: EnrichmentTrigger | None = None,
        qr_decoder: QRCodeDecoder | None = None,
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

        self.model_service_url = os.getenv("MODEL_SERVICE_URL", "")
        self.embedding_service = embedding_service or EmbeddingService(
            EmbeddingServiceConfig(
                base_url=self.model_service_url,
                timeout_seconds=MODEL_SERVICE_TIMEOUT,
            )
        )
        self.duplicate_checker = duplicate_checker or DuplicateChecker()
        self.qr_decoder = qr_decoder or QRCodeDecoder(self.model_service_url)
        self.enrichment_trigger = enrichment_trigger or EnrichmentTrigger(
            db_pool=db_pool,
            cost_formatter=cost_formatter or CostSummaryFormatter(),
            pubsub_timeout=PUBSUB_TIMEOUT,
        )

        self.stats = {
            "total_processed": 0,
            "accepted": 0,
            "duplicates_found": 0,
            "qr_detected": 0,
        }

        logger.info("Stage 1 processor initialized")
        logger.info("   Model Service: %s", self.model_service_url or "NOT CONFIGURED")
        logger.info("   Similarity threshold: %s", config.similarity_threshold)

    async def process_image(
        self,
        image_path: str,
        metadata: dict[str, Any] | None = None,
    ) -> ProcessingResult:
        start_time = time.time()
        ingestion_metadata = self._build_metadata(metadata)

        if not self._validate_image_path(image_path):
            return self._failure_result(
                f"Image file not found: {image_path}",
                start_time,
            )

        try:
            model_result = await self.embedding_service.fetch_embedding(image_path)
            if model_result is None:
                return self._failure_result("Model service unavailable", start_time)

            duplicate = self._resolve_duplicate(model_result.similar_posters)
            if duplicate:
                return await self._handle_duplicate(duplicate, start_time)

            embedding_hash = self._hash_embedding(model_result.embedding)
            stored_path = await self.storage_writer.store(image_path, embedding_hash)
            qr_url = await self.qr_decoder.decode(image_path)
            if qr_url:
                self.stats["qr_detected"] += 1

            poster_id = await self.poster_repository.insert_poster(
                stored_path=stored_path,
                embedding=model_result.embedding,
                qr_url=qr_url,
                metadata=ingestion_metadata,
                processing_time=time.time() - start_time,
            )

            self.stats["accepted"] += 1
            self.stats["total_processed"] += 1

            if not await self.enrichment_trigger.trigger(poster_id):
                await self.poster_repository.delete_poster(poster_id)
                return self._failure_result("Enrichment failed - poster not saved", start_time)

            return ProcessingResult(
                accepted=True,
                poster_id=poster_id,
                poster_url=stored_path,
                is_duplicate=False,
                processing_time=time.time() - start_time,
                qr_url=qr_url,
                message="Poster uploaded successfully",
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
            extra_context=metadata.get("extra_context"),
            ticketing_url=metadata.get("ticketing_url"),
            uploaded_by=metadata.get("uploaded_by"),
        )

    def _validate_image_path(self, image_path: str) -> bool:
        return Path(image_path).exists()

    def _hash_embedding(self, embedding: Any) -> str:
        embedding_bytes = embedding.tobytes()
        return hashlib.md5(embedding_bytes, usedforsecurity=False).hexdigest()[:8]

    def _resolve_duplicate(self, similar_posters: list[dict[str, Any]]) -> DuplicateMatch | None:
        return self.duplicate_checker.find_best_match(
            similar_posters,
            min_similarity=float(self.config.similarity_threshold),
        )

    async def _handle_duplicate(
        self, duplicate: DuplicateMatch, start_time: float
    ) -> ProcessingResult:
        poster_url = await self.poster_repository.get_public_url(duplicate.poster_id)
        existing_event_url = f"{SITE_URL}/event/{duplicate.poster_id}/"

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
            message=f"Duplicate detected (similarity: {duplicate.similarity:.1%})",
        )

    def _failure_result(self, message: str, start_time: float) -> ProcessingResult:
        return ProcessingResult(
            accepted=False,
            message=message,
            processing_time=time.time() - start_time,
        )

    def get_stats(self) -> dict[str, int]:
        return self.stats.copy()
