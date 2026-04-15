"""Tests for like routes."""


from unittest.mock import AsyncMock, MagicMock

import pytest

from local_pulse.public_runtime.api import like_routes


def _make_mock_service(**method_returns: object) -> MagicMock:
    """Build a MagicMock LikeService whose async methods return the given values."""
    service = MagicMock()
    for name, value in method_returns.items():
        setattr(service, name, AsyncMock(return_value=value))
    return service


@pytest.mark.asyncio
async def test_check_like_returns_count_when_anonymous() -> None:
    svc = _make_mock_service(get_poster_like_count=3)

    result = await like_routes.check_like("poster-1", user=None, svc=svc)

    assert result == {"liked": False, "count": 3}


@pytest.mark.asyncio
async def test_check_like_returns_status_for_user() -> None:
    svc = _make_mock_service(get_poster_like_count=5, get_like={"id": "like-1"})

    result = await like_routes.check_like("poster-2", user={"id": "user-1"}, svc=svc)

    assert result == {"liked": True, "count": 5}


@pytest.mark.asyncio
async def test_toggle_like_returns_updated_count() -> None:
    svc = _make_mock_service(toggle_like=(True, {}), get_poster_like_count=7)

    result = await like_routes.toggle_like("poster-3", user={"id": "user-9"}, svc=svc)

    assert result == {"liked": True, "count": 7}


@pytest.mark.asyncio
async def test_remove_like_returns_deleted() -> None:
    svc = _make_mock_service(delete_like=True, get_poster_like_count=2)

    result = await like_routes.remove_like("poster-4", user={"id": "user-9"}, svc=svc)

    assert result == {"deleted": True, "count": 2}


@pytest.mark.asyncio
async def test_batch_like_status_returns_unique_ordered_items() -> None:
    svc = _make_mock_service(
        get_like_status_batch={
            "poster-1": {"liked": True, "count": 3},
            "poster-2": {"liked": False, "count": 1},
        }
    )
    request = like_routes.BatchLikeStatusRequest(poster_ids=["poster-1", "poster-2", "poster-1"])

    result = await like_routes.batch_like_status(request, user={"id": "user-1"}, svc=svc)

    assert result == {
        "items": [
            {"poster_id": "poster-1", "liked": True, "count": 3},
            {"poster_id": "poster-2", "liked": False, "count": 1},
        ]
    }
