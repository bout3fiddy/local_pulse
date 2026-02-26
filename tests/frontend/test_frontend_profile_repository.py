"""Tests for ProfileRepository behavior."""

from contextlib import asynccontextmanager
from unittest.mock import AsyncMock

import pytest

from local_pulse.public_runtime.repositories.profile_repository import ProfileRepository

USER_ID = "user-123"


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
def repo(conn: AsyncMock) -> ProfileRepository:
    return ProfileRepository(DummyPool(conn))


@pytest.mark.asyncio
async def test_fetch_profile_returns_dict(repo: ProfileRepository, conn: AsyncMock) -> None:
    conn.fetchrow = AsyncMock(return_value={"id": USER_ID})

    result = await repo.fetch_profile(USER_ID)

    assert result == {"id": USER_ID}


@pytest.mark.asyncio
async def test_fetch_profile_returns_none(repo: ProfileRepository, conn: AsyncMock) -> None:
    conn.fetchrow = AsyncMock(return_value=None)

    assert await repo.fetch_profile(USER_ID) is None


@pytest.mark.asyncio
async def test_upsert_profile_skips_avatar_when_unset(
    repo: ProfileRepository, conn: AsyncMock
) -> None:
    conn.fetchrow = AsyncMock(return_value={"id": USER_ID})

    result = await repo.upsert_profile(USER_ID, "user@example.com", display_name="User")

    args = conn.fetchrow.await_args.args
    assert "avatar_url" not in args[0]
    assert "COALESCE($4, user_profiles.onboarding_prompted_at)" in args[0]
    assert args[1:] == (USER_ID, "user@example.com", "User", None)
    assert result == {"id": USER_ID}


@pytest.mark.asyncio
async def test_upsert_profile_sets_avatar_when_provided(
    repo: ProfileRepository, conn: AsyncMock
) -> None:
    conn.fetchrow = AsyncMock(return_value={"id": USER_ID})

    result = await repo.upsert_profile(
        USER_ID,
        "user@example.com",
        display_name="User",
        avatar_url="/avatars/user.png",
    )

    args = conn.fetchrow.await_args.args
    assert "avatar_url = $4" in args[0]
    assert "COALESCE($5, user_profiles.onboarding_prompted_at)" in args[0]
    assert args[1:] == (USER_ID, "user@example.com", "User", "/avatars/user.png", None)
    assert result == {"id": USER_ID}


@pytest.mark.asyncio
async def test_upsert_profile_clears_avatar_when_explicit_none(
    repo: ProfileRepository, conn: AsyncMock
) -> None:
    conn.fetchrow = AsyncMock(return_value={"id": USER_ID})

    result = await repo.upsert_profile(
        USER_ID,
        "user@example.com",
        display_name="User",
        avatar_url=None,
    )

    args = conn.fetchrow.await_args.args
    assert "avatar_url = $4" in args[0]
    assert args[1:] == (USER_ID, "user@example.com", "User", None, None)
    assert result == {"id": USER_ID}
