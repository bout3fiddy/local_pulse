"""Tests for the CLI edit surface routes."""

import json
import os
from unittest.mock import AsyncMock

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
    from local_pulse.public_runtime.models import Entity, Event, EventDetail, Poster, PosterMedia

    poster = Poster(
        poster_id=POSTER_ID,
        file_path="gs://bucket/poster.jpg",
        status="compiled",
        overall_theme="Electronic night",
        atmosphere_tags=["dark", "intense"],
        ticketing_url="https://tickets.example.com",
    )
    event = Event(
        event_id="evt-1",
        title="Test Event",
        description="A great event",
        location="Club XYZ",
        is_cancelled=False,
        is_sold_out=False,
        is_postponed=False,
        description_paragraphs=["A great event"],
        genre_tags=["techno"],
        vibe_tags=["underground"],
        type_tags=["club night"],
        lineup_text="DJ A, DJ B",
    )
    performer = Entity(
        entity_id=42,
        name="DJ Alpha",
        entity_type="artist",
        description="A talented DJ",
        event_role="headliner",
        social_media={"instagram": "https://instagram.com/djalpha"},
    )
    media = PosterMedia(
        id="media-1",
        poster_id=POSTER_ID,
        media_type="image",
        sort_order=0,
        is_primary=True,
        media_url="https://cdn.example.com/img.jpg",
    )
    return EventDetail(
        poster=poster,
        event=event,
        performers=[performer],
        venue=None,
        poster_url="https://cdn.example.com/poster.jpg",
        poster_media=[media],
    )


@pytest.mark.asyncio
async def test_editable_returns_event_fields(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli_edit_routes, "require_poster_owner", AsyncMock())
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
    assert event["genre_tags"] == ["techno"]
    assert event["atmosphere_tags"] == ["dark", "intense"]
    assert event["ticketing_url"] == "https://tickets.example.com"
    assert event["overall_theme"] == "Electronic night"
    # Blob-only fields
    assert event["venue_city"] == "Amsterdam"
    assert event["event_type"] == "club night"


@pytest.mark.asyncio
async def test_editable_returns_entities(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli_edit_routes, "require_poster_owner", AsyncMock())
    monkeypatch.setattr(
        cli_edit_routes.db, "get_poster_metadata", AsyncMock(return_value=_mock_poster_metadata())
    )
    monkeypatch.setattr(
        cli_edit_routes.db, "get_event_detail", AsyncMock(return_value=_mock_event_detail())
    )

    response = await cli_edit_routes.get_cli_event_editable(POSTER_ID, user_email=USER_EMAIL)

    body = json.loads(response.body)
    entities = body["entities"]
    assert len(entities) == 1
    assert entities[0]["name"] == "DJ Alpha"
    assert entities[0]["event_role"] == "headliner"
    assert entities[0]["social_media"]["instagram"] == "https://instagram.com/djalpha"


@pytest.mark.asyncio
async def test_editable_returns_media(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli_edit_routes, "require_poster_owner", AsyncMock())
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
    monkeypatch.setattr(cli_edit_routes, "require_poster_owner", AsyncMock())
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
    assert "patch_entity" in endpoints
    assert POSTER_ID in endpoints["patch_event"]


@pytest.mark.asyncio
async def test_editable_rejects_non_owner(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        cli_edit_routes,
        "require_poster_owner",
        AsyncMock(side_effect=HTTPException(status_code=403, detail="Not the owner")),
    )

    with pytest.raises(HTTPException) as exc_info:
        await cli_edit_routes.get_cli_event_editable(POSTER_ID, user_email="intruder@example.com")

    assert exc_info.value.status_code == 403


@pytest.mark.asyncio
async def test_editable_returns_404_for_missing_poster(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli_edit_routes, "require_poster_owner", AsyncMock())
    monkeypatch.setattr(cli_edit_routes.db, "get_poster_metadata", AsyncMock(return_value=None))

    with pytest.raises(HTTPException) as exc_info:
        await cli_edit_routes.get_cli_event_editable("missing-id", user_email=USER_EMAIL)

    assert exc_info.value.status_code == 404


@pytest.mark.asyncio
async def test_editable_rejects_non_publishable_status(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli_edit_routes, "require_poster_owner", AsyncMock())
    monkeypatch.setattr(
        cli_edit_routes.db,
        "get_poster_metadata",
        AsyncMock(return_value=_mock_poster_metadata(status="processing")),
    )

    with pytest.raises(HTTPException) as exc_info:
        await cli_edit_routes.get_cli_event_editable(POSTER_ID, user_email=USER_EMAIL)

    assert exc_info.value.status_code == 409
