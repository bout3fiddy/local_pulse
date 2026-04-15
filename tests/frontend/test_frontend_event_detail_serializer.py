"""Tests for event detail serializers."""

from local_pulse.public_runtime.serializers.event_detail import (
    build_event_detail_from_search_blob,
    build_mock_event_detail,
)

POSTER_ID = "poster-1"
POSTER_URL = "https://cdn.test/poster.jpg"
EVENT_TITLE = "Test Event"
ENCODED_TITLE = "Ruben &amp; Friends"
DECODED_TITLE = "Ruben & Friends"
VENUE_ADDRESS = "Main Street 1"


def test_build_event_detail_from_search_blob_fields() -> None:
    poster_row = {
        "poster_id": POSTER_ID,
        "file_path": "posters/one.jpg",
        "status": "compiled",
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
        poster_url=POSTER_URL,
    )

    assert detail is not None
    assert detail.poster.poster_id == POSTER_ID
    assert detail.poster.ticketing_url == "https://tickets.example.com"
    assert detail.event.title == EVENT_TITLE
    assert detail.event.pricing == {"free": True}


def test_build_event_detail_from_search_blob_surfaces_event_type() -> None:
    poster_row = {
        "poster_id": POSTER_ID,
        "file_path": "posters/one.jpg",
        "status": "compiled",
        "user_provided_urls": None,
        "ticketing_url": None,
        "enriched_at": None,
        "uploaded_by": None,
        "search_blob": {
            "title": EVENT_TITLE,
            "venue_address": VENUE_ADDRESS,
            "event_type": "storytelling",
            "is_recurring": False,
        },
    }

    detail = build_event_detail_from_search_blob(
        poster_row,
        poster_url=POSTER_URL,
    )

    assert detail is not None
    assert detail.event.event_type == "storytelling"


def test_build_event_detail_unescapes_title_from_search_blob() -> None:
    poster_row = {
        "poster_id": POSTER_ID,
        "file_path": "posters/one.jpg",
        "status": "compiled",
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
        poster_url=POSTER_URL,
    )

    assert detail is not None
    assert detail.event.title == DECODED_TITLE


def test_build_event_detail_from_search_blob_participants_fallback() -> None:
    poster_row = {
        "poster_id": "poster-3",
        "file_path": "posters/three.jpg",
        "status": "compiled",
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
        poster_url=POSTER_URL,
    )

    assert detail is not None
    assert detail.event.performers == ["Speaker A", "Host B"]


def test_build_event_detail_poster_tags_from_search_blob() -> None:
    """Poster tags come from search_blob tags via extract_tags."""
    poster_row = {
        "poster_id": POSTER_ID,
        "file_path": "posters/one.jpg",
        "status": "compiled",
        "tags": None,
        "user_provided_urls": None,
        "ticketing_url": None,
        "enriched_at": None,
        "uploaded_by": None,
        "search_blob": {
            "title": EVENT_TITLE,
            "tags": ["techno", "underground"],
            "is_recurring": False,
        },
    }

    detail = build_event_detail_from_search_blob(
        poster_row,
        poster_url=POSTER_URL,
    )

    assert detail is not None
    assert detail.poster.tags == ["techno", "underground"]
    assert not hasattr(detail.poster, "atmosphere_tags")
    assert not hasattr(detail.poster, "overall_theme")


def test_build_event_detail_poster_tags_fallback_to_row() -> None:
    """When search_blob has no tags, fall back to row tags."""
    poster_row = {
        "poster_id": POSTER_ID,
        "file_path": "posters/one.jpg",
        "status": "compiled",
        "tags": ["from-row"],
        "user_provided_urls": None,
        "ticketing_url": None,
        "enriched_at": None,
        "uploaded_by": None,
        "search_blob": {
            "title": EVENT_TITLE,
            "is_recurring": False,
        },
    }

    detail = build_event_detail_from_search_blob(
        poster_row,
        poster_url=POSTER_URL,
    )

    assert detail is not None
    assert detail.poster.tags == ["from-row"]


