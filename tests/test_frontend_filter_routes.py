"""Tests for frontend filter route caching."""

from __future__ import annotations

import os

from unittest.mock import AsyncMock

import pytest

os.environ.setdefault("SUPABASE_DATABASE_URL", "postgresql://user:pass@localhost:5432/localpulse")
os.environ.setdefault("VISUAL_TEST_MODE", "true")

from apps.frontend.api import filter_routes
from apps.frontend.api import route_constants
from apps.frontend.models import FilterOptions


def _build_filters() -> FilterOptions:
    return FilterOptions(
        cities=["Amsterdam"],
        event_types=["Concert"],
        genres=["Jazz"],
        venues=["Paradiso"],
    )


@pytest.mark.asyncio
async def test_get_filter_options_cached_reuses_value(monkeypatch: pytest.MonkeyPatch) -> None:
    filter_routes._filter_cache = None
    mock_fetch = AsyncMock(return_value=_build_filters())
    monkeypatch.setattr(filter_routes.db, "get_filter_options", mock_fetch)

    first = await filter_routes._get_filter_options_cached(bust=False)
    second = await filter_routes._get_filter_options_cached(bust=False)

    assert first == second
    assert mock_fetch.await_count == 1

    filter_routes._filter_cache = None


@pytest.mark.asyncio
async def test_get_filter_options_cached_busts_when_requested(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    filter_routes._filter_cache = None
    mock_fetch = AsyncMock(return_value=_build_filters())
    monkeypatch.setattr(filter_routes.db, "get_filter_options", mock_fetch)

    await filter_routes._get_filter_options_cached(bust=False)
    await filter_routes._get_filter_options_cached(bust=True)

    assert mock_fetch.await_count == 2

    filter_routes._filter_cache = None


@pytest.mark.asyncio
async def test_get_filter_options_cached_refreshes_expired_entry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mock_fetch = AsyncMock(return_value=_build_filters())
    monkeypatch.setattr(filter_routes.db, "get_filter_options", mock_fetch)

    filter_routes._filter_cache = filter_routes.FilterCacheEntry(
        value=_build_filters(),
        expires_at=0.0,
    )

    await filter_routes._get_filter_options_cached(bust=False)

    assert mock_fetch.await_count == 1

    filter_routes._filter_cache = None


@pytest.mark.asyncio
async def test_get_spa_filter_options_uses_cache(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify that the endpoint uses the caching function instead of direct db call."""
    filter_routes._filter_cache = None


@pytest.mark.asyncio
async def test_get_spa_filter_options_sets_cache_control(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    filter_routes._filter_cache = None
    mock_fetch = AsyncMock(return_value=_build_filters())
    monkeypatch.setattr(filter_routes.db, "get_filter_options", mock_fetch)

    response = await filter_routes.get_spa_filter_options()

    expected = route_constants.build_cache_control(
        route_constants.FILTERS_CACHE_MAX_AGE_SECONDS,
        route_constants.FILTERS_CACHE_SWR_SECONDS,
    )
    assert response.headers.get("Cache-Control") == expected

    filter_routes._filter_cache = None
    mock_fetch = AsyncMock(return_value=_build_filters())
    monkeypatch.setattr(filter_routes.db, "get_filter_options", mock_fetch)

    # Call the endpoint twice
    response1 = await filter_routes.get_spa_filter_options()
    response2 = await filter_routes.get_spa_filter_options()

    # Should only fetch from DB once due to caching
    assert mock_fetch.await_count == 1
    assert response1.status_code == 200
    assert response2.status_code == 200

    filter_routes._filter_cache = None
