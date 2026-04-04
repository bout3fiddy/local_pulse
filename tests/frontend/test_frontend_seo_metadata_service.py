"""Tests for frontend SEO metadata helpers."""


import json
import os
from datetime import datetime, timezone

TEST_DATABASE_URL = "postgresql://test-user:test-pass@localhost:5432/test"
os.environ.setdefault("DATABASE_URL", TEST_DATABASE_URL)

from local_pulse.public_runtime.models import Entity, Event, EventDetail, Poster, PosterMedia
from local_pulse.public_runtime.services.seo_metadata_service import build_event_page_metadata


def _build_event_detail(
    *,
    performers: list[str] | None,
    title: str = "Test Event",
    description: str | None = "Test description",
    location: str | None = "Amsterdam, Netherlands",
    ticketing_url: str | None = None,
    event_page_url: str | None = None,
    poster_url: str = "https://cdn.test/poster.jpg",
    venue: Entity | None = None,
) -> EventDetail:
    return EventDetail(
        poster=Poster(
            poster_id="poster-1",
            file_path="posters/one.jpg",
            status="compiled",
            poster_text="Poster text",
            ticketing_url=ticketing_url,
        ),
        event=Event(
            event_id="event-1",
            title=title,
            description=description,
            event_datetime=datetime(2026, 1, 1, 20, 0, tzinfo=timezone.utc),
            location=location,
            event_page_url=event_page_url,
            performers=performers,
        ),
        performers=[],
        venue=venue,
        poster_url=poster_url,
        poster_media=[],
    )


def test_build_event_page_metadata_filters_blank_performer_names() -> None:
    metadata = build_event_page_metadata(
        _build_event_detail(performers=[" ", "\t", "  Artist One  ", "Artist Two"])
    )

    assert metadata["performers"] == ["Artist One", "Artist Two"]


def test_build_event_page_metadata_resolves_shared_fallback_fields() -> None:
    metadata = build_event_page_metadata(
        _build_event_detail(
            performers=[" ", "  Artist One  "],
            title="  ",
            description=None,
            location="Leidseplein 1, Amsterdam",
            event_page_url="  https://tickets.test/show  ",
            poster_url="/media/poster.jpg",
        )
    )

    assert metadata["title"] == "Event"
    assert metadata["ticket_url"] == "https://tickets.test/show"
    assert metadata["venue_name"] == "Leidseplein 1, Amsterdam"
    assert metadata["venue_address"] == "Leidseplein 1, Amsterdam"
    assert metadata["image_url"] is not None
    assert metadata["image_url"].endswith("/media/poster.jpg")
    assert metadata["performers"] == ["Artist One"]

    json_ld = json.loads(metadata["json_ld"])
    assert json_ld["name"] == "Event"
    assert json_ld["location"]["name"] == "Leidseplein 1, Amsterdam"
    assert json_ld["location"]["address"] == "Leidseplein 1, Amsterdam"
    assert json_ld["offers"][0]["url"] == "https://tickets.test/show"


def test_build_event_page_metadata_prefers_google_places_venue_fields() -> None:
    venue = Entity(
        entity_id="venue-1",
        name="  Club Local  ",
        entity_type="Venue",
        google_places={
            "address": "  Main Street 1, Amsterdam  ",
            "google_maps_uri": "  https://maps.example/club-local  ",
        },
    )
    metadata = build_event_page_metadata(
        _build_event_detail(
            performers=None,
            ticketing_url=" https://tickets.primary/show ",
            event_page_url="https://tickets.fallback/show",
            venue=venue,
        )
    )

    assert metadata["venue_name"] == "Club Local"
    assert metadata["venue_address"] == "Main Street 1, Amsterdam"
    assert metadata["ticket_url"] == "https://tickets.primary/show"

    json_ld = json.loads(metadata["json_ld"])
    assert json_ld["location"]["name"] == "Club Local"
    assert json_ld["location"]["address"] == "Main Street 1, Amsterdam"
    assert json_ld["location"]["url"] == "https://maps.example/club-local"
    assert json_ld["offers"][0]["url"] == "https://tickets.primary/show"


def test_build_event_page_metadata_includes_image_dimensions_from_poster_media() -> None:
    """Regression: og:image:width/height must be emitted for social-media previews."""
    media = PosterMedia(
        id="media-1",
        poster_id="poster-1",
        media_type="image/jpeg",
        is_primary=True,
        width=1024,
        height=683,
    )
    detail = EventDetail(
        poster=Poster(
            poster_id="poster-1",
            file_path="posters/one.jpg",
            status="compiled",
        ),
        event=Event(
            event_id="event-1",
            title="Test Event",
            event_datetime=datetime(2026, 1, 1, 20, 0, tzinfo=timezone.utc),
            location="Amsterdam",
        ),
        performers=[],
        venue=None,
        poster_url="https://cdn.test/poster.jpg",
        poster_media=[media],
    )
    metadata = build_event_page_metadata(detail)

    assert metadata["image_width"] == 1024
    assert metadata["image_height"] == 683


def test_build_event_page_metadata_no_dimensions_without_poster_media() -> None:
    detail = EventDetail(
        poster=Poster(
            poster_id="poster-1",
            file_path="posters/one.jpg",
            status="compiled",
        ),
        event=Event(
            event_id="event-1",
            title="Test Event",
            event_datetime=datetime(2026, 1, 1, 20, 0, tzinfo=timezone.utc),
            location="Amsterdam",
        ),
        performers=[],
        venue=None,
        poster_url="https://cdn.test/poster.jpg",
        poster_media=[],
    )
    metadata = build_event_page_metadata(detail)

    assert metadata["image_width"] is None
    assert metadata["image_height"] is None
