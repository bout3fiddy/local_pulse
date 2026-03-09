"""Tests for SEO data contract routes consumed by SSR renderers."""


import json
import os
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, call, patch

import pytest
from fastapi import HTTPException

TEST_DATABASE_URL = "postgresql://test-user:test-pass@localhost:5432/test"
os.environ.setdefault("DATABASE_URL", TEST_DATABASE_URL)

from local_pulse.public_runtime.api.route_constants import SEO_CACHE_CONTROL
from local_pulse.public_runtime.api.seo_data_routes import get_seo_event_by_slug
from local_pulse.public_runtime.api.seo_routes import EXPIRED_EVENT_GRACE_DAYS


def _future_event_detail() -> SimpleNamespace:
    """Build a non-expired event detail stub."""
    future_dt = datetime.now(timezone.utc) + timedelta(days=30)
    return SimpleNamespace(event=SimpleNamespace(event_datetime=future_dt, event_datetimes=None))


@pytest.mark.asyncio
async def test_get_seo_event_by_slug_returns_payload_and_cache_headers() -> None:
    event_detail = _future_event_detail()
    metadata = {
        "canonical_path": "/events/amsterdam/e/test-event--id/",
        "canonical_url": "https://example.com/events/amsterdam/e/test-event--id/",
        "title": "Test Event",
    }
    serialized = {"poster": {"poster_id": "id"}}

    with (
        patch(
            "local_pulse.public_runtime.api.seo_data_routes.load_event_detail_by_slug",
            new=AsyncMock(return_value=event_detail),
        ),
        patch(
            "local_pulse.public_runtime.api.seo_data_routes.build_event_page_metadata",
            return_value=metadata,
        ),
        patch(
            "local_pulse.public_runtime.api.seo_data_routes.serialize_event_detail",
            return_value=serialized,
        ),
    ):
        response = await get_seo_event_by_slug("test-event--id", city_slug="amsterdam")

    payload = json.loads(response.body)
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == SEO_CACHE_CONTROL
    assert payload["canonical_path"] == metadata["canonical_path"]
    assert payload["metadata"] == metadata
    assert payload["event_detail"] == serialized


@pytest.mark.asyncio
async def test_get_seo_event_by_slug_uses_city_fallback_lookup() -> None:
    event_detail = _future_event_detail()
    metadata = {
        "canonical_path": "/events/e/test-event--id/",
        "canonical_url": "https://example.com/events/e/test-event--id/",
        "title": "Test Event",
    }
    serialized = {"poster": {"poster_id": "id"}}
    load_event_mock = AsyncMock(return_value=event_detail)

    with (
        patch("local_pulse.public_runtime.api.seo_data_routes.load_event_detail_by_slug", new=load_event_mock),
        patch(
            "local_pulse.public_runtime.api.seo_data_routes.build_event_page_metadata",
            return_value=metadata,
        ),
        patch(
            "local_pulse.public_runtime.api.seo_data_routes.serialize_event_detail",
            return_value=serialized,
        ),
    ):
        response = await get_seo_event_by_slug("test-event--id", city_slug="city-mismatch")

    assert response.status_code == 200
    assert load_event_mock.await_args_list == [call("city-mismatch", "test-event--id")]


@pytest.mark.asyncio
async def test_get_seo_event_by_slug_raises_404_when_missing() -> None:
    with patch(
        "local_pulse.public_runtime.api.seo_data_routes.load_event_detail_by_slug",
        new=AsyncMock(return_value=None),
    ):
        with pytest.raises(HTTPException) as exc_info:
            await get_seo_event_by_slug("missing-event--id", city_slug="amsterdam")

    assert exc_info.value.status_code == 404


@pytest.mark.asyncio
async def test_get_seo_event_by_slug_raises_410_for_expired_event() -> None:
    expired_dt = datetime.now(timezone.utc) - timedelta(days=EXPIRED_EVENT_GRACE_DAYS + 1)
    event_detail = SimpleNamespace(
        event=SimpleNamespace(event_datetime=expired_dt, event_datetimes=None),
    )

    with patch(
        "local_pulse.public_runtime.api.seo_data_routes.load_event_detail_by_slug",
        new=AsyncMock(return_value=event_detail),
    ):
        with pytest.raises(HTTPException) as exc_info:
            await get_seo_event_by_slug("old-event--id", city_slug="amsterdam")

    assert exc_info.value.status_code == 410


@pytest.mark.asyncio
async def test_get_seo_event_by_slug_uses_event_datetimes_for_expiration() -> None:
    expired_dt = datetime.now(timezone.utc) - timedelta(days=EXPIRED_EVENT_GRACE_DAYS + 1)
    event_detail = SimpleNamespace(
        event=SimpleNamespace(event_datetime=None, event_datetimes=[expired_dt]),
    )

    with patch(
        "local_pulse.public_runtime.api.seo_data_routes.load_event_detail_by_slug",
        new=AsyncMock(return_value=event_detail),
    ):
        with pytest.raises(HTTPException) as exc_info:
            await get_seo_event_by_slug("old-event--id", city_slug="amsterdam")

    assert exc_info.value.status_code == 410
