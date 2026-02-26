"""Tests for frontend poster media repository queries."""

from __future__ import annotations

from contextlib import asynccontextmanager
from unittest.mock import AsyncMock

import pytest

from local_pulse.public_runtime.repositories.poster_media_repository import PosterMediaRepository


class DummyPool:
    def __init__(self, conn: AsyncMock) -> None:
        self._conn = conn

    @asynccontextmanager
    async def acquire(self):
        yield self._conn


@pytest.fixture
def conn() -> AsyncMock:
    return AsyncMock()


@pytest.fixture
def repo(conn: AsyncMock) -> PosterMediaRepository:
    return PosterMediaRepository(DummyPool(conn))


@pytest.mark.asyncio
async def test_fetch_for_poster_uses_shared_column_projection(
    repo: PosterMediaRepository, conn: AsyncMock
) -> None:
    conn.fetch = AsyncMock(return_value=[{"id": "media-1"}])

    result = await repo.fetch_for_poster("poster-1", limit=3)

    query, poster_id, limit = conn.fetch.await_args.args
    assert "SELECT" in query
    assert "duration_seconds" in query
    assert "FROM poster_media" in query
    assert poster_id == "poster-1"
    assert limit == 3
    assert result == [{"id": "media-1"}]


@pytest.mark.asyncio
async def test_fetch_for_posters_skips_db_when_ids_empty(
    repo: PosterMediaRepository, conn: AsyncMock
) -> None:
    assert await repo.fetch_for_posters([], limit_per_poster=2) == []
    conn.fetch.assert_not_called()


@pytest.mark.asyncio
async def test_fetch_for_posters_uses_ranked_shared_projection(
    repo: PosterMediaRepository, conn: AsyncMock
) -> None:
    conn.fetch = AsyncMock(return_value=[])

    await repo.fetch_for_posters(["poster-1", "poster-2"], limit_per_poster=4)

    query, poster_ids, limit_per_poster = conn.fetch.await_args.args
    assert "ranked.id" in query
    assert "ranked.duration_seconds" in query
    assert "WHERE rn <= $2" in query
    assert poster_ids == ["poster-1", "poster-2"]
    assert limit_per_poster == 4
