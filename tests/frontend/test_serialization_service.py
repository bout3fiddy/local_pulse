"""Tests for serialization_service."""

import pytest
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from apps.frontend.services.serialization_service import (
    entity_to_dict,
    venue_to_dict,
    vision_context_to_dict,
)


@dataclass
class MockEntity:
    """Mock entity for testing."""

    entity_id: str | UUID
    name: str
    entity_type: str = "performer"
    confidence: float = 0.9
    description: str | None = None
    event_role: str | None = None
    social_media: Any = None
    spotify: Any = None
    google_kg: Any = None


@dataclass
class MockVenue:
    """Mock venue for testing."""

    name: str
    confidence: float = 0.95
    google_places: Any = None


@dataclass
class MockVisionContext:
    """Mock vision context for testing."""

    event_type: str = "music"
    genre_hints: list[str] = field(default_factory=list)
    art_style_tags: list[str] = field(default_factory=list)
    movement_tags: list[str] = field(default_factory=list)


class TestEntityToDict:
    """Tests for entity_to_dict function."""

    def test_basic_entity_returns_dict_with_all_keys(self) -> None:
        """entity_to_dict returns dict with all expected keys."""
        entity = MockEntity(
            entity_id="abc-123",
            name="Test Artist",
            entity_type="performer",
        )
        result = entity_to_dict(entity)

        assert "entity_id" in result
        assert "name" in result
        assert "entity_type" in result
        assert "confidence" in result
        assert "description" in result
        assert "event_role" in result
        assert "social_media" in result
        assert "spotify" in result
        assert "google_kg" in result

    def test_entity_id_converted_to_string(self) -> None:
        """entity_id is converted to string regardless of input type."""
        # Test with UUID object
        uuid_obj = UUID("12345678-1234-5678-1234-567812345678")
        entity = MockEntity(entity_id=uuid_obj, name="UUID Artist")
        result = entity_to_dict(entity)

        assert result["entity_id"] == "12345678-1234-5678-1234-567812345678"
        assert isinstance(result["entity_id"], str)

    def test_entity_id_string_passthrough(self) -> None:
        """entity_id string is preserved."""
        entity = MockEntity(entity_id="simple-string-id", name="String Artist")
        result = entity_to_dict(entity)

        assert result["entity_id"] == "simple-string-id"

    def test_none_values_for_optional_fields(self) -> None:
        """None values for optional fields are preserved."""
        entity = MockEntity(
            entity_id="test-id",
            name="Minimal Entity",
            description=None,
            event_role=None,
            social_media=None,
            spotify=None,
            google_kg=None,
        )
        result = entity_to_dict(entity)

        assert result["description"] is None
        assert result["event_role"] is None
        assert result["social_media"] is None
        assert result["spotify"] is None
        assert result["google_kg"] is None

    def test_dict_values_for_social_media(self) -> None:
        """Dict values for social_media are returned as-is."""
        social_data = {
            "instagram": "https://instagram.com/artist",
            "twitter": "https://twitter.com/artist",
        }
        entity = MockEntity(
            entity_id="test-id",
            name="Social Artist",
            social_media=social_data,
        )
        result = entity_to_dict(entity)

        assert result["social_media"] == social_data

    def test_dict_values_for_spotify(self) -> None:
        """Dict values for spotify are returned as-is."""
        spotify_data = {
            "url": "https://open.spotify.com/artist/123",
            "genres": ["electronic", "house"],
            "followers": 50000,
        }
        entity = MockEntity(
            entity_id="test-id",
            name="Spotify Artist",
            spotify=spotify_data,
        )
        result = entity_to_dict(entity)

        assert result["spotify"] == spotify_data

    def test_dict_values_for_google_kg(self) -> None:
        """Dict values for google_kg are returned as-is."""
        google_kg_data = {
            "description": "A famous musician",
            "url": "https://en.wikipedia.org/wiki/Artist",
        }
        entity = MockEntity(
            entity_id="test-id",
            name="KG Artist",
            google_kg=google_kg_data,
        )
        result = entity_to_dict(entity)

        assert result["google_kg"] == google_kg_data

    def test_non_dict_social_media_returns_none(self) -> None:
        """Non-dict values for social_media return None."""
        entity = MockEntity(
            entity_id="test-id",
            name="String Social",
            social_media="not a dict",
        )
        result = entity_to_dict(entity)

        assert result["social_media"] is None

    def test_non_dict_spotify_returns_none(self) -> None:
        """Non-dict values for spotify return None."""
        entity = MockEntity(
            entity_id="test-id",
            name="List Spotify",
            spotify=["not", "a", "dict"],
        )
        result = entity_to_dict(entity)

        assert result["spotify"] is None

    def test_non_dict_google_kg_returns_none(self) -> None:
        """Non-dict values for google_kg return None."""
        entity = MockEntity(
            entity_id="test-id",
            name="Int KG",
            google_kg=12345,
        )
        result = entity_to_dict(entity)

        assert result["google_kg"] is None

    def test_all_fields_populated(self) -> None:
        """All fields are correctly populated when provided."""
        entity = MockEntity(
            entity_id="full-entity-id",
            name="Complete Artist",
            entity_type="musician",
            confidence=0.95,
            description="A great musician",
            event_role="headliner",
            social_media={"instagram": "@artist"},
            spotify={"url": "spotify:artist:123"},
            google_kg={"mid": "/m/12345"},
        )
        result = entity_to_dict(entity)

        assert result["entity_id"] == "full-entity-id"
        assert result["name"] == "Complete Artist"
        assert result["entity_type"] == "musician"
        assert result["confidence"] == 0.95
        assert result["description"] == "A great musician"
        assert result["event_role"] == "headliner"
        assert result["social_media"] == {"instagram": "@artist"}
        assert result["spotify"] == {"url": "spotify:artist:123"}
        assert result["google_kg"] == {"mid": "/m/12345"}


