"""
Tests for IndexingPayload and build_search_blob_from_payload.

Validates the structured indexing path that replaces markdown reparsing.
"""

import pytest

from local_pulse.pipeline.compiler.indexing_payload import (
    IndexingPayload,
    build_indexing_payload,
)
from local_pulse.pipeline.compiler.search_blob import (
    build_search_blob_from_payload,
)

# ---------------------------------------------------------------------------
# IndexingPayload defaults
# ---------------------------------------------------------------------------


class TestIndexingPayloadDefaults:
    """IndexingPayload should initialise with safe default values."""

    def test_defaults_are_empty(self) -> None:
        payload = IndexingPayload()

        assert payload.title is None
        assert payload.event_type is None
        assert payload.date is None
        assert payload.time is None
        assert payload.artists == []
        assert payload.participants == []
        assert payload.tags == []
        assert payload.genre_tags == []
        assert payload.vibe_tags == []
        assert payload.is_recurring is False
        assert payload.is_multi_day is False
        assert payload.venue_name is None
        assert payload.venue_city is None
        assert payload.ticketing_url is None

    def test_frozen_prevents_mutation(self) -> None:
        payload = IndexingPayload(title="Event")

        with pytest.raises(AttributeError):
            payload.title = "Changed"  # type: ignore[misc]


# ---------------------------------------------------------------------------
# build_indexing_payload factory
# ---------------------------------------------------------------------------


class TestBuildIndexingPayload:
    """Tests for the factory function that converts upstream data."""

    def test_extracts_title_from_first_event(self) -> None:
        vision = {"events": [{"title": "Jazz Night"}]}

        payload = build_indexing_payload(vision_result=vision)

        assert payload.title == "Jazz Night"

    def test_extracts_event_type_from_vision_context(self) -> None:
        vision = {"vision_context": {"event_type": "Concert"}}

        payload = build_indexing_payload(vision_result=vision)

        assert payload.event_type == "Concert"

    def test_extracts_performers_from_event(self) -> None:
        vision = {
            "events": [{"title": "Show", "performers": ["DJ Shadow", "Bonobo"]}],
            "entities": [],
        }

        payload = build_indexing_payload(vision_result=vision)

        assert payload.artists == ["DJ Shadow", "Bonobo"]
        assert "DJ Shadow" in payload.participants
        assert "Bonobo" in payload.participants

    def test_extracts_entities_as_participants(self) -> None:
        vision = {
            "events": [{"title": "Show"}],
            "entities": [
                {"name": "Alice", "entity_type": "speaker"},
                {"name": "Bob", "entity_type": "organizer"},
                {"name": "The Venue", "entity_type": "venue"},
            ],
        }

        payload = build_indexing_payload(vision_result=vision)

        assert "Alice" in payload.participants
        assert "Bob" in payload.participants
        assert "The Venue" not in payload.participants

    def test_deduplicates_performers_and_entities(self) -> None:
        vision = {
            "events": [{"title": "Show", "performers": ["DJ Shadow"]}],
            "entities": [{"name": "DJ Shadow", "entity_type": "musical_performer"}],
        }

        payload = build_indexing_payload(vision_result=vision)

        assert payload.artists == ["DJ Shadow"]
        assert payload.participants.count("DJ Shadow") == 1

    def test_extracts_venue_from_venue_data(self) -> None:
        venue_data = {"name": "TivoliVredenburg", "address": "Vredenburgkade 11, 3511 WC Utrecht"}

        payload = build_indexing_payload(venue_data=venue_data)

        assert payload.venue_name == "TivoliVredenburg"
        assert payload.venue_address == "Vredenburgkade 11, 3511 WC Utrecht"
        assert payload.venue_city == "Utrecht"

    def test_falls_back_to_entity_venue(self) -> None:
        vision = {
            "entities": [
                {
                    "name": "Paradiso",
                    "entity_type": "venue",
                    "google_places": {"address": "Weteringschans 6, 1017 SG Amsterdam"},
                },
            ],
        }

        payload = build_indexing_payload(vision_result=vision)

        assert payload.venue_name == "Paradiso"
        assert payload.venue_address == "Weteringschans 6, 1017 SG Amsterdam"
        assert payload.venue_city == "Amsterdam"

    def test_extracts_genre_and_vibe_tags(self) -> None:
        vision = {
            "vision_context": {
                "genre_hints": ["jazz", "fusion"],
                "atmosphere_tags": ["intimate", "sophisticated"],
            },
        }

        payload = build_indexing_payload(vision_result=vision)

        assert payload.genre_tags == ["jazz", "fusion"]
        assert payload.vibe_tags == ["intimate", "sophisticated"]
        assert "jazz" in payload.tags
        assert "intimate" in payload.tags

    def test_extracts_event_type_as_type_tag(self) -> None:
        vision = {"vision_context": {"event_type": "Workshop"}}

        payload = build_indexing_payload(vision_result=vision)

        assert payload.type_tags == ["workshop"]
        assert "workshop" in payload.tags

    def test_extracts_recurrence_from_event(self) -> None:
        vision = {
            "events": [
                {
                    "title": "Weekly Jam",
                    "is_recurring": True,
                    "recurrence_pattern": "every_thursday",
                }
            ],
        }

        payload = build_indexing_payload(vision_result=vision)

        assert payload.is_recurring is True
        assert payload.recurrence_pattern == "every_thursday"

    def test_extracts_pricing(self) -> None:
        vision = {
            "events": [
                {
                    "title": "Concert",
                    "pricing": {"min": 15, "max": 25, "currency": "EUR"},
                }
            ],
        }

        payload = build_indexing_payload(vision_result=vision)

        assert payload.price == "\u20ac15-25"

    def test_extracts_free_pricing(self) -> None:
        vision = {
            "events": [
                {
                    "title": "Concert",
                    "pricing": {"free": True},
                }
            ],
        }

        payload = build_indexing_payload(vision_result=vision)

        assert payload.price == "Free"

    def test_extracts_ticketing_url_from_metadata(self) -> None:
        metadata = {"ticketing_url": "https://tickets.example.com/123"}

        payload = build_indexing_payload(metadata=metadata)

        assert payload.ticketing_url == "https://tickets.example.com/123"

    def test_extracts_datetime_from_event(self) -> None:
        vision = {
            "events": [
                {
                    "title": "Concert",
                    "datetime": "2026-01-15T20:00:00+01:00",
                    "schedule": ["Wednesday, January 15, 2026"],
                    "time_info": ["Doors open: 19:30"],
                }
            ],
        }

        payload = build_indexing_payload(vision_result=vision)

        assert payload.date == "Wednesday, January 15, 2026"
        assert payload.time == "19:30"
        assert payload.event_datetime == "2026-01-15T20:00:00+01:00"

    def test_multi_day_dates(self) -> None:
        vision = {
            "events": [
                {
                    "title": "Festival",
                    "datetimes": [
                        "2026-06-15T12:00:00+02:00",
                        "2026-06-16T12:00:00+02:00",
                        "2026-06-17T12:00:00+02:00",
                    ],
                }
            ],
        }

        payload = build_indexing_payload(vision_result=vision)

        assert len(payload.event_datetimes) == 3  # noqa: PLR2004
        assert payload.is_multi_day is True

    def test_empty_vision_result(self) -> None:
        payload = build_indexing_payload()

        assert payload.title is None
        assert payload.artists == []
        assert payload.tags == []

    def test_none_vision_result(self) -> None:
        payload = build_indexing_payload(vision_result=None)

        assert payload.title is None

    def test_location_fallback_for_venue_name(self) -> None:
        vision = {
            "events": [{"title": "Show", "location": "Club XYZ"}],
            "entities": [],
        }

        payload = build_indexing_payload(vision_result=vision)

        assert payload.venue_name == "Club XYZ"


