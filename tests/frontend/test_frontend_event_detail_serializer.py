"""Tests for event detail serializers."""

from datetime import datetime, timedelta, timezone

from local_pulse.public_runtime.serializers.event_detail import (
    _build_entities,
    _normalize_datetime,
    _normalize_event_datetimes,
    _split_venues_and_performers,
    build_event_detail_from_rows,
    build_event_detail_from_search_blob,
    build_mock_event_detail,
)
from local_pulse.pipeline.enrichment.constants import SPOTIFY_MIN_FOLLOWERS, SPOTIFY_MIN_POPULARITY
from local_pulse.public_runtime.models import Entity

POSTER_ID = "poster-1"
POSTER_ID_PLACEHOLDER = "poster-pending"
POSTER_URL = "https://cdn.test/poster.jpg"
EVENT_TITLE = "Test Event"
ENCODED_TITLE = "Ruben &amp; Friends"
DECODED_TITLE = "Ruben & Friends"
VENUE_ADDRESS = "Main Street 1"
EVENT_NAME = "Event Two"
VENUE_NAME = "Main Hall"
PERFORMER_NAME = "The Band"
DUPLICATE_PERFORMER = "DJ Echo"
DESCRIPTION_TEXT = "Short bio"
SPOTIFY_URL = "https://spotify.test/artist"
DEFAULT_EVENT_TITLE = "Event Information Pending"
DEFAULT_EVENT_DESCRIPTION = "Event details are being processed."
TEST_YEAR = 2025
TEST_MONTH = 5
TEST_DAY = 1
TEST_DAY_NEXT = 2
TEST_HOUR = 20
TEST_MINUTE = 0
CONFIDENCE_HIGH = 0.9
CONFIDENCE_LOW = 0.1
CONFIDENCE_MEDIUM = 0.2
TEST_DATETIME = datetime(TEST_YEAR, TEST_MONTH, TEST_DAY, TEST_HOUR, TEST_MINUTE)
TEST_DATETIME_TZ = datetime(
    TEST_YEAR,
    TEST_MONTH,
    TEST_DAY,
    TEST_HOUR,
    TEST_MINUTE,
    tzinfo=timezone.utc,
)
DATE_STRING = "2025-01-01"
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
        "compiled_pulse_script": None,
        "search_blob": {
            "title": EVENT_TITLE,
            "venue_address": VENUE_ADDRESS,
            "artists": ["DJ Test"],
            "price": "free",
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
        "compiled_pulse_script": None,
        "search_blob": {
            "title": ENCODED_TITLE,
            "venue_address": VENUE_ADDRESS,
            "artists": ["DJ Test"],
            "price": "free",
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
        "compiled_pulse_script": None,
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


def test_build_event_detail_from_rows_fields() -> None:
    event_row = {
        "poster_id": "poster-2",
        "file_path": "posters/two.jpg",
        "status": "compiled",
        "event_id": "event-2",
        "title": EVENT_NAME,
        "description": "desc",
        "schedule": None,
        "event_datetime": TEST_DATETIME_TZ,
        "event_datetimes": [
            TEST_DATETIME_TZ,
            datetime(TEST_YEAR, TEST_MONTH, TEST_DAY_NEXT, TEST_HOUR, TEST_MINUTE, tzinfo=timezone.utc),
        ],
        "location": "Utrecht",
        "performers": ["Band A"],
        "pricing": {"details": "10"},
        "event_page_url": "https://example.com",
        "is_recurring": False,
        "recurrence_pattern": None,
        "is_multi_day": False,
        "is_cancelled": False,
        "is_sold_out": False,
        "is_postponed": False,
        "poster_text": None,
        "overall_theme": None,
        "visual_style": None,
        "atmosphere": None,
        "atmosphere_tags": None,
        "target_audience": None,
        "audience_tags": None,
        "website_url": None,
        "website_source": None,
        "user_provided_urls": None,
        "ticketing_url": None,
        "enriched_at": None,
        "uploaded_by": None,
        "compiled_pulse_script": None,
    }

    detail = build_event_detail_from_rows(
        event_row,
        [],
        poster_url="https://cdn.test/poster-2.jpg",
    )

    assert detail is not None
    assert detail.poster.poster_id == "poster-2"
    assert detail.event.title == EVENT_NAME
    assert detail.event.location == "Utrecht"
    assert detail.event.event_datetimes is not None
    assert len(detail.event.event_datetimes) == 2


def test_build_event_detail_unescapes_title_from_rows() -> None:
    event_row = {
        "poster_id": "poster-4",
        "file_path": "posters/four.jpg",
        "status": "compiled",
        "event_id": "event-4",
        "title": ENCODED_TITLE,
        "description": "desc",
        "schedule": None,
        "event_datetime": TEST_DATETIME_TZ,
        "event_datetimes": None,
        "location": "Utrecht",
        "performers": ["Band A"],
        "pricing": {"details": "10"},
        "event_page_url": "https://example.com",
        "is_recurring": False,
        "recurrence_pattern": None,
        "is_multi_day": False,
        "is_cancelled": False,
        "is_sold_out": False,
        "is_postponed": False,
        "poster_text": None,
        "overall_theme": None,
        "visual_style": None,
        "atmosphere": None,
        "atmosphere_tags": None,
        "target_audience": None,
        "audience_tags": None,
        "website_url": None,
        "website_source": None,
        "user_provided_urls": None,
        "ticketing_url": None,
        "enriched_at": None,
        "uploaded_by": None,
        "compiled_pulse_script": None,
    }

    detail = build_event_detail_from_rows(
        event_row,
        [],
        poster_url="https://cdn.test/poster-4.jpg",
    )

    assert detail is not None
    assert detail.event.title == DECODED_TITLE


def test_build_event_detail_assigns_venue_and_performers() -> None:
    event_row = {
        "poster_id": "poster-3",
        "file_path": "posters/three.jpg",
        "status": "compiled",
        "event_id": "event-3",
        "title": "Event Three",
        "description": None,
        "schedule": None,
        "event_datetime": None,
        "event_datetimes": None,
        "location": None,
        "performers": None,
        "pricing": None,
        "event_page_url": None,
        "is_recurring": False,
        "recurrence_pattern": None,
        "is_multi_day": False,
        "is_cancelled": False,
        "is_sold_out": False,
        "is_postponed": False,
        "poster_text": None,
        "overall_theme": None,
        "visual_style": None,
        "atmosphere": None,
        "atmosphere_tags": None,
        "target_audience": None,
        "audience_tags": None,
        "website_url": None,
        "website_source": None,
        "user_provided_urls": None,
        "ticketing_url": None,
        "enriched_at": None,
        "uploaded_by": None,
        "compiled_pulse_script": None,
    }

    entity_rows = [
        {
            "entity_id": "venue-1",
            "name": VENUE_NAME,
            "entity_type": "Venue",
            "confidence": CONFIDENCE_HIGH,
            "is_musical": False,
            "description": None,
            "event_role": None,
            "social_media_text": None,
            "google_places_text": None,
            "spotify_text": None,
            "google_kg_text": None,
            "enriched_at": None,
        },
        {
            "entity_id": "artist-1",
            "name": PERFORMER_NAME,
            "entity_type": "Performer",
            "confidence": 0.95,
            "is_musical": True,
            "description": None,
            "event_role": None,
            "social_media_text": None,
            "google_places_text": None,
            "spotify_text": None,
            "google_kg_text": None,
            "enriched_at": None,
        },
    ]

    detail = build_event_detail_from_rows(
        event_row,
        entity_rows,
        poster_url="https://cdn.test/poster-3.jpg",
    )

    assert detail is not None
    assert detail.venue is not None
    assert detail.venue.name == VENUE_NAME
    assert len(detail.performers) == 1


def test_build_mock_event_detail_returns_defaults() -> None:
    detail = build_mock_event_detail(POSTER_ID)

    assert detail.poster.poster_id == POSTER_ID
    assert detail.event.title == "Visual Test Event"
    assert detail.event.event_datetime is not None


def test_build_event_detail_from_rows_normalizes_naive_datetime() -> None:
    event_row = {
        "poster_id": POSTER_ID,
        "file_path": "posters/one.jpg",
        "status": "compiled",
        "event_id": "event-1",
        "title": EVENT_TITLE,
        "description": None,
        "schedule": None,
        "event_datetime": TEST_DATETIME,
        "event_datetimes": [TEST_DATETIME],
        "location": None,
        "performers": None,
        "pricing": None,
        "event_page_url": None,
        "is_recurring": False,
        "recurrence_pattern": None,
        "is_multi_day": False,
        "is_cancelled": False,
        "is_sold_out": False,
        "is_postponed": False,
        "poster_text": None,
        "overall_theme": None,
        "visual_style": None,
        "atmosphere": None,
        "atmosphere_tags": None,
        "target_audience": None,
        "audience_tags": None,
        "website_url": None,
        "website_source": None,
        "user_provided_urls": None,
        "ticketing_url": None,
        "enriched_at": None,
        "uploaded_by": None,
        "compiled_pulse_script": None,
    }

    detail = build_event_detail_from_rows(event_row, [], poster_url=POSTER_URL)

    assert detail is not None
    assert detail.event.event_datetime is not None
    assert detail.event.event_datetime.tzinfo is not None


def test_build_event_detail_from_rows_returns_placeholder_when_missing_fields() -> None:
    event_row = {
        "poster_id": POSTER_ID_PLACEHOLDER,
        "file_path": "posters/pending.jpg",
        "status": "processing",
        "event_id": None,
        "title": None,
        "event_datetime": None,
        "event_datetimes": None,
        "poster_text": None,
        "overall_theme": None,
        "visual_style": None,
        "atmosphere": None,
        "atmosphere_tags": None,
        "target_audience": None,
        "audience_tags": None,
        "website_url": None,
        "website_source": None,
        "user_provided_urls": None,
        "ticketing_url": None,
        "enriched_at": None,
        "uploaded_by": None,
        "compiled_pulse_script": None,
    }

    detail = build_event_detail_from_rows(event_row, [], poster_url=POSTER_URL)

    assert detail.event.title == DEFAULT_EVENT_TITLE
    assert detail.event.description == DEFAULT_EVENT_DESCRIPTION


def test_build_event_detail_filters_spotify_for_venues_and_dedupes() -> None:
    event_row = {
        "poster_id": "poster-4",
        "file_path": "posters/four.jpg",
        "status": "compiled",
        "event_id": "event-4",
        "title": "Event Four",
        "description": None,
        "schedule": None,
        "event_datetime": TEST_DATETIME_TZ,
        "event_datetimes": None,
        "location": None,
        "performers": None,
        "pricing": None,
        "event_page_url": None,
        "is_recurring": False,
        "recurrence_pattern": None,
        "is_multi_day": False,
        "is_cancelled": False,
        "is_sold_out": False,
        "is_postponed": False,
        "poster_text": None,
        "overall_theme": None,
        "visual_style": None,
        "atmosphere": None,
        "atmosphere_tags": None,
        "target_audience": None,
        "audience_tags": None,
        "website_url": None,
        "website_source": None,
        "user_provided_urls": None,
        "ticketing_url": None,
        "enriched_at": None,
        "uploaded_by": None,
        "compiled_pulse_script": None,
    }

    entity_rows = [
        {
            "entity_id": "venue-1",
            "name": "Main Hall",
            "entity_type": "Venue",
            "confidence": 0.9,
            "is_musical": False,
            "description": None,
            "event_role": None,
            "social_media_text": None,
            "google_places_text": None,
            "spotify_text": {
                "url": SPOTIFY_URL,
                "top_tracks": {"tracks": []},
                "albums": {"items": []},
                "followers": {"total": SPOTIFY_MIN_FOLLOWERS},
                "popularity": SPOTIFY_MIN_POPULARITY,
            },
            "google_kg_text": None,
            "enriched_at": None,
        },
        {
            "entity_id": "performer-1",
            "name": DUPLICATE_PERFORMER,
            "entity_type": "Performer",
            "confidence": CONFIDENCE_LOW,
            "is_musical": True,
            "description": None,
            "event_role": None,
            "social_media_text": None,
            "google_places_text": None,
            "spotify_text": None,
            "google_kg_text": None,
            "enriched_at": None,
        },
        {
            "entity_id": "performer-2",
            "name": DUPLICATE_PERFORMER,
            "entity_type": "Performer",
            "confidence": CONFIDENCE_MEDIUM,
            "is_musical": True,
            "description": DESCRIPTION_TEXT,
            "event_role": None,
            "social_media_text": None,
            "google_places_text": None,
            "spotify_text": {"url": SPOTIFY_URL},
            "google_kg_text": None,
            "enriched_at": None,
        },
    ]

    detail = build_event_detail_from_rows(event_row, entity_rows, poster_url=POSTER_URL)

    assert detail.venue is not None
    assert detail.venue.spotify is None
    assert len(detail.performers) == 1
    assert detail.performers[0].description == DESCRIPTION_TEXT
    assert detail.performers[0].name == DUPLICATE_PERFORMER


def test_normalize_datetime_converts_naive_to_timezone() -> None:
    normalized = _normalize_datetime(TEST_DATETIME)

    assert normalized is not None
    assert normalized.tzinfo is not None


def test_normalize_event_datetimes_handles_mixed_values() -> None:
    mixed_values = [TEST_DATETIME, DATE_STRING]

    normalized = _normalize_event_datetimes(mixed_values)

    assert normalized is not None
    assert normalized[0].tzinfo is not None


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
