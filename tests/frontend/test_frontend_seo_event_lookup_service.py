"""Tests for shared SEO event slug lookup helper."""

from __future__ import annotations

import os
from unittest.mock import AsyncMock, call, patch

import pytest

TEST_SUPABASE_DATABASE_URL = "postgresql://test-user:test-pass@localhost:5432/test"
os.environ.setdefault("SUPABASE_DATABASE_URL", TEST_SUPABASE_DATABASE_URL)

from local_pulse.public_runtime.services.seo_event_lookup_service import load_event_detail_by_slug


@pytest.mark.asyncio
async def test_load_event_detail_by_slug_returns_city_match_without_fallback() -> None:
    event_detail = object()
    get_event_mock = AsyncMock(return_value=event_detail)

    with patch(
        "local_pulse.public_runtime.services.seo_event_lookup_service.db.get_event_by_slug",
        new=get_event_mock,
    ):
        result = await load_event_detail_by_slug("amsterdam", "test-event--id")

    assert result is event_detail
    assert get_event_mock.await_args_list == [call("amsterdam", "test-event--id")]


@pytest.mark.asyncio
async def test_load_event_detail_by_slug_does_not_fallback_to_blank_city() -> None:
    get_event_mock = AsyncMock(return_value=None)

    with patch(
        "local_pulse.public_runtime.services.seo_event_lookup_service.db.get_event_by_slug",
        new=get_event_mock,
    ):
        result = await load_event_detail_by_slug("city-mismatch", "test-event--id")

    assert result is None
    assert get_event_mock.await_args_list == [
        call("city-mismatch", "test-event--id"),
    ]


@pytest.mark.asyncio
async def test_load_event_detail_by_slug_passes_none_city_without_blank_fallback() -> None:
    get_event_mock = AsyncMock(return_value=None)

    with patch(
        "local_pulse.public_runtime.services.seo_event_lookup_service.db.get_event_by_slug",
        new=get_event_mock,
    ):
        result = await load_event_detail_by_slug(None, "test-event--id")

    assert result is None
    assert get_event_mock.await_args_list == [call(None, "test-event--id")]


@pytest.mark.asyncio
async def test_load_event_detail_by_slug_normalizes_city_slug() -> None:
    get_event_mock = AsyncMock(return_value=None)

    with patch(
        "local_pulse.public_runtime.services.seo_event_lookup_service.db.get_event_by_slug",
        new=get_event_mock,
    ):
        result = await load_event_detail_by_slug("  New York  ", "test-event--id")

    assert result is None
    assert get_event_mock.await_args_list == [call("new-york", "test-event--id")]


@pytest.mark.asyncio
async def test_load_event_detail_by_slug_returns_none_when_not_found() -> None:
    get_event_mock = AsyncMock(return_value=None)

    with patch(
        "local_pulse.public_runtime.services.seo_event_lookup_service.db.get_event_by_slug",
        new=get_event_mock,
    ):
        result = await load_event_detail_by_slug("amsterdam", "missing-event--id")

    assert result is None
