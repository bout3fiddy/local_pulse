"""Tests for the CLI edit surface routes."""

import json
import os
from unittest.mock import AsyncMock, MagicMock

os.environ.setdefault("DATABASE_URL", "postgresql://user:pass@localhost:5432/localpulse")
os.environ.setdefault("VISUAL_TEST_MODE", "true")

import pytest
from fastapi import HTTPException

from local_pulse.public_runtime.api import cli_edit_routes

POSTER_ID = "00000000-0000-0000-0000-000000000001"
USER_EMAIL = "owner@example.com"


def _mock_poster_metadata(*, status: str = "compiled") -> dict:
    return {
        "poster_id": POSTER_ID,
        "uploaded_by": USER_EMAIL,
        "status": status,
        "search_blob": {"venue_city": "Amsterdam", "event_type": "club night"},
    }


def _mock_event_detail():
    """Return a minimal EventDetail-like object for serialize_event_detail."""
    from local_pulse.public_runtime.models import PosterMedia

    poster = MagicMock(
        poster_id=POSTER_ID,
        file_path="gs://bucket/poster.jpg",
        status="compiled",
        tags=["dark", "intense"],
        ticketing_url="https://tickets.example.com",
        # Legacy fields the serializer still reads (kept for compat)
        overall_theme=None,
        atmosphere_tags=None,
        poster_text=None,
        visual_style=None,
        atmosphere=None,
        target_audience=None,
        audience_tags=None,
        website_url=None,
        website_source=None,
        user_provided_urls=None,
        vision_status=None,
        vision_completed_at=None,
        enriched_at=None,
        uploaded_by=None,
    )
    event = MagicMock(
        event_id="evt-1",
        title="Test Event",
        description="A great event",
        schedule=None,
        event_datetime=None,
        event_datetimes=None,
        performers=None,
        pricing=None,
        event_page_url=None,
        is_recurring=False,
        recurrence_pattern=None,
        is_cancelled=False,
        is_sold_out=False,
        is_postponed=False,
        is_multi_day=False,
        is_series_instance=False,
        series_name=None,
        event_type=None,
        description_paragraphs=["A great event"],
        tags=["techno"],
        lineup_text="DJ A, DJ B",
        embed_urls=None,
    )
    media = PosterMedia(
        id="media-1",
        poster_id=POSTER_ID,
        media_type="image",
        sort_order=0,
        is_primary=True,
        media_url="https://cdn.example.com/img.jpg",
    )
    detail = MagicMock()
    detail.poster = poster
    detail.event = event
    detail.performers = []
    detail.venue = None
    detail.poster_url = "https://cdn.example.com/poster.jpg"
    detail.poster_media = [media]
    detail.venue_name = None
    detail.venue_city = None
    detail.venue_maps_url = None
    return detail


@pytest.mark.asyncio
async def test_editable_returns_event_fields(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        cli_edit_routes.db, "get_poster_metadata", AsyncMock(return_value=_mock_poster_metadata())
    )
    monkeypatch.setattr(
        cli_edit_routes.db, "get_event_detail", AsyncMock(return_value=_mock_event_detail())
    )

    response = await cli_edit_routes.get_cli_event_editable(POSTER_ID, user_email=USER_EMAIL)

    assert response.status_code == 200
    body = json.loads(response.body)
    assert body["poster_id"] == POSTER_ID

    event = body["event"]
    assert event["title"] == "Test Event"
    assert event["description"] == "A great event"
    assert event["ticketing_url"] == "https://tickets.example.com"
    # Dropped fields should not appear in the editable surface
    assert "genre_tags" not in event
    assert "vibe_tags" not in event
    assert "type_tags" not in event
    assert "atmosphere_tags" not in event
    assert "overall_theme" not in event
    assert "location" not in event
    # Blob-only fields
    assert event["venue_city"] == "Amsterdam"
    assert event["event_type"] == "club night"


@pytest.mark.asyncio
async def test_editable_returns_media(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        cli_edit_routes.db, "get_poster_metadata", AsyncMock(return_value=_mock_poster_metadata())
    )
    monkeypatch.setattr(
        cli_edit_routes.db, "get_event_detail", AsyncMock(return_value=_mock_event_detail())
    )

    response = await cli_edit_routes.get_cli_event_editable(POSTER_ID, user_email=USER_EMAIL)

    body = json.loads(response.body)
    media = body["media"]
    assert len(media) == 1
    assert media[0]["media_type"] == "image"
    assert media[0]["is_primary"] is True


@pytest.mark.asyncio
async def test_editable_returns_endpoints(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        cli_edit_routes.db, "get_poster_metadata", AsyncMock(return_value=_mock_poster_metadata())
    )
    monkeypatch.setattr(
        cli_edit_routes.db, "get_event_detail", AsyncMock(return_value=_mock_event_detail())
    )

    response = await cli_edit_routes.get_cli_event_editable(POSTER_ID, user_email=USER_EMAIL)

    body = json.loads(response.body)
    endpoints = body["endpoints"]
    assert "patch_event" in endpoints
    assert "patch_entity" not in endpoints
    assert "add_entity" not in endpoints
    assert "remove_entity" not in endpoints
    assert POSTER_ID in endpoints["patch_event"]


@pytest.mark.asyncio
async def test_editable_rejects_non_owner(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        cli_edit_routes.db,
        "get_poster_metadata",
        AsyncMock(return_value=_mock_poster_metadata()),
    )

    with pytest.raises(HTTPException) as exc_info:
        await cli_edit_routes.get_cli_event_editable(POSTER_ID, user_email="intruder@example.com")

    assert exc_info.value.status_code == 403


@pytest.mark.asyncio
async def test_editable_returns_400_for_invalid_poster_id() -> None:
    with pytest.raises(HTTPException) as exc_info:
        await cli_edit_routes.get_cli_event_editable("missing-id", user_email=USER_EMAIL)

    assert exc_info.value.status_code == 400


@pytest.mark.asyncio
async def test_editable_returns_404_for_missing_poster(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli_edit_routes.db, "get_poster_metadata", AsyncMock(return_value=None))

    with pytest.raises(HTTPException) as exc_info:
        await cli_edit_routes.get_cli_event_editable(
            "00000000-0000-0000-0000-000000000099", user_email=USER_EMAIL
        )

    assert exc_info.value.status_code == 404


@pytest.mark.asyncio
async def test_editable_rejects_non_publishable_status(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        cli_edit_routes.db,
        "get_poster_metadata",
        AsyncMock(return_value=_mock_poster_metadata(status="processing")),
    )

    with pytest.raises(HTTPException) as exc_info:
        await cli_edit_routes.get_cli_event_editable(POSTER_ID, user_email=USER_EMAIL)

    assert exc_info.value.status_code == 409


def test_event_editable_keys_contains_tags() -> None:
    """tags should be in the event editable keys."""
    assert "tags" in cli_edit_routes._EVENT_EDITABLE_KEYS


def test_event_editable_keys_omits_dropped_fields() -> None:
    """Dropped fields should not be in the editable surface."""
    for field in ("location", "genre_tags", "vibe_tags", "type_tags"):
        assert field not in cli_edit_routes._EVENT_EDITABLE_KEYS


def test_poster_editable_keys_omits_dropped_fields() -> None:
    """atmosphere_tags and overall_theme were removed from poster editable keys."""
    assert "atmosphere_tags" not in cli_edit_routes._POSTER_EDITABLE_KEYS
    assert "overall_theme" not in cli_edit_routes._POSTER_EDITABLE_KEYS
    assert "ticketing_url" in cli_edit_routes._POSTER_EDITABLE_KEYS
