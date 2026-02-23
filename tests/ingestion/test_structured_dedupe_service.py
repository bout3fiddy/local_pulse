"""Unit tests for structured dedupe scoring service."""

from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest

from apps.ingestion.core.structured_dedupe_service import StructuredDedupeService
from apps.ingestion.core.types import IngestionMetadata


@pytest.mark.asyncio
async def test_find_best_match_returns_none_without_signals() -> None:
    service = StructuredDedupeService(db_pool=MagicMock())
    service._fetch_candidates = AsyncMock(return_value=[])  # type: ignore[method-assign]

    result = await service.find_best_match(IngestionMetadata())

    assert result is None
    service._fetch_candidates.assert_not_called()  # type: ignore[attr-defined]


@pytest.mark.asyncio
async def test_find_best_match_returns_strong_match() -> None:
    service = StructuredDedupeService(db_pool=MagicMock())
    service._fetch_candidates = AsyncMock(  # type: ignore[method-assign]
        return_value=[
            {
                "poster_id": "dup-123",
                "title_similarity": 0.9,
                "venue_similarity": 0.9,
                "city_similarity": 0.85,
                "location_similarity": 0.9,
                "url_exact_match": 1.0,
                "datetime_distance_hours": 2.0,
            }
        ]
    )

    result = await service.find_best_match(
        IngestionMetadata(
            event_title="Jazz Night",
            venue_name="Tivoli",
            venue_city="Utrecht",
            event_datetime=datetime(2026, 1, 1, 20, 0, tzinfo=timezone.utc),
            ticketing_url="https://example.com/tickets",
        )
    )

    assert result is not None
    assert result.poster_id == "dup-123"
    assert result.similarity >= 0.82


@pytest.mark.asyncio
async def test_find_best_match_ignores_below_threshold_candidates() -> None:
    service = StructuredDedupeService(db_pool=MagicMock())
    service._fetch_candidates = AsyncMock(  # type: ignore[method-assign]
        return_value=[
            {
                "poster_id": "dup-123",
                "title_similarity": 0.2,
                "venue_similarity": 0.2,
                "city_similarity": 0.2,
                "location_similarity": 0.2,
                "url_exact_match": 0.0,
                "datetime_distance_hours": 30.0,
            }
        ]
    )

    result = await service.find_best_match(
        IngestionMetadata(
            event_title="some title",
            venue_name="some venue",
        )
    )

    assert result is None
