"""Tests for ingestion poster repository behaviors."""

import json
from unittest.mock import AsyncMock, MagicMock, patch

import numpy as np
import pytest

from apps.ingestion.core.poster_repository import PosterRepository, STATUS_COMPILED
from apps.ingestion.core.types import IngestionMetadata
from apps.shared.constants import UNKNOWN_REGION


@pytest.fixture
def mock_db_pool() -> MagicMock:
    """Mock database connection pool."""
    pool = MagicMock()
    conn = MagicMock()
    conn.fetchrow = AsyncMock()
    conn.execute = AsyncMock()

    class AcquireContextManager:
        async def __aenter__(self):
            return conn

        async def __aexit__(self, exc_type, exc_val, exc_tb):
            return None

    pool.acquire.return_value = AcquireContextManager()
    pool._mock_conn = conn
    return pool


@pytest.mark.asyncio
async def test_insert_poster_skips_compiled_hash_conflict(mock_db_pool: MagicMock) -> None:
    """Hash collisions with compiled rows should skip enrichment and return existing poster."""
    repository = PosterRepository(mock_db_pool, MagicMock())
    mock_db_pool._mock_conn.fetchrow.return_value = {
        "poster_id": "poster-123",
        "status": STATUS_COMPILED,
    }

    embedding = np.array([0.1, 0.2], dtype=np.float32)
    metadata = IngestionMetadata()

    with patch("apps.ingestion.core.poster_repository.register_pgvector", new=AsyncMock()):
        result = await repository.insert_poster(
            stored_path="gs://bucket/poster.jpg",
            embedding=embedding,
            qr_url=None,
            metadata=metadata,
            processing_time=1.0,
            vision_model=None,
            embedding_model="mobilenet",
        )

    assert result.poster_id == "poster-123"
    assert result.should_skip_enrichment is True
    assert result.status == STATUS_COMPILED
    assert mock_db_pool._mock_conn.fetchrow.call_count == 1


@pytest.mark.asyncio
async def test_insert_poster_inserts_when_no_hash_conflict(
    mock_db_pool: MagicMock,
) -> None:
    """New poster should be inserted when hash is unique."""
    repository = PosterRepository(mock_db_pool, MagicMock())
    mock_db_pool._mock_conn.fetchrow.side_effect = [
        None,
        {"poster_id": "poster-456", "status": "pending", "inserted": True},
    ]

    embedding = np.array([0.1, 0.2], dtype=np.float32)
    metadata = IngestionMetadata()

    with patch("apps.ingestion.core.poster_repository.register_pgvector", new=AsyncMock()):
        result = await repository.insert_poster(
            stored_path="gs://bucket/poster.jpg",
            embedding=embedding,
            qr_url=None,
            metadata=metadata,
            processing_time=1.0,
            vision_model=None,
            embedding_model="mobilenet",
        )

    assert result.poster_id == "poster-456"
    assert result.is_new is True
    assert result.should_skip_enrichment is False


@pytest.mark.asyncio
async def test_insert_poster_derives_region_from_location_hint(
    mock_db_pool: MagicMock,
) -> None:
    """Insert should persist derived region from location_hint."""
    repository = PosterRepository(mock_db_pool, MagicMock())
    mock_db_pool._mock_conn.fetchrow.side_effect = [
        None,
        {"poster_id": "poster-789", "status": "pending", "inserted": True},
    ]

    embedding = np.array([0.1, 0.2], dtype=np.float32)
    metadata = IngestionMetadata(location_hint="Austin, United States")

    with (
        patch("apps.ingestion.core.poster_repository.register_pgvector", new=AsyncMock()),
        patch("apps.ingestion.core.poster_repository.get_country_code", return_value="US"),
    ):
        await repository.insert_poster(
            stored_path="gs://bucket/poster.jpg",
            embedding=embedding,
            qr_url=None,
            metadata=metadata,
            processing_time=1.0,
            vision_model=None,
            embedding_model="mobilenet",
        )

    insert_call = mock_db_pool._mock_conn.fetchrow.call_args_list[1]
    args = insert_call.args
    assert args[18] == "US"


@pytest.mark.asyncio
async def test_merge_metadata_if_missing_prefers_existing_values(
    mock_db_pool: MagicMock,
) -> None:
    """Merge should fill missing fields without overwriting existing values."""
    repository = PosterRepository(mock_db_pool, MagicMock())
    mock_db_pool._mock_conn.fetchrow.return_value = {
        "user_provided_urls": ["https://old.example.com"],
        "location_hint": "Existing City",
        "extra_context": None,
        "ticketing_url": None,
        "uploaded_by": "original@example.com",
    }

    metadata = IngestionMetadata(
        user_provided_urls=["https://new.example.com"],
        location_hint="New City",
        extra_context="Extra",
        ticketing_url="https://tickets.example.com",
        uploaded_by="new@example.com",
    )

    await repository.merge_metadata_if_missing("poster-999", metadata)

    args = mock_db_pool._mock_conn.execute.call_args.args
    assert args[0].strip().startswith("UPDATE posters")
    assert args[2] == ["https://old.example.com", "https://new.example.com"]
    assert args[3] == "Existing City"
    assert json.loads(args[4])["address"] == "Existing City"
    assert args[5] == "Extra"
    assert args[6] == "https://tickets.example.com"
    assert args[7] == "original@example.com"
    assert args[8] == UNKNOWN_REGION


def test_merge_venue_data_handles_invalid_existing_sequence(
    mock_db_pool: MagicMock,
) -> None:
    """Invalid stored venue_data should not break merging."""
    repository = PosterRepository(mock_db_pool, MagicMock())
    existing = ["broken"]  # Mimics malformed JSON decode or bad DB data.
    incoming = {"address": "New York", "place_id": "abc123"}

    merged = repository._merge_venue_data(existing, incoming)

    assert merged == incoming


def test_merge_venue_data_parses_json_string(
    mock_db_pool: MagicMock,
) -> None:
    """Venue data JSON stored as string should be parsed before merge."""
    repository = PosterRepository(mock_db_pool, MagicMock())
    existing_json = json.dumps({"address": "Old City", "place_id": "old"})
    incoming = {"address": "", "place_id": "new", "provider": "google"}

    merged = repository._merge_venue_data(existing_json, incoming)

    assert merged == {
        "address": "Old City",
        "place_id": "old",
        "provider": "google",
    }


def test_merge_venue_data_skips_none_values_in_sequence(
    mock_db_pool: MagicMock,
) -> None:
    """Sequence inputs should ignore None values like dict inputs."""
    repository = PosterRepository(mock_db_pool, MagicMock())
    existing = [["address", None], ["place_id", "abc123"]]
    incoming = None

    merged = repository._merge_venue_data(existing, incoming)

    assert merged == {"place_id": "abc123"}
