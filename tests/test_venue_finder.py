"""
Test Suite for VenueFinder Service

Purpose:
    Tests the business logic in VenueFinder, specifically:
    - Venue entity finding and prioritization from entity lists
    - Venue prominence validation in poster text
    - Fallback venue extraction from Instagram handles and URLs

These tests focus on pure business logic (no external dependencies).
"""

import pytest

from apps.enrichment.services.venue_finder import VenueFinder


class TestVenueFinder:
    """Integration tests for VenueFinder class."""

    @pytest.fixture
    def finder(self):
        """Create finder instance for pure logic tests."""
        return VenueFinder()

    def test_find_venue_entity_returns_none_when_no_venues(self, finder):
        """Should return None when no venue entities exist."""
        entities = [
            {"name": "DJ Tiesto", "entity_type": "musical_performer", "importance_score": 0.9},
            {"name": "Sponsor Corp", "entity_type": "organization", "importance_score": 0.3},
        ]

        result = finder.find_venue_entity(entities)

        assert result is None

    def test_find_venue_entity_returns_highest_importance(self, finder):
        """Should return venue with highest importance_score."""
        entities = [
            {"name": "Small Cafe", "entity_type": "venue", "importance_score": 0.3},
            {"name": "Main Stage", "entity_type": "venue", "importance_score": 0.9},
            {"name": "Side Room", "entity_type": "venue", "importance_score": 0.5},
        ]

        result = finder.find_venue_entity(entities)

        assert result is not None
        assert result["name"] == "Main Stage"

    def test_find_venue_entity_prefers_location_hint_match(self, finder):
        """Should prefer venue matching location_hint over higher score."""
        entities = [
            {"name": "Paradiso Amsterdam", "entity_type": "venue", "importance_score": 0.5},
            {"name": "Tivoli Vredenburg", "entity_type": "venue", "importance_score": 0.9},
        ]

        result = finder.find_venue_entity(entities, location_hint="Amsterdam")

        assert result is not None
        assert result["name"] == "Paradiso Amsterdam"


class TestVenueProminenceValidation:
    """Tests for venue prominence validation in poster text."""

    @pytest.fixture
    def finder(self):
        return VenueFinder()

    def test_venue_in_title_area_validated(self, finder):
        """Venue appearing in first 5 lines should be validated."""
        venue_entity = {"name": "Club XYZ", "entity_type": "venue", "importance_score": 0.8}
        poster_text = """Club XYZ Presents
        The Ultimate Party
        Saturday Night
        Doors at 22:00
        Tickets: €15
        Some other info...
        """
        all_venues = [venue_entity]

        result = finder._validate_venue_prominence(venue_entity, poster_text, all_venues)

        assert result is not None
        assert result["name"] == "Club XYZ"

    def test_venue_only_in_body_triggers_fallback(self, finder):
        """Venue only in body text should trigger search for alternatives."""
        low_prominence = {"name": "Hidden Bar", "entity_type": "venue", "importance_score": 0.9}
        high_prominence = {"name": "Main Stage", "entity_type": "venue", "importance_score": 0.95}

        poster_text = """Main Stage
        Friday Night Party
        Special Guest: DJ Star
        Line 4
        Line 5
        
        After party at Hidden Bar
        """
        all_venues = [low_prominence, high_prominence]

        result = finder._validate_venue_prominence(low_prominence, poster_text, all_venues)

        # Should return Main Stage as it's in title area with higher importance
        assert result is not None
        assert result["name"] == "Main Stage"

    def test_no_alternative_keeps_original(self, finder):
        """When no better alternative exists, keep original venue."""
        venue_entity = {"name": "Obscure Place", "entity_type": "venue", "importance_score": 0.8}

        poster_text = """DJ Night
        Featuring Artists
        Saturday 23:00
        Line 4
        Line 5
        
        Location: Obscure Place
        """
        all_venues = [venue_entity]

        result = finder._validate_venue_prominence(venue_entity, poster_text, all_venues)

        # Should keep original despite not being in title area
        assert result is not None
        assert result["name"] == "Obscure Place"


