"""Tests for EventQueryRepository query wiring."""

from contextlib import asynccontextmanager
from unittest.mock import AsyncMock

import pytest

from local_pulse.public_runtime.constants import (
    CONFIDENCE_THRESHOLD,
    MAX_ENTITIES_PER_EVENT,
    MAX_FILTER_POSTERS,
    TEXT_SEARCH_CONFIG,
    TRGM_SIMILARITY_LIMIT,
)
from local_pulse.public_runtime.repositories.event_query_repository import EventQueryRepository

POSTER_ID = "poster-123"
POSTER_IDS = ["poster-1", "poster-2"]


class DummyPool:
    def __init__(self, conn: object) -> None:
        self._conn = conn

    @asynccontextmanager
    async def acquire(self):
        yield self._conn


@pytest.fixture
def conn() -> AsyncMock:
    return AsyncMock()


@pytest.fixture
def repo(conn: AsyncMock) -> EventQueryRepository:
    return EventQueryRepository(DummyPool(conn))


@pytest.mark.asyncio
async def test_fetch_filter_rows_uses_max_limit(repo: EventQueryRepository, conn: AsyncMock) -> None:
    conn.fetch = AsyncMock(return_value=[])

    await repo.fetch_filter_rows()

    args = conn.fetch.await_args.args
    assert args[1] == MAX_FILTER_POSTERS


@pytest.mark.asyncio
async def test_fetch_event_rows_passes_filters(repo: EventQueryRepository, conn: AsyncMock) -> None:
    conn.fetch = AsyncMock(return_value=[])

    await repo.fetch_event_rows(
        limit=5,
        offset=10,
        city="amsterdam",
        event_type="concert",
        venue="paradiso",
        genre_tags=["rock"],
    )

    args = conn.fetch.await_args.args
    assert "NULLIF(value, '')::timestamptz" in args[0]
    assert args[1:] == (
        "amsterdam",
        "paradiso",
        "concert",
        ["rock"],
        None,
        None,
        False,
        None,
        5,
        10,
    )


@pytest.mark.asyncio
async def test_fetch_search_rows_passes_query(repo: EventQueryRepository, conn: AsyncMock) -> None:
    conn.fetch = AsyncMock(return_value=[])
    conn.execute = AsyncMock(return_value=None)

    @asynccontextmanager
    async def _transaction():
        yield None

    # asyncpg's `Connection.transaction()` returns an async context manager.
    conn.transaction = _transaction  # type: ignore[assignment]

    await repo.fetch_search_rows("jazz", 3)

    execute_args = conn.execute.await_args.args
    assert "set_config" in execute_args[0]
    assert "pg_trgm.similarity_threshold" in execute_args[0]
    assert execute_args[1] == str(TRGM_SIMILARITY_LIMIT)

    args = conn.fetch.await_args.args
    assert "search_tsv_simple_unaccent" in args[0]
    assert "immutable_unaccent" in args[0]
    assert "similarity(" in args[0]
    assert "rrf_score" in args[0]
    assert "LOWER(p.search_blob->>'full_text')" not in args[0]
    assert "params.q_words" not in args[0]
    assert args[1:] == (
        TEXT_SEARCH_CONFIG,
        "jazz",
        3,
        None,
        None,
        None,
        None,
        None,
        None,
        False,
        None,
        None,
    )


@pytest.mark.asyncio
async def test_fetch_poster_row_uses_fetchrow(repo: EventQueryRepository, conn: AsyncMock) -> None:
    conn.fetchrow = AsyncMock(return_value=None)

    await repo.fetch_poster_row(POSTER_ID)

    args = conn.fetchrow.await_args.args
    assert args[1] == POSTER_ID


@pytest.mark.asyncio
async def test_fetch_entity_rows_passes_confidence_threshold(
    repo: EventQueryRepository, conn: AsyncMock
) -> None:
    conn.fetch = AsyncMock(return_value=[])

    await repo.fetch_entity_rows(POSTER_ID)

    args = conn.fetch.await_args.args
    assert args[1:] == (POSTER_ID, CONFIDENCE_THRESHOLD, MAX_ENTITIES_PER_EVENT)


@pytest.mark.asyncio
async def test_fetch_poster_rows_batch_uses_len_limit(
    repo: EventQueryRepository, conn: AsyncMock
) -> None:
    conn.fetch = AsyncMock(return_value=[])

    await repo.fetch_poster_rows_batch(POSTER_IDS)

    args = conn.fetch.await_args.args
    assert args[1:] == (POSTER_IDS, len(POSTER_IDS))


@pytest.mark.asyncio
async def test_fetch_entity_rows_batch_uses_max_entities_limit(
    repo: EventQueryRepository, conn: AsyncMock
) -> None:
    conn.fetch = AsyncMock(return_value=[])

    await repo.fetch_entity_rows_batch(POSTER_IDS)

    expected_limit = max(len(POSTER_IDS) * MAX_ENTITIES_PER_EVENT, MAX_ENTITIES_PER_EVENT)
    args = conn.fetch.await_args.args
    assert args[1:] == (POSTER_IDS, CONFIDENCE_THRESHOLD, expected_limit)


@pytest.mark.asyncio
async def test_fetch_slug_candidates_uses_confidence_threshold(
    repo: EventQueryRepository, conn: AsyncMock
) -> None:
    conn.fetch = AsyncMock(return_value=[])

    await repo.fetch_slug_candidates(title_hint="%show%", city_hint="%ams%", limit=7)

    args = conn.fetch.await_args.args
    assert args[1:] == ("%show%", "%ams%", CONFIDENCE_THRESHOLD, 7)


@pytest.mark.asyncio
async def test_fetch_by_poster_prefix_uses_confidence_threshold(
    repo: EventQueryRepository, conn: AsyncMock
) -> None:
    conn.fetchrow = AsyncMock(return_value=None)

    await repo.fetch_by_poster_prefix("abc")

    args = conn.fetchrow.await_args.args
    assert args[1:] == ("abc", CONFIDENCE_THRESHOLD)