class TestVenueToDict:
    """Tests for venue_to_dict function."""

    def test_none_venue_returns_none(self) -> None:
        """None venue returns None."""
        result = venue_to_dict(None)
        assert result is None

    def test_returns_dict_with_expected_keys(self) -> None:
        """Returns dict with name, confidence, google_places."""
        venue = MockVenue(name="Test Venue", confidence=0.95)
        result = venue_to_dict(venue)

        assert result is not None
        assert "name" in result
        assert "confidence" in result
        assert "google_places" in result

    def test_basic_venue_fields(self) -> None:
        """Basic venue fields are correctly extracted."""
        venue = MockVenue(name="The Club", confidence=0.88)
        result = venue_to_dict(venue)

        assert result is not None
        assert result["name"] == "The Club"
        assert result["confidence"] == 0.88

    def test_google_places_extracts_old_field_names(self) -> None:
        """google_places extracts fields using old snake_case names."""
        google_places_data = {
            "address": "123 Main St, Amsterdam",
            "rating": 4.5,
            "user_rating_count": 1200,
            "website": "https://theclub.nl",
            "phone": "+31 20 123 4567",
            "phone_international": "+31201234567",
            "editorial_summary": "Great venue for live music",
            "google_maps_uri": "https://maps.google.com/?cid=12345",
        }
        venue = MockVenue(
            name="The Club",
            google_places=google_places_data,
        )
        result = venue_to_dict(venue)

        assert result is not None
        gp = result["google_places"]
        assert gp is not None
        assert gp["address"] == "123 Main St, Amsterdam"
        assert gp["rating"] == 4.5
        assert gp["user_rating_count"] == 1200
        assert gp["website"] == "https://theclub.nl"
        assert gp["phone"] == "+31 20 123 4567"
        assert gp["phone_international"] == "+31201234567"
        assert gp["editorial_summary"] == "Great venue for live music"
        assert gp["google_maps_uri"] == "https://maps.google.com/?cid=12345"

    def test_google_places_extracts_new_field_names(self) -> None:
        """google_places extracts fields using new camelCase names."""
        google_places_data = {
            "formattedAddress": "456 New St, Rotterdam",
            "rating": 4.2,
            "userRatingCount": 800,
            "websiteUri": "https://newvenue.nl",
            "internationalPhoneNumber": "+31107654321",
            "editorialSummary": "Modern venue",
            "googleMapsUri": "https://maps.google.com/?cid=67890",
        }
        venue = MockVenue(
            name="New Venue",
            google_places=google_places_data,
        )
        result = venue_to_dict(venue)

        assert result is not None
        gp = result["google_places"]
        assert gp is not None
        assert gp["address"] == "456 New St, Rotterdam"
        assert gp["rating"] == 4.2
        assert gp["user_rating_count"] == 800
        assert gp["website"] == "https://newvenue.nl"
        assert gp["phone"] == "+31107654321"
        assert gp["phone_international"] == "+31107654321"
        assert gp["editorial_summary"] == "Modern venue"
        assert gp["google_maps_uri"] == "https://maps.google.com/?cid=67890"

    def test_google_places_prefers_old_names_over_new(self) -> None:
        """When both old and new field names present, old names take precedence."""
        google_places_data = {
            "address": "Old Address",
            "formattedAddress": "New Address",
            "website": "https://old.nl",
            "websiteUri": "https://new.nl",
            "user_rating_count": 100,
            "userRatingCount": 200,
        }
        venue = MockVenue(
            name="Mixed Venue",
            google_places=google_places_data,
        )
        result = venue_to_dict(venue)

        assert result is not None
        gp = result["google_places"]
        assert gp is not None
        assert gp["address"] == "Old Address"
        assert gp["website"] == "https://old.nl"
        assert gp["user_rating_count"] == 100

    def test_non_dict_google_places_returns_none_for_google_places(self) -> None:
        """Non-dict google_places results in None for google_places field."""
        venue = MockVenue(
            name="String GP Venue",
            google_places="not a dict",
        )
        result = venue_to_dict(venue)

        assert result is not None
        assert result["name"] == "String GP Venue"
        assert result["google_places"] is None

    def test_empty_dict_google_places_returns_none(self) -> None:
        """Empty dict google_places returns None for google_places field."""
        venue = MockVenue(
            name="Empty GP Venue",
            google_places={},
        )
        result = venue_to_dict(venue)

        assert result is not None
        assert result["google_places"] is None

    def test_google_places_with_missing_fields(self) -> None:
        """google_places with only some fields returns None for missing ones."""
        google_places_data = {
            "address": "Partial Address",
            "rating": 3.5,
        }
        venue = MockVenue(
            name="Partial GP Venue",
            google_places=google_places_data,
        )
        result = venue_to_dict(venue)

        assert result is not None
        gp = result["google_places"]
        assert gp is not None
        assert gp["address"] == "Partial Address"
        assert gp["rating"] == 3.5
        assert gp["user_rating_count"] is None
        assert gp["website"] is None
        assert gp["phone"] is None
        assert gp["phone_international"] is None
        assert gp["editorial_summary"] is None
        assert gp["google_maps_uri"] is None