def test_build_event_detail_event_tags_from_row() -> None:
    """Event tags come from the event row, not search_blob."""
    poster_row = {
        "poster_id": POSTER_ID,
        "file_path": "posters/one.jpg",
        "status": "compiled",
        "user_provided_urls": None,
        "ticketing_url": None,
        "enriched_at": None,
        "uploaded_by": None,
        "tags": ["techno", "club"],
        "search_blob": {
            "title": EVENT_TITLE,
            "is_recurring": False,
        },
    }

    detail = build_event_detail_from_search_blob(
        poster_row,
        poster_url=POSTER_URL,
    )

    assert detail is not None
    assert detail.event.tags == ["techno", "club"]
    assert not hasattr(detail.event, "genre_tags")
    assert not hasattr(detail.event, "vibe_tags")
    assert not hasattr(detail.event, "type_tags")
    assert not hasattr(detail.event, "location")


def test_build_mock_event_detail_returns_defaults() -> None:
    detail = build_mock_event_detail(POSTER_ID)

    assert detail.poster.poster_id == POSTER_ID
    assert detail.event.title == "Visual Test Event"
    assert detail.event.event_datetime is not None


def test_build_mock_event_detail_poster_has_tags() -> None:
    """Mock poster uses tags (not atmosphere_tags)."""
    detail = build_mock_event_detail(POSTER_ID)

    assert detail.poster.tags == ["electronic", "dance"]
    assert not hasattr(detail.poster, "atmosphere_tags")
    assert not hasattr(detail.poster, "overall_theme")


def test_build_event_detail_surfaces_event_datetime_ranges_from_row() -> None:
    """event_datetime_ranges column value from the joined events row is exposed."""
    ranges = [
        {"start": "2026-05-23T23:00:00+00:00", "stop": "2026-05-24T06:00:00+00:00"},
        {"start": "2026-05-24T23:00:00+00:00", "stop": "2026-05-25T06:00:00+00:00"},
    ]
    poster_row = {
        "poster_id": POSTER_ID,
        "file_path": "posters/one.jpg",
        "status": "compiled",
        "user_provided_urls": None,
        "ticketing_url": None,
        "enriched_at": None,
        "uploaded_by": None,
        "event_datetime_ranges": ranges,
        "search_blob": {
            "title": EVENT_TITLE,
            "is_recurring": False,
        },
    }

    detail = build_event_detail_from_search_blob(
        poster_row,
        poster_url=POSTER_URL,
    )

    assert detail is not None
    assert detail.event.event_datetime_ranges == ranges


def test_build_event_detail_handles_event_datetime_ranges_as_json_string() -> None:
    """asyncpg can surface JSONB as string; parser should decode it."""
    import json as _json

    ranges = [{"start": "2026-05-23T23:00:00+00:00", "stop": None}]
    poster_row = {
        "poster_id": POSTER_ID,
        "file_path": "posters/one.jpg",
        "status": "compiled",
        "user_provided_urls": None,
        "ticketing_url": None,
        "enriched_at": None,
        "uploaded_by": None,
        "event_datetime_ranges": _json.dumps(ranges),
        "search_blob": {
            "title": EVENT_TITLE,
            "is_recurring": False,
        },
    }

    detail = build_event_detail_from_search_blob(
        poster_row,
        poster_url=POSTER_URL,
    )

    assert detail is not None
    assert detail.event.event_datetime_ranges == ranges


def test_build_event_detail_without_ranges_is_none() -> None:
    """Old events with no ranges column still work — field is None, no crash."""
    poster_row = {
        "poster_id": POSTER_ID,
        "file_path": "posters/one.jpg",
        "status": "compiled",
        "user_provided_urls": None,
        "ticketing_url": None,
        "enriched_at": None,
        "uploaded_by": None,
        "event_datetime_ranges": None,
        "search_blob": {
            "title": EVENT_TITLE,
            "is_recurring": False,
        },
    }

    detail = build_event_detail_from_search_blob(
        poster_row,
        poster_url=POSTER_URL,
    )

    assert detail is not None
    assert detail.event.event_datetime_ranges is None
