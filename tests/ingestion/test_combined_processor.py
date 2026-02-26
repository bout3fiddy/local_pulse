"""Tests for CombinedProcessor stage-1 ingestion behavior."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from local_pulse.ingestion.core.combined_processor import CombinedProcessor
from local_pulse.ingestion.core.duplicate_checker import DuplicateMatch
from local_pulse.ingestion.core.poster_repository import InsertPosterResult
from local_pulse.shared.settings import settings


@pytest.fixture
def mock_config() -> SimpleNamespace:
    return SimpleNamespace(vision_model="vision-test")


@pytest.fixture
def mock_storage_backend() -> MagicMock:
    return MagicMock()


@pytest.fixture
def processor(mock_config: SimpleNamespace, mock_storage_backend: MagicMock) -> CombinedProcessor:
    structured_dedupe_service = MagicMock()
    structured_dedupe_service.find_best_match = AsyncMock(return_value=None)

    storage_writer = MagicMock()
    storage_writer.backend = mock_storage_backend
    storage_writer.store = AsyncMock()

    poster_repository = MagicMock()
    poster_repository.insert_poster = AsyncMock()
    poster_repository.get_public_url = AsyncMock()
    poster_repository.delete_poster = AsyncMock()
    poster_repository.mark_failed = AsyncMock()

    enrichment_trigger = MagicMock()
    enrichment_trigger.trigger = AsyncMock()

    return CombinedProcessor(
        db_pool=MagicMock(),
        config=mock_config,
        storage_backend=mock_storage_backend,
        structured_dedupe_service=structured_dedupe_service,
        storage_writer=storage_writer,
        poster_repository=poster_repository,
        enrichment_trigger=enrichment_trigger,
    )


@pytest.mark.asyncio
async def test_process_image_success(processor: CombinedProcessor, tmp_path) -> None:
    image_path = tmp_path / "poster.jpg"
    image_path.write_bytes(b"fake")

    processor.storage_writer.store.return_value = "https://storage.example.com/poster.jpg"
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
    assert "success" in result.message.lower()


@pytest.mark.asyncio
async def test_process_image_handles_storage_failure(processor: CombinedProcessor, tmp_path) -> None:
    image_path = tmp_path / "poster.jpg"
    image_path.write_bytes(b"fake")

    processor.storage_writer.store.side_effect = RuntimeError("storage down")

    result = await processor.process_image(str(image_path))

    assert result.accepted is False
    assert "pipeline error" in result.message.lower()


@pytest.mark.asyncio
async def test_process_image_returns_existing_on_structured_duplicate(
    processor: CombinedProcessor, tmp_path
) -> None:
    image_path = tmp_path / "poster.jpg"
    image_path.write_bytes(b"fake")

    processor.structured_dedupe_service.find_best_match.return_value = DuplicateMatch(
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
    processor.poster_repository.insert_poster.assert_not_called()


@pytest.mark.asyncio
async def test_process_image_enrichment_failure_deletes_poster(
    processor: CombinedProcessor, tmp_path
) -> None:
    image_path = tmp_path / "poster.jpg"
    image_path.write_bytes(b"fake")

    processor.storage_writer.store.return_value = "https://storage.example.com/poster.jpg"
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
    processor: CombinedProcessor, tmp_path
) -> None:
    image_path = tmp_path / "poster.jpg"
    image_path.write_bytes(b"fake")

    processor.storage_writer.store.return_value = "https://storage.example.com/poster.jpg"
    processor.poster_repository.insert_poster.return_value = InsertPosterResult(
        poster_id="poster-123",
        status="compiled",
        is_new=False,
        should_skip_enrichment=True,
    )
    processor.poster_repository.get_public_url.return_value = "https://storage.example.com/poster.jpg"

    result = await processor.process_image(str(image_path))

    assert result.accepted is True
    assert result.is_duplicate is True
    assert result.poster_id == "poster-123"
    processor.enrichment_trigger.trigger.assert_not_called()


def test_get_stats_returns_copy(processor: CombinedProcessor) -> None:
    processor.stats = {
        "total_processed": 5,
        "accepted": 3,
        "duplicates_found": 1,
    }

    stats = processor.get_stats()

    assert stats == processor.stats
    assert stats is not processor.stats
    stats["total_processed"] = 99
    assert processor.stats["total_processed"] == 5
