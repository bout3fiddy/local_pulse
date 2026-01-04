"""Tests for event detail serializers."""

from datetime import datetime, timezone

from apps.frontend.serializers.event_detail import (
    build_event_detail_from_rows,
    build_event_detail_from_search_blob,
)


def test_build_event_detail_from_search_blob_fields() -> None:
    poster_row = {
        "poster_id": "poster-1",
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
            "title": "Test Event",
            "venue_address": "Main Street 1",
            "artists": ["DJ Test"],
            "price": "free",
            "ticketing_url": "https://tickets.example.com",
            "is_recurring": False,
        },
    }

    detail = build_event_detail_from_search_blob(
        poster_row,
        [],
        poster_url="https://cdn.test/poster.jpg",
    )

    assert detail is not None
    assert detail.poster.poster_id == "poster-1"
    assert detail.poster.ticketing_url == "https://tickets.example.com"
    assert detail.event.title == "Test Event"
    assert detail.event.location == "Main Street 1"
    assert detail.event.pricing == {"free": True}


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
        poster_url="https://cdn.test/poster.jpg",
    )

    assert detail is not None
    assert detail.event.performers == ["Speaker A", "Host B"]


def test_build_event_detail_from_rows_fields() -> None:
    event_row = {
        "poster_id": "poster-2",
        "file_path": "posters/two.jpg",
        "status": "compiled",
        "event_id": "event-2",
        "title": "Event Two",
        "description": "desc",
        "schedule": None,
        "event_datetime": datetime(2025, 5, 1, 20, 0, tzinfo=timezone.utc),
        "event_datetimes": [
            datetime(2025, 5, 1, 20, 0, tzinfo=timezone.utc),
            datetime(2025, 5, 2, 20, 0, tzinfo=timezone.utc),
        ],
        "location": "Utrecht",
        "performers": ["Band A"],
        "pricing": {"details": "10"},
        "event_page_url": "https://example.com",
        "is_recurring": False,
        "recurrence_pattern": None,
        "is_multi_day": False,
        "is_series_instance": False,
        "series_name": None,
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
    assert detail.event.title == "Event Two"
    assert detail.event.location == "Utrecht"
    assert detail.event.event_datetimes is not None
    assert len(detail.event.event_datetimes) == 2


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
        "is_series_instance": False,
        "series_name": None,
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
            "spotify_text": None,
            "google_kg_text": None,
            "enriched_at": None,
        },
        {
            "entity_id": "artist-1",
            "name": "The Band",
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
    assert detail.venue.name == "Main Hall"
    assert len(detail.performers) == 1
    assert detail.performers[0].name == "The Band"