# ---------------------------------------------------------------------------
# build_search_blob_from_payload
# ---------------------------------------------------------------------------


class TestBuildSearchBlobFromPayload:
    """Tests for building search blob dict from structured payload."""

    def test_produces_correct_dict_shape(self) -> None:
        payload = IndexingPayload(
            title="Jazz Night",
            venue_name="TivoliVredenburg",
            venue_city="Utrecht",
            artists=["Chet Baker Tribute Band"],
            participants=["Chet Baker Tribute Band"],
            genre_tags=["jazz"],
            tags=["jazz"],
        )

        result = build_search_blob_from_payload(payload)

        assert isinstance(result, dict)
        assert result["title"] == "Jazz Night"
        assert result["venue_name"] == "TivoliVredenburg"
        assert result["venue_city"] == "Utrecht"
        assert result["artists"] == ["Chet Baker Tribute Band"]
        assert result["genre_tags"] == ["jazz"]
        assert result["tags"] == ["jazz"]

    def test_generates_full_text_from_pulse_script(self) -> None:
        payload = IndexingPayload(title="Concert")
        pulse_script = "# Concert\n\n- **Date:** January 15, 2026\n\nGreat event."

        result = build_search_blob_from_payload(payload, pulse_script=pulse_script)

        assert "Concert" in result["full_text"]
        assert "Great event" in result["full_text"]

    def test_uses_payload_full_text_when_available(self) -> None:
        payload = IndexingPayload(
            title="Concert",
            full_text="Custom full text content",
        )

        result = build_search_blob_from_payload(payload)

        assert "Custom full text content" in result["full_text"]
        # Title is appended as structured enrichment
        assert "Concert" in result["full_text"]

    def test_includes_all_search_blob_keys(self) -> None:
        payload = IndexingPayload(title="Event")

        result = build_search_blob_from_payload(payload)

        expected_keys = {
            "title",
            "date",
            "time",
            "price",
            "event_datetime",
            "event_datetimes",
            "venue_name",
            "venue_address",
            "venue_city",
            "artists",
            "participants",
            "tags",
            "genre_tags",
            "vibe_tags",
            "style_tags",
            "mood_tags",
            "type_tags",
            "event_type",
            "is_recurring",
            "recurrence_pattern",
            "is_multi_day",
            "ticketing_url",
            "full_text",
        }
        assert set(result.keys()) == expected_keys

    def test_participants_fallback_to_artists(self) -> None:
        payload = IndexingPayload(
            title="Concert",
            artists=["Artist 1"],
            participants=[],
        )

        result = build_search_blob_from_payload(payload)

        assert result["participants"] == ["Artist 1"]

    def test_rejects_non_payload_input(self) -> None:
        with pytest.raises(TypeError, match="Expected IndexingPayload"):
            build_search_blob_from_payload({"title": "Bad"})  # type: ignore[arg-type]

    def test_empty_payload_produces_valid_blob(self) -> None:
        payload = IndexingPayload()

        result = build_search_blob_from_payload(payload)

        assert result["title"] is None
        assert result["artists"] == []
        assert result["tags"] == []
        assert result["is_recurring"] is False
        assert result["is_multi_day"] is False

    def test_complete_payload_roundtrip(self) -> None:
        """A fully populated payload should produce the same data in the blob."""
        payload = IndexingPayload(
            title="Jazz Night at TivoliVredenburg",
            event_type="concert",
            date="Wednesday, January 15, 2026",
            time="20:00",
            event_datetime="2026-01-15T20:00:00+01:00",
            event_datetimes=["2026-01-15"],
            is_recurring=False,
            recurrence_pattern=None,
            is_multi_day=False,
            venue_name="TivoliVredenburg",
            venue_address="Vredenburgkade 11, 3511 WC Utrecht",
            venue_city="Utrecht",
            artists=["Chet Baker Tribute Band", "Amsterdam Jazz Quartet"],
            participants=["Chet Baker Tribute Band", "Amsterdam Jazz Quartet"],
            tags=["jazz", "fusion", "intimate", "sophisticated"],
            genre_tags=["jazz", "fusion"],
            vibe_tags=["intimate", "sophisticated"],
            style_tags=[],
            mood_tags=[],
            type_tags=["concert"],
            price="\u20ac15-25",
            ticketing_url="https://tickets.tivolivredenburg.nl/event/123",
        )

        result = build_search_blob_from_payload(payload)

        assert result["title"] == "Jazz Night at TivoliVredenburg"
        assert result["event_type"] == "concert"
        assert result["date"] == "Wednesday, January 15, 2026"
        assert result["time"] == "20:00"
        assert result["event_datetime"] == "2026-01-15T20:00:00+01:00"
        assert result["venue_name"] == "TivoliVredenburg"
        assert result["venue_city"] == "Utrecht"
        assert len(result["artists"]) == 2  # noqa: PLR2004
        assert result["genre_tags"] == ["jazz", "fusion"]
        assert result["vibe_tags"] == ["intimate", "sophisticated"]
        assert result["type_tags"] == ["concert"]
        assert result["ticketing_url"] == "https://tickets.tivolivredenburg.nl/event/123"
        assert result["price"] == "\u20ac15-25"


