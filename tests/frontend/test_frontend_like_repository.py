"""Tests for LikeRepository database operations."""

from contextlib import asynccontextmanager
from unittest.mock import AsyncMock

import pytest

from local_pulse.public_runtime.constants import MAX_USER_LIKES
from local_pulse.public_runtime.repositories.like_repository import LikeRepository

POSTER_ID = "poster-1"
USER_ID = "user-1"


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
def repo(conn: AsyncMock) -> LikeRepository:
    return LikeRepository(DummyPool(conn))


@pytest.mark.asyncio
async def test_fetch_like_returns_dict(repo: LikeRepository, conn: AsyncMock) -> None:
    conn.fetchrow = AsyncMock(return_value={"poster_id": POSTER_ID})

    result = await repo.fetch_like(USER_ID, POSTER_ID)

    assert result == {"poster_id": POSTER_ID}


@pytest.mark.asyncio
async def test_fetch_like_returns_none_when_missing(
    repo: LikeRepository, conn: AsyncMock
) -> None:
    conn.fetchrow = AsyncMock(return_value=None)

    assert await repo.fetch_like(USER_ID, POSTER_ID) is None


@pytest.mark.asyncio
async def test_create_like_returns_dict(repo: LikeRepository, conn: AsyncMock) -> None:
    conn.fetchrow = AsyncMock(return_value={"poster_id": POSTER_ID})

    result = await repo.create_like(USER_ID, POSTER_ID)

    assert result == {"poster_id": POSTER_ID}


@pytest.mark.asyncio
async def test_toggle_like_returns_false_when_no_row(
    repo: LikeRepository, conn: AsyncMock
) -> None:
    conn.fetchrow = AsyncMock(return_value=None)

    liked, record = await repo.toggle_like(USER_ID, POSTER_ID)

    assert liked is False
    assert record is None


@pytest.mark.asyncio
async def test_toggle_like_returns_row(repo: LikeRepository, conn: AsyncMock) -> None:
    conn.fetchrow = AsyncMock(return_value={"liked": True, "like_record": {"id": 1}})

    liked, record = await repo.toggle_like(USER_ID, POSTER_ID)

    assert liked is True
    assert record == {"id": 1}


@pytest.mark.asyncio
async def test_delete_like_returns_true_on_delete(repo: LikeRepository, conn: AsyncMock) -> None:
    conn.execute = AsyncMock(return_value="DELETE 1")

    assert await repo.delete_like(USER_ID, POSTER_ID) is True


@pytest.mark.asyncio
async def test_fetch_user_likes_uses_limit(repo: LikeRepository, conn: AsyncMock) -> None:
    conn.fetch = AsyncMock(return_value=[])

    await repo.fetch_user_likes(USER_ID)

    args = conn.fetch.await_args.args
    assert args[1:] == (USER_ID, MAX_USER_LIKES)


@pytest.mark.asyncio
async def test_fetch_like_count_returns_int(repo: LikeRepository, conn: AsyncMock) -> None:
    conn.fetchval = AsyncMock(return_value=3)

    assert await repo.fetch_like_count(POSTER_ID) == 3
