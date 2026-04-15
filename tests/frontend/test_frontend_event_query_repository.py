"""Tests for EventQueryRepository query wiring."""

from contextlib import asynccontextmanager
from unittest.mock import AsyncMock

import pytest

from local_pulse.public_runtime.constants import (
    MAX_FILTER_POSTERS,
    TEXT_SEARCH_CONFIG,
    TRGM_SIMILARITY_LIMIT,
)
from local_pulse.public_runtime.repositories.event_query_repository import (
    EVENT_RESULT_SELECT_COLUMNS,
    POSTER_DETAIL_SELECT_TEMPLATE,
    EventQueryRepository,
)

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


# -- SQL template content tests ---------------------------------------------------


def test_event_result_columns_no_overall_theme() -> None:
    """overall_theme was dropped from EVENT_RESULT_SELECT_COLUMNS."""
    assert "overall_theme" not in EVENT_RESULT_SELECT_COLUMNS


def test_poster_detail_template_no_overall_theme() -> None:
    """overall_theme was dropped from POSTER_DETAIL_SELECT_TEMPLATE."""
    assert "overall_theme" not in POSTER_DETAIL_SELECT_TEMPLATE


def test_poster_detail_template_no_atmosphere_tags_placeholder() -> None:
    """The {atmosphere_tags} placeholder was removed; template is not a format string."""
    assert "{atmosphere_tags}" not in POSTER_DETAIL_SELECT_TEMPLATE
    assert "atmosphere_tags" not in POSTER_DETAIL_SELECT_TEMPLATE


def test_poster_detail_template_no_vibe_or_type_tags() -> None:
    """vibe_tags and type_tags NULL aliases were removed."""
    assert "vibe_tags" not in POSTER_DETAIL_SELECT_TEMPLATE
    assert "type_tags" not in POSTER_DETAIL_SELECT_TEMPLATE


def test_poster_detail_template_selects_ev_tags() -> None:
    """ev.tags is selected directly (not aliased as genre_tags)."""
    assert "ev.tags" in POSTER_DETAIL_SELECT_TEMPLATE
    assert "AS genre_tags" not in POSTER_DETAIL_SELECT_TEMPLATE


def test_event_filters_sql_references_tags_not_genre_tags() -> None:
    """_build_event_filters_sql references search_blob->'tags', not 'genre_tags'."""
    from local_pulse.public_runtime.repositories.event_query_repository import (
        _build_event_filters_sql,
    )

    sql = _build_event_filters_sql(
        city_param=1, venue_param=2, event_type_param=3, tags_param=4, window_start_param=5
    )
    assert "p.search_blob->'tags'" in sql
    assert "p.search_blob->'genre_tags'" not in sql


# -- Wiring tests ---------------------------------------------------------------


@pytest.mark.asyncio
async def test_fetch_filter_rows_uses_max_limit(
    repo: EventQueryRepository, conn: AsyncMock
) -> None:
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
        tags=["rock"],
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
async def test_fetch_event_rows_sql_uses_tags_not_genre_tags(
    repo: EventQueryRepository, conn: AsyncMock
) -> None:
    """The event rows query filters on search_blob->'tags', not 'genre_tags'."""
    conn.fetch = AsyncMock(return_value=[])

    await repo.fetch_event_rows(
        limit=1, offset=0, city=None, event_type=None, venue=None, tags=None
    )

    sql = conn.fetch.await_args.args[0]
    assert "p.search_blob->'tags'" in sql
    assert "p.search_blob->'genre_tags'" not in sql
    assert "overall_theme" not in sql


@pytest.mark.asyncio
async def test_fetch_search_rows_passes_tags_kwarg(
    repo: EventQueryRepository, conn: AsyncMock
) -> None:
    """Verify the tags parameter is correctly wired to positional arg slot 7."""
    conn.fetch = AsyncMock(return_value=[])
    conn.execute = AsyncMock(return_value=None)

    @asynccontextmanager
    async def _transaction():
        yield None

    conn.transaction = _transaction  # type: ignore[assignment]

    await repo.fetch_search_rows("techno", 5, tags=["house", "techno"])

    args = conn.fetch.await_args.args
    # tags is positional arg index 7 (1-indexed param $7)
    assert args[7] == ["house", "techno"]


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
async def test_fetch_poster_rows_batch_uses_len_limit(
    repo: EventQueryRepository, conn: AsyncMock
) -> None:
    conn.fetch = AsyncMock(return_value=[])

    await repo.fetch_poster_rows_batch(POSTER_IDS)

    args = conn.fetch.await_args.args
    assert args[1:] == (POSTER_IDS, len(POSTER_IDS))


@pytest.mark.asyncio
async def test_fetch_poster_row_sql_has_no_dropped_fields(
    repo: EventQueryRepository, conn: AsyncMock
) -> None:
    """Poster detail query should not reference dropped columns."""
    conn.fetchrow = AsyncMock(return_value=None)

    await repo.fetch_poster_row(POSTER_ID)

    sql = conn.fetchrow.await_args.args[0]
    assert "overall_theme" not in sql
    assert "vibe_tags" not in sql
    assert "type_tags" not in sql
    assert "AS genre_tags" not in sql
    # ev.tags is selected directly
    assert "ev.tags" in sql


@pytest.mark.asyncio
async def test_fetch_slug_candidates_passes_query_params(
    repo: EventQueryRepository, conn: AsyncMock
) -> None:
    conn.fetch = AsyncMock(return_value=[])

    await repo.fetch_slug_candidates(title_hint="%show%", city_hint="%ams%", limit=7)

    args = conn.fetch.await_args.args
    assert args[1:] == ("%show%", "%ams%", 7)


@pytest.mark.asyncio
async def test_fetch_by_poster_prefix_passes_poster_prefix(
    repo: EventQueryRepository, conn: AsyncMock
) -> None:
    conn.fetchrow = AsyncMock(return_value=None)

    await repo.fetch_by_poster_prefix("abc")

    args = conn.fetchrow.await_args.args
    assert args[1:] == ("abc",)