# ---------------------------------------------------------------------------
# full_text enrichment with structured fields
# ---------------------------------------------------------------------------


class TestFullTextEnrichment:
    """Verify that full_text includes structured fields for FTS coverage."""

    def test_full_text_includes_title(self) -> None:
        payload = IndexingPayload(title="Underground Techno Night")

        result = build_search_blob_from_payload(payload)

        assert "Underground Techno Night" in result["full_text"]

    def test_full_text_includes_venue_name_and_city(self) -> None:
        payload = IndexingPayload(
            venue_name="Paradiso",
            venue_city="Amsterdam",
        )

        result = build_search_blob_from_payload(payload)

        assert "Paradiso" in result["full_text"]
        assert "Amsterdam" in result["full_text"]

    def test_full_text_includes_artists(self) -> None:
        payload = IndexingPayload(
            artists=["Chet Baker", "Miles Davis"],
        )

        result = build_search_blob_from_payload(payload)

        assert "Chet Baker" in result["full_text"]
        assert "Miles Davis" in result["full_text"]

    def test_full_text_includes_genre_tags(self) -> None:
        payload = IndexingPayload(
            genre_tags=["jazz", "fusion"],
        )

        result = build_search_blob_from_payload(payload)

        assert "jazz" in result["full_text"]
        assert "fusion" in result["full_text"]

    def test_full_text_includes_event_type(self) -> None:
        payload = IndexingPayload(event_type="concert")

        result = build_search_blob_from_payload(payload)

        assert "concert" in result["full_text"]

    def test_full_text_no_duplication_with_existing_description(self) -> None:
        """Structured fields should still be present even when description exists."""
        payload = IndexingPayload(
            title="Jazz Night",
            venue_name="Paradiso",
            full_text="An evening of smooth jazz.",
        )

        result = build_search_blob_from_payload(payload)

        assert "An evening of smooth jazz." in result["full_text"]
        assert "Jazz Night" in result["full_text"]
        assert "Paradiso" in result["full_text"]