class TestVisionContextToDict:
    """Tests for vision_context_to_dict function."""

    def test_none_input_returns_none(self) -> None:
        """None input returns None."""
        result = vision_context_to_dict(None)
        assert result is None

    def test_returns_dict_with_expected_keys(self) -> None:
        """Returns dict with event_type, genre_hints, art_style_tags, movement_tags."""
        vc = MockVisionContext()
        result = vision_context_to_dict(vc)

        assert result is not None
        assert "event_type" in result
        assert "genre_hints" in result
        assert "art_style_tags" in result
        assert "movement_tags" in result

    def test_basic_vision_context(self) -> None:
        """Basic vision context fields are correctly extracted."""
        vc = MockVisionContext(event_type="concert")
        result = vision_context_to_dict(vc)

        assert result is not None
        assert result["event_type"] == "concert"
        assert result["genre_hints"] == []
        assert result["art_style_tags"] == []
        assert result["movement_tags"] == []

    def test_vision_context_with_lists(self) -> None:
        """Vision context with populated lists is correctly extracted."""
        vc = MockVisionContext(
            event_type="music",
            genre_hints=["electronic", "techno", "house"],
            art_style_tags=["minimalist", "neon"],
            movement_tags=["underground", "rave"],
        )
        result = vision_context_to_dict(vc)

        assert result is not None
        assert result["event_type"] == "music"
        assert result["genre_hints"] == ["electronic", "techno", "house"]
        assert result["art_style_tags"] == ["minimalist", "neon"]
        assert result["movement_tags"] == ["underground", "rave"]

    def test_vision_context_different_event_types(self) -> None:
        """Different event types are correctly preserved."""
        for event_type in ["music", "talk", "workshop", "exhibition", "party"]:
            vc = MockVisionContext(event_type=event_type)
            result = vision_context_to_dict(vc)

            assert result is not None
            assert result["event_type"] == event_type
