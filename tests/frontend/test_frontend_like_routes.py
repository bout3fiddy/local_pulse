"""Tests for like routes."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest

from local_pulse.public_runtime.api import like_routes


@pytest.mark.asyncio
async def test_check_like_returns_count_when_anonymous(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(like_routes.db, "get_poster_like_count", AsyncMock(return_value=3))

    result = await like_routes.check_like("poster-1", user=None)

    assert result == {"liked": False, "count": 3}


@pytest.mark.asyncio
async def test_check_like_returns_status_for_user(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(like_routes.db, "get_poster_like_count", AsyncMock(return_value=5))
    monkeypatch.setattr(like_routes.db, "get_like", AsyncMock(return_value={"id": "like-1"}))

    result = await like_routes.check_like("poster-2", user={"id": "user-1"})

    assert result == {"liked": True, "count": 5}


@pytest.mark.asyncio
async def test_toggle_like_returns_updated_count(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(like_routes.db, "toggle_like", AsyncMock(return_value=(True, {})))
    monkeypatch.setattr(like_routes.db, "get_poster_like_count", AsyncMock(return_value=7))

    result = await like_routes.toggle_like("poster-3", user={"id": "user-9"})

    assert result == {"liked": True, "count": 7}


@pytest.mark.asyncio
async def test_remove_like_returns_deleted(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(like_routes.db, "delete_like", AsyncMock(return_value=True))
    monkeypatch.setattr(like_routes.db, "get_poster_like_count", AsyncMock(return_value=2))

    result = await like_routes.remove_like("poster-4", user={"id": "user-9"})

    assert result == {"deleted": True, "count": 2}


@pytest.mark.asyncio
async def test_batch_like_status_returns_unique_ordered_items(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        like_routes.db,
        "get_like_status_batch",
        AsyncMock(
            return_value={
                "poster-1": {"liked": True, "count": 3},
                "poster-2": {"liked": False, "count": 1},
            }
        ),
    )
    request = like_routes.BatchLikeStatusRequest(poster_ids=["poster-1", "poster-2", "poster-1"])

    result = await like_routes.batch_like_status(request, user={"id": "user-1"})

    assert result == {
        "items": [
            {"poster_id": "poster-1", "liked": True, "count": 3},
            {"poster_id": "poster-2", "liked": False, "count": 1},
        ]
    }
