"""
Tests for CombinedProcessor - Stage 1 Ingestion Pipeline.

Focus on public behavior of process_image and stats tracking.
"""

from unittest.mock import AsyncMock, MagicMock

import numpy as np
import pytest

from apps.ingestion.core.combined_processor import CombinedProcessor
from apps.ingestion.core.duplicate_checker import DuplicateMatch
from apps.ingestion.core.embedding_service import ModelServiceResult
from apps.ingestion.core.poster_repository import InsertPosterResult
from apps.shared.settings import settings


@pytest.fixture
def mock_config() -> MagicMock:
    config = MagicMock()
    config.similarity_threshold = 0.95
    return config


@pytest.fixture
def mock_storage_backend() -> MagicMock:
    backend = MagicMock()
    return backend


@pytest.fixture
def processor(mock_config: MagicMock, mock_storage_backend: MagicMock) -> CombinedProcessor:
    embedding_service = MagicMock()
    embedding_service.fetch_embedding = AsyncMock()

    duplicate_checker = MagicMock()
    duplicate_checker.find_best_match = MagicMock()

    storage_writer = MagicMock()
    storage_writer.backend = mock_storage_backend
    storage_writer.store = AsyncMock()

    poster_repository = MagicMock()
    poster_repository.insert_poster = AsyncMock()
    poster_repository.get_public_url = AsyncMock()
    poster_repository.delete_poster = AsyncMock()
    poster_repository.mark_failed = AsyncMock()
    poster_repository.merge_metadata_if_missing = AsyncMock()

    enrichment_trigger = MagicMock()
    enrichment_trigger.trigger = AsyncMock()

    qr_decoder = MagicMock()
    qr_decoder.decode = AsyncMock()

    return CombinedProcessor(
        db_pool=MagicMock(),
        config=mock_config,
        storage_backend=mock_storage_backend,
        embedding_service=embedding_service,
        duplicate_checker=duplicate_checker,
        storage_writer=storage_writer,
        poster_repository=poster_repository,
        enrichment_trigger=enrichment_trigger,
        qr_decoder=qr_decoder,
    )


@pytest.fixture
def sample_model_result() -> ModelServiceResult:
    return ModelServiceResult(
        embedding=np.array([0.1] * 4, dtype=np.float32),
        similar_posters=[],
        processing_time=0.5,
    )


@pytest.mark.asyncio
async def test_process_image_success(processor: CombinedProcessor, sample_model_result: ModelServiceResult, tmp_path) -> None:
    image_path = tmp_path / "poster.jpg"
    image_path.write_bytes(b"fake")

    processor.embedding_service.fetch_embedding.return_value = sample_model_result
    processor.duplicate_checker.find_best_match.return_value = None
    processor.storage_writer.store.return_value = "https://storage.example.com/poster.jpg"
    processor.qr_decoder.decode.return_value = "https://qr.example.com"
    processor.poster_repository.insert_poster.return_value = InsertPosterResult(
        poster_id="poster-123",
        status="pending",
        is_new=True,
        should_skip_enrichment=False,
    )
    processor.enrichment_trigger.trigger.return_value = True

    result = await processor.process_image(str(image_path))

    assert result.accepted is True
    assert result.poster_id == "poster-123"
    assert result.is_duplicate is False
    assert result.qr_url == "https://qr.example.com"
    assert "success" in result.message.lower()


@pytest.mark.asyncio
async def test_process_image_handles_model_service_timeout(processor: CombinedProcessor, tmp_path) -> None:
    image_path = tmp_path / "poster.jpg"
    image_path.write_bytes(b"fake")

    processor.embedding_service.fetch_embedding.return_value = None

    result = await processor.process_image(str(image_path))

    assert result.accepted is False
    assert "model service" in result.message.lower()


