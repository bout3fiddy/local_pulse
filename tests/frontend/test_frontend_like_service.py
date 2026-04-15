"""Tests for the LikeService wrapper around LikeRepository."""

import os
from unittest.mock import AsyncMock, MagicMock

TEST_DATABASE_URL = "postgresql://test-user:test-pass@localhost:5432/test"
os.environ.setdefault("DATABASE_URL", TEST_DATABASE_URL)

import pytest

from local_pulse.public_runtime.services.like_service import LikeService


def _make_service(like_repo: MagicMock) -> LikeService:
    return LikeService(repo=like_repo)


@pytest.mark.asyncio
async def test_toggle_like_inserts_when_not_liked() -> None:
    like_repo = MagicMock()
    like_repo.toggle_like = AsyncMock(return_value=(True, {"poster_id": "p1"}))

    service = _make_service(like_repo)
    liked, record = await service.toggle_like("user-1", "p1")

    assert liked is True
    assert record == {"poster_id": "p1"}


@pytest.mark.asyncio
async def test_toggle_like_deletes_when_liked() -> None:
    like_repo = MagicMock()
    like_repo.toggle_like = AsyncMock(return_value=(False, None))

    service = _make_service(like_repo)
    liked, record = await service.toggle_like("user-2", "p2")

    assert liked is False
    assert record is None


@pytest.mark.asyncio
async def test_delete_like_returns_true() -> None:
    like_repo = MagicMock()
    like_repo.delete_like = AsyncMock(return_value=True)

    service = _make_service(like_repo)
    assert await service.delete_like("user-1", "poster-1") is True


@pytest.mark.asyncio
async def test_get_poster_like_count_returns_value() -> None:
    like_repo = MagicMock()
    like_repo.fetch_like_count = AsyncMock(return_value=4)

    service = _make_service(like_repo)
    assert await service.get_poster_like_count("poster-1") == 4


@pytest.mark.asyncio
async def test_get_user_likes_formats_rows() -> None:
    like_repo = MagicMock()
    like_repo.fetch_user_likes = AsyncMock(
        return_value=[
            {
                "poster_id": "p1",
                "search_blob": {
                    "title": "Title",
                    "event_datetime": "2024-01-01",
                    "venue_address": "Addr",
                },
                "liked_at": "2024-01-02",
            }
        ]
    )

    service = _make_service(like_repo)
    results = await service.get_user_likes("user-1")

    assert results == [
        {
            "poster_id": "p1",
            "title": "Title",
            "event_datetime": "2024-01-01",
            "location": "Addr",
            "liked_at": "2024-01-02",
        }
    ]
