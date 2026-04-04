"""Tests for event detail serializers."""

from local_pulse.public_runtime.models import Entity
from local_pulse.public_runtime.serializers.event_detail import (
    _build_entities,
    _split_venues_and_performers,
    build_event_detail_from_search_blob,
    build_mock_event_detail,
)

POSTER_ID = "poster-1"
POSTER_URL = "https://cdn.test/poster.jpg"
EVENT_TITLE = "Test Event"
ENCODED_TITLE = "Ruben &amp; Friends"
DECODED_TITLE = "Ruben & Friends"
VENUE_ADDRESS = "Main Street 1"
DESCRIPTION_TEXT = "Short bio"
SPOTIFY_URL = "https://spotify.test/artist"
CONFIDENCE_HIGH = 0.9
CONFIDENCE_LOW = 0.1
CONFIDENCE_MEDIUM = 0.2
PERFORMER_PRIMARY = "DJ Echo"
PERFORMER_SECONDARY = "DJ Echo"
VENUE_ENTITY_NAME = "Venue X"
SPOTIFY_EMPTY = {"url": "", "top_tracks": [], "albums": [], "followers": 0, "popularity": 0}


def test_build_event_detail_from_search_blob_fields() -> None:
    poster_row = {
        "poster_id": POSTER_ID,
        "file_path": "posters/one.jpg",
        "status": "compiled",
        "poster_text": None,
        "overall_theme": None,
        "visual_style": None,
        "atmosphere": None,
        "target_audience": None,
        "audience_tags": None,
        "website_url": None,
        "website_source": None,
        "user_provided_urls": None,
        "ticketing_url": None,
        "enriched_at": None,
        "uploaded_by": None,
        "search_blob": {
            "title": EVENT_TITLE,
            "venue_address": VENUE_ADDRESS,
            "artists": ["DJ Test"],
            "pricing": "free",
            "ticketing_url": "https://tickets.example.com",
            "is_recurring": False,
        },
    }

    detail = build_event_detail_from_search_blob(
        poster_row,
        [],
        poster_url=POSTER_URL,
    )

    assert detail is not None
    assert detail.poster.poster_id == POSTER_ID
    assert detail.poster.ticketing_url == "https://tickets.example.com"
    assert detail.event.title == EVENT_TITLE
    assert detail.event.location == VENUE_ADDRESS
    assert detail.event.pricing == {"free": True}


def test_build_event_detail_unescapes_title_from_search_blob() -> None:
    poster_row = {
        "poster_id": POSTER_ID,
        "file_path": "posters/one.jpg",
        "status": "compiled",
        "poster_text": None,
        "overall_theme": None,
        "visual_style": None,
        "atmosphere": None,
        "target_audience": None,
        "audience_tags": None,
        "website_url": None,
        "website_source": None,
        "user_provided_urls": None,
        "ticketing_url": None,
        "enriched_at": None,
        "uploaded_by": None,
        "search_blob": {
            "title": ENCODED_TITLE,
            "venue_address": VENUE_ADDRESS,
            "artists": ["DJ Test"],
            "pricing": "free",
            "is_recurring": False,
        },
    }

    detail = build_event_detail_from_search_blob(
        poster_row,
        [],
        poster_url=POSTER_URL,
    )

    assert detail is not None
    assert detail.event.title == DECODED_TITLE


def test_build_event_detail_from_search_blob_participants_fallback() -> None:
    poster_row = {
        "poster_id": "poster-3",
        "file_path": "posters/three.jpg",
        "status": "compiled",
        "poster_text": None,
        "overall_theme": None,
        "visual_style": None,
        "atmosphere": None,
        "target_audience": None,
        "audience_tags": None,
        "website_url": None,
        "website_source": None,
        "user_provided_urls": None,
        "ticketing_url": None,
        "enriched_at": None,
        "uploaded_by": None,
        "search_blob": {
            "title": "Talk Night",
            "venue_address": "Main Street 2",
            "participants": ["Speaker A", "Host B"],
            "is_recurring": False,
        },
    }

    detail = build_event_detail_from_search_blob(
        poster_row,
        [],
        poster_url=POSTER_URL,
    )

    assert detail is not None
    assert detail.event.performers == ["Speaker A", "Host B"]


def test_build_mock_event_detail_returns_defaults() -> None:
    detail = build_mock_event_detail(POSTER_ID)

    assert detail.poster.poster_id == POSTER_ID
    assert detail.event.title == "Visual Test Event"
    assert detail.event.event_datetime is not None


def test_build_entities_filters_empty_spotify_payload() -> None:
    entity_rows = [
        {
            "entity_id": "entity-1",
            "name": PERFORMER_PRIMARY,
            "entity_type": "Performer",
            "confidence": CONFIDENCE_LOW,
            "is_musical": True,
            "description": None,
            "event_role": None,
            "social_media_text": None,
            "google_places_text": None,
            "spotify_text": SPOTIFY_EMPTY,
            "google_kg_text": None,
            "enriched_at": None,
        }
    ]

    entities = _build_entities(entity_rows)

    assert entities[0].spotify is None


def test_split_venues_and_performers_prefers_richer_entity() -> None:
    venue = Entity(
        entity_id="venue-1",
        name=VENUE_ENTITY_NAME,
        entity_type="Venue",
        confidence=CONFIDENCE_HIGH,
    )
    performer_low = Entity(
        entity_id="perf-1",
        name=PERFORMER_PRIMARY,
        entity_type="Performer",
        confidence=CONFIDENCE_LOW,
    )
    performer_high = Entity(
        entity_id="perf-2",
        name=PERFORMER_SECONDARY,
        entity_type="Performer",
        confidence=CONFIDENCE_MEDIUM,
        description=DESCRIPTION_TEXT,
        spotify={"url": SPOTIFY_URL},
    )

    venues, performers = _split_venues_and_performers([venue, performer_low, performer_high])

    assert venues[0].name == VENUE_ENTITY_NAME
    assert len(performers) == 1
    assert performers[0].description == DESCRIPTION_TEXT