@pytest.mark.asyncio
async def test_process_image_handles_storage_failure(
    processor: CombinedProcessor, sample_model_result: ModelServiceResult, tmp_path
) -> None:
    image_path = tmp_path / "poster.jpg"
    image_path.write_bytes(b"fake")

    processor.embedding_service.fetch_embedding.return_value = sample_model_result
    processor.duplicate_checker.find_best_match.return_value = None
    processor.storage_writer.store.side_effect = RuntimeError("storage down")

    result = await processor.process_image(str(image_path))

    assert result.accepted is False
    assert "pipeline error" in result.message.lower()


@pytest.mark.asyncio
async def test_process_image_returns_existing_on_duplicate(
    processor: CombinedProcessor, sample_model_result: ModelServiceResult, tmp_path
) -> None:
    image_path = tmp_path / "poster.jpg"
    image_path.write_bytes(b"fake")

    processor.embedding_service.fetch_embedding.return_value = sample_model_result
    processor.duplicate_checker.find_best_match.return_value = DuplicateMatch(
        poster_id="dup-123",
        similarity=0.98,
    )
    processor.poster_repository.get_public_url.return_value = "https://storage.example.com/dup.jpg"

    result = await processor.process_image(str(image_path))

    assert result.accepted is True
    assert result.is_duplicate is True
    assert result.poster_id == "dup-123"
    assert result.duplicate_similarity == 0.98
    assert result.existing_event_url == f"{settings.site_url}/event/dup-123/"
    processor.poster_repository.merge_metadata_if_missing.assert_not_called()


@pytest.mark.asyncio
async def test_process_image_enrichment_failure_deletes_poster(
    processor: CombinedProcessor, sample_model_result: ModelServiceResult, tmp_path
) -> None:
    image_path = tmp_path / "poster.jpg"
    image_path.write_bytes(b"fake")

    processor.embedding_service.fetch_embedding.return_value = sample_model_result
    processor.duplicate_checker.find_best_match.return_value = None
    processor.storage_writer.store.return_value = "https://storage.example.com/poster.jpg"
    processor.qr_decoder.decode.return_value = None
    processor.poster_repository.insert_poster.return_value = InsertPosterResult(
        poster_id="poster-123",
        status="pending",
        is_new=True,
        should_skip_enrichment=False,
    )
    processor.enrichment_trigger.trigger.return_value = False

    result = await processor.process_image(str(image_path))

    assert result.accepted is False
    assert "enrichment failed" in result.message.lower()
    assert processor.poster_repository.mark_failed.called
    assert processor.storage_backend.delete_file.called


@pytest.mark.asyncio
async def test_process_image_skips_enrichment_on_hash_duplicate(
    processor: CombinedProcessor, sample_model_result: ModelServiceResult, tmp_path
) -> None:
    image_path = tmp_path / "poster.jpg"
    image_path.write_bytes(b"fake")

    processor.embedding_service.fetch_embedding.return_value = sample_model_result
    processor.duplicate_checker.find_best_match.return_value = None
    processor.storage_writer.store.return_value = "https://storage.example.com/poster.jpg"
    processor.qr_decoder.decode.return_value = None
    processor.poster_repository.insert_poster.return_value = InsertPosterResult(
        poster_id="poster-123",
        status="compiled",
        is_new=False,
        should_skip_enrichment=True,
    )

    result = await processor.process_image(str(image_path))

    assert result.accepted is True
    assert result.is_duplicate is True
    assert result.poster_id == "poster-123"
    processor.enrichment_trigger.trigger.assert_not_called()
    processor.poster_repository.merge_metadata_if_missing.assert_not_called()


def test_get_stats_returns_copy(processor: CombinedProcessor) -> None:
    processor.stats = {
        "total_processed": 5,
        "accepted": 3,
        "duplicates_found": 1,
        "qr_detected": 2,
    }

    stats = processor.get_stats()

    assert stats == processor.stats
    assert stats is not processor.stats
    stats["total_processed"] = 99
    assert processor.stats["total_processed"] == 5