class TestFallbackExtraction:
    """Tests for fallback venue extraction from handles and URLs."""

    @pytest.fixture
    def finder(self):
        return VenueFinder()

    def test_extracts_from_instagram_handle(self, finder):
        """Should extract venue from Instagram handle in poster text."""
        poster_text = "Follow us @kapitaalutrecht for more events!"

        result = finder.extract_venue_from_fallbacks(
            poster_text=poster_text,
            user_urls=None,
            website_url=None,
            location_hint=None,
        )

        assert result is not None
        assert "kapitaalutrecht" in result["name"].lower()
        assert result["entity_type"] == "venue"
        assert result["confidence"] == 0.7  # FALLBACK_CONFIDENCE

    def test_extracts_from_url_domain(self, finder):
        """Should extract venue from URL domain."""
        result = finder.extract_venue_from_fallbacks(
            poster_text="",
            user_urls=["https://www.tivolivredenburg.nl/agenda/event"],
            website_url=None,
            location_hint=None,
        )

        assert result is not None
        assert "tivolivredenburg" in result["name"].lower()

    def test_matches_handle_with_url_stronger_signal(self, finder):
        """Should prefer matched handle+URL over standalone."""
        poster_text = "Follow @paradiso for updates"

        result = finder.extract_venue_from_fallbacks(
            poster_text=poster_text,
            user_urls=["https://paradiso.nl/event"],
            website_url=None,
            location_hint=None,
        )

        assert result is not None
        assert "paradiso" in result["name"].lower()

    def test_appends_location_hint_to_venue_name(self, finder):
        """Should append location_hint to venue name for disambiguation."""
        poster_text = "@kapitaal presents"

        result = finder.extract_venue_from_fallbacks(
            poster_text=poster_text,
            user_urls=None,
            website_url=None,
            location_hint="Utrecht",
        )

        assert result is not None
        assert "Utrecht" in result["name"]

    def test_returns_none_when_no_signals(self, finder):
        """Should return None when no venue signals found."""
        result = finder.extract_venue_from_fallbacks(
            poster_text="Just a regular poster with no handles or links",
            user_urls=None,
            website_url=None,
            location_hint=None,
        )

        assert result is None

    def test_filters_short_handles(self, finder):
        """Should filter out handles that are too short."""
        poster_text = "@dj plays tonight"  # 'dj' is too short (MIN_HANDLE_DOMAIN_LENGTH = 3)

        result = finder.extract_venue_from_fallbacks(
            poster_text=poster_text,
            user_urls=None,
            website_url=None,
            location_hint=None,
        )

        assert result is None

    def test_filters_user_prefix_handles(self, finder):
        """Should filter out handles starting with 'user'."""
        poster_text = "Photo by @user12345"

        result = finder.extract_venue_from_fallbacks(
            poster_text=poster_text,
            user_urls=None,
            website_url=None,
            location_hint=None,
        )

        assert result is None

    def test_uses_qr_detected_website_url(self, finder):
        """Should use QR-detected website URL for fallback."""
        result = finder.extract_venue_from_fallbacks(
            poster_text="",
            user_urls=None,
            website_url="https://melkweg.nl/events",
            location_hint=None,
        )

        assert result is not None
        assert "melkweg" in result["name"].lower()


class TestHelperMethods:
    """Tests for internal helper methods."""

    @pytest.fixture
    def finder(self):
        return VenueFinder()

    def test_extract_venue_handles_filters_correctly(self, finder):
        """Should extract valid venue-like handles only."""
        poster_text = "Event by @clubnight and @dj and @user123 and @kapitaalutrecht"

        handles = finder._extract_venue_handles(poster_text)

        # @dj too short (2 chars), @user123 starts with 'user'
        # Only @clubnight and @kapitaalutrecht should pass
        assert "clubnight" in handles
        assert "kapitaalutrecht" in handles
        assert "dj" not in handles
        assert "user123" not in handles

    def test_extract_url_venues_handles_various_formats(self, finder):
        """Should extract venue names from various URL formats."""
        user_urls = [
            "https://www.paradiso.nl/events",
            "http://melkweg.com/calendar",
            "kapitaal.nl",  # No protocol
        ]

        venues = finder._extract_url_venues(user_urls, None)

        assert "paradiso" in venues
        assert "melkweg" in venues
        # kapitaal.nl without protocol might not parse correctly

    def test_match_handle_with_url_finds_match(self, finder):
        """Should match handles with URLs correctly."""
        handles = ["paradiso", "clubnight"]
        url_venues = ["paradiso", "melkweg"]

        match = finder._match_handle_with_url(handles, url_venues)

        assert match == "paradiso"

    def test_match_handle_with_url_returns_none_when_no_match(self, finder):
        """Should return None when no handle matches URL."""
        handles = ["clubnight", "techno"]
        url_venues = ["paradiso", "melkweg"]

        match = finder._match_handle_with_url(handles, url_venues)

        assert match is None

    def test_build_fallback_venue_entity_structure(self, finder):
        """Should build correct venue entity structure."""
        result = finder._build_fallback_venue_entity(
            venue_name="kapitaal_utrecht",
            location_hint=None,
            from_handle=True,
        )

        assert result["name"] == "Kapitaal Utrecht"  # Title case, underscore replaced
        assert result["entity_type"] == "venue"
        assert result["confidence"] == 0.7
        assert result["importance_score"] == 0.5
        assert "Instagram handle" in result["insights"]
