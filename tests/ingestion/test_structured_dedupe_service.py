"""Unit tests for structured dedupe scoring service."""

from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest

from local_pulse.ingestion.core.structured_dedupe_service import StructuredDedupeService
from local_pulse.ingestion.core.types import IngestionMetadata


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
async def test_find_best_match_allows_metadata_only_strong_match() -> None:
    service = StructuredDedupeService(db_pool=MagicMock())
    service._fetch_candidates = AsyncMock(  # type: ignore[method-assign]
        return_value=[
            {
                "poster_id": "dup-456",
                "title_similarity": 0.96,
                "venue_similarity": 0.95,
                "city_similarity": 0.92,
                "location_similarity": 0.95,
                "url_exact_match": 0.0,
                "datetime_distance_hours": 1.0,
            }
        ]
    )

    result = await service.find_best_match(
        IngestionMetadata(
            event_title="Jazz Night",
            venue_name="Tivoli",
            venue_city="Utrecht",
            event_datetime=datetime(2026, 1, 1, 20, 0, tzinfo=timezone.utc),
        )
    )

    assert result is not None
    assert result.poster_id == "dup-456"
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


@pytest.mark.asyncio
async def test_find_best_match_single_signal_does_not_cross_strong_threshold() -> None:
    service = StructuredDedupeService(db_pool=MagicMock())
    service._fetch_candidates = AsyncMock(  # type: ignore[method-assign]
        return_value=[
            {
                "poster_id": "dup-789",
                "title_similarity": 1.0,
                "venue_similarity": 0.0,
                "city_similarity": 0.0,
                "location_similarity": 0.0,
                "url_exact_match": 0.0,
                "datetime_distance_hours": None,
            }
        ]
    )

    result = await service.find_best_match(
        IngestionMetadata(
            event_title="same title",
        )
    )

    assert result is None


class _FakeAcquireContext:
    def __init__(self, conn: "_FakeConn") -> None:
        self._conn = conn

    async def __aenter__(self) -> "_FakeConn":
        return self._conn

    async def __aexit__(
        self,
        _exc_type: object,
        _exc: object,
        _tb: object,
    ) -> None:
        return None


class _FakeConn:
    def __init__(self) -> None:
        self.query: str | None = None

    async def fetch(self, query: str, *_args: object) -> list[dict[str, object]]:
        self.query = query
        return []


class _FakePool:
    def __init__(self, conn: _FakeConn) -> None:
        self._conn = conn

    def acquire(self) -> _FakeAcquireContext:
        return _FakeAcquireContext(self._conn)


@pytest.mark.asyncio
async def test_candidate_query_uses_search_blob_not_event_location() -> None:
    """After dropping events.location, venue/city similarity must use p.search_blob."""
    conn = _FakeConn()
    service = StructuredDedupeService(db_pool=_FakePool(conn))

    await service.find_best_match(
        IngestionMetadata(
            event_title="Test",
            venue_name="Melkweg",
            venue_city="Amsterdam",
        )
    )

    assert conn.query is not None
    # Must NOT reference e.location anywhere
    assert "e.location" not in conn.query, "SQL still references dropped e.location column"
    # Must use search_blob for venue_name and venue_city
    assert "p.search_blob->>'venue_name'" in conn.query
    assert "p.search_blob->>'venue_city'" in conn.query


@pytest.mark.asyncio
async def test_fetch_candidates_url_filter_checks_user_provided_urls() -> None:
    conn = _FakeConn()
    service = StructuredDedupeService(db_pool=_FakePool(conn))

    result = await service.find_best_match(
        IngestionMetadata(
            user_provided_urls=["https://example.com/event"],
        )
    )

    assert result is None
    assert conn.query is not None
    assert (
        conn.query.count(
            "FROM unnest(COALESCE(p.user_provided_urls, ARRAY[]::text[])) AS item(url)"
        )
        >= 2
    )
