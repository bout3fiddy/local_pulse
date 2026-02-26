"""Tests for PosterRepository operations."""

from contextlib import asynccontextmanager
from unittest.mock import AsyncMock

import pytest

from local_pulse.public_runtime.constants import CONFIDENCE_THRESHOLD, POSTER_DELETE_QUERIES, POSTER_LOOKUP_LIMIT
from local_pulse.public_runtime.repositories.poster_repository import PosterRepository

POSTER_ID = "poster-1"


class DummyConn:
    def __init__(self) -> None:
        self.fetchrow = AsyncMock()
        self.execute = AsyncMock()

    @asynccontextmanager
    async def transaction(self):
        yield self


class DummyPool:
    def __init__(self, conn: DummyConn) -> None:
        self._conn = conn

    @asynccontextmanager
    async def acquire(self):
        yield self._conn


@pytest.mark.asyncio
async def test_fetch_metadata_returns_dict() -> None:
    conn = DummyConn()
    conn.fetchrow = AsyncMock(return_value={"poster_id": POSTER_ID})
    repo = PosterRepository(DummyPool(conn))

    result = await repo.fetch_metadata(POSTER_ID)

    args = conn.fetchrow.await_args.args
    assert args[1:] == (POSTER_ID, POSTER_LOOKUP_LIMIT, CONFIDENCE_THRESHOLD)
    assert result == {"poster_id": POSTER_ID}


@pytest.mark.asyncio
async def test_fetch_metadata_returns_none() -> None:
    conn = DummyConn()
    conn.fetchrow = AsyncMock(return_value=None)
    repo = PosterRepository(DummyPool(conn))

    assert await repo.fetch_metadata(POSTER_ID) is None


@pytest.mark.asyncio
async def test_delete_poster_executes_all_queries() -> None:
    conn = DummyConn()
    conn.execute = AsyncMock(return_value="DELETE 1")
    repo = PosterRepository(DummyPool(conn))

    result = await repo.delete_poster(POSTER_ID)

    assert result is True
    assert conn.execute.await_count == len(POSTER_DELETE_QUERIES) + 1
