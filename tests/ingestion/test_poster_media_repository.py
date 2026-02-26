"""Tests for ingestion poster media repository."""

from __future__ import annotations

from contextlib import asynccontextmanager
from unittest.mock import AsyncMock

import pytest

from local_pulse.ingestion.core.poster_media_repository import PosterMediaInsert, PosterMediaRepository


class DummyPool:
    def __init__(self, conn: AsyncMock) -> None:
        self._conn = conn
        self.acquire_calls = 0

    @asynccontextmanager
    async def acquire(self):
        self.acquire_calls += 1
        yield self._conn


@pytest.fixture
def pool_and_conn() -> tuple[DummyPool, AsyncMock]:
    conn = AsyncMock()
    return DummyPool(conn), conn


@pytest.fixture
def sample_item() -> PosterMediaInsert:
    return PosterMediaInsert(
        poster_id="poster-1",
        media_type="image",
        storage_path="accepted/poster-1.jpg",
        preview_path=None,
        sort_order=0,
        is_primary=True,
        width=1200,
        height=1600,
        duration_seconds=None,
    )


@pytest.mark.asyncio
async def test_insert_media_skips_empty_items(pool_and_conn: tuple[DummyPool, AsyncMock]) -> None:
    pool, conn = pool_and_conn
    repo = PosterMediaRepository(pool)

    await repo.insert_media([])

    assert pool.acquire_calls == 0
    conn.executemany.assert_not_called()


@pytest.mark.asyncio
async def test_insert_media_uses_shared_column_spec(
    pool_and_conn: tuple[DummyPool, AsyncMock], sample_item: PosterMediaInsert
) -> None:
    pool, conn = pool_and_conn
    repo = PosterMediaRepository(pool)

    await repo.insert_media([sample_item])

    assert pool.acquire_calls == 1
    query, values = conn.executemany.await_args.args
    assert "INSERT INTO poster_media" in query
    assert "duration_seconds" in query
    assert "VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)" in query
    assert values == [
        (
            "poster-1",
            "image",
            "accepted/poster-1.jpg",
            None,
            0,
            True,
            1200,
            1600,
            None,
        )
    ]


@pytest.mark.asyncio
async def test_insert_media_uses_given_connection(
    pool_and_conn: tuple[DummyPool, AsyncMock], sample_item: PosterMediaInsert
) -> None:
    pool, _ = pool_and_conn
    repo = PosterMediaRepository(pool)
    explicit_conn = AsyncMock()

    await repo.insert_media([sample_item], conn=explicit_conn)

    assert pool.acquire_calls == 0
    explicit_conn.executemany.assert_awaited_once()
