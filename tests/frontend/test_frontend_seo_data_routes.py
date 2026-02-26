"""Tests for SEO data contract routes consumed by SSR renderers."""

from __future__ import annotations

import json
import os
from unittest.mock import AsyncMock, call, patch

import pytest
from fastapi import HTTPException

TEST_SUPABASE_DATABASE_URL = "postgresql://test-user:test-pass@localhost:5432/test"
os.environ.setdefault("SUPABASE_DATABASE_URL", TEST_SUPABASE_DATABASE_URL)

from local_pulse.public_runtime.api.seo_data_routes import SEO_DATA_CACHE_CONTROL, get_seo_event_by_slug


@pytest.mark.asyncio
async def test_get_seo_event_by_slug_returns_payload_and_cache_headers() -> None:
    event_detail = object()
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
    assert response.headers["Cache-Control"] == SEO_DATA_CACHE_CONTROL
    assert payload["canonical_path"] == metadata["canonical_path"]
    assert payload["metadata"] == metadata
    assert payload["event_detail"] == serialized


@pytest.mark.asyncio
async def test_get_seo_event_by_slug_uses_city_fallback_lookup() -> None:
    event_detail = object()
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
