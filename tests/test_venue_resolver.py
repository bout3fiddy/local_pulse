"""
Test Suite for VenueResolver Service

Purpose:
    Tests the business logic in VenueResolver, specifically:
    - Venue entity finding and prioritization
    - Venue prominence validation in poster text
    - Fallback venue extraction from Instagram handles and URLs
    - Venue name normalization for matching

These tests focus on pure business logic (no database mocking for core logic tests).
"""

import json
from unittest.mock import AsyncMock, MagicMock

import pytest

from apps.enrichment.services.venue_resolver import VenueResolver


class TestFindVenueEntity:
    """Test venue finding from extracted entities."""

    @pytest.fixture
    def resolver(self):
        """Create resolver without database for pure logic tests."""
        return VenueResolver(db_pool=None, places_extractor=None)

    def test_returns_none_when_no_venues(self, resolver):
        """Should return None when no venue entities exist."""
        entities = [
            {"name": "DJ Tiesto", "entity_type": "musical_performer", "importance_score": 0.9},
            {"name": "Sponsor Corp", "entity_type": "organization", "importance_score": 0.3},
        ]

        result = resolver.find_venue_entity(entities)

        assert result is None

    def test_returns_highest_importance_venue(self, resolver):
        """Should return venue with highest importance_score."""
        entities = [
            {"name": "Small Cafe", "entity_type": "venue", "importance_score": 0.3},
            {"name": "Main Stage", "entity_type": "venue", "importance_score": 0.9},
            {"name": "Side Room", "entity_type": "venue", "importance_score": 0.5},
        ]

        result = resolver.find_venue_entity(entities)

        assert result is not None
        assert result["name"] == "Main Stage"

    def test_prefers_venue_matching_location_hint(self, resolver):
        """Should prefer venue that matches location_hint over higher score."""
        entities = [
            {"name": "Paradiso Amsterdam", "entity_type": "venue", "importance_score": 0.5},
            {"name": "Tivoli Vredenburg", "entity_type": "venue", "importance_score": 0.9},
        ]

        result = resolver.find_venue_entity(entities, location_hint="Amsterdam")

        assert result is not None
        assert result["name"] == "Paradiso Amsterdam"

    def test_handles_venue_type_variations(self, resolver):
        """Should recognize venue type variations (club, bar, theater, etc.)."""
        entities = [
            {"name": "Club Tilt", "entity_type": "club", "importance_score": 0.8},
            {"name": "Theater de Meervaart", "entity_type": "theater", "importance_score": 0.7},
        ]

        result = resolver.find_venue_entity(entities)

        # Both should be recognized as venues, return highest score
        assert result is not None
        assert result["name"] == "Club Tilt"

    def test_validates_prominence_when_poster_text_provided(self, resolver):
        """Should validate venue prominence when poster_text is provided.

        If the highest-scored venue is not in title area, but there's a higher-scored
        alternative that IS in title area, prefer that one.
        """
        entities = [
            {"name": "Hidden Venue", "entity_type": "venue", "importance_score": 0.7},
            {"name": "Prominent Venue", "entity_type": "venue", "importance_score": 0.9},
        ]

        poster_text = """
        Prominent Venue Presents
        FRIDAY NIGHT PARTY

        Featuring DJ Awesome

        Some text mentioning Hidden Venue in passing
        """

        result = resolver.find_venue_entity(entities, poster_text=poster_text)

        # Prominent Venue has higher importance_score AND is in title area
        assert result is not None
        assert result["name"] == "Prominent Venue"


class TestValidateVenueProminence:
    """Test venue prominence validation in poster text."""

    @pytest.fixture
    def resolver(self):
        return VenueResolver(db_pool=None, places_extractor=None)

    def test_venue_in_title_area_is_valid(self, resolver):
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

        result = resolver._validate_venue_prominence(venue_entity, poster_text, all_venues)

        assert result is not None
        assert result["name"] == "Club XYZ"

    def test_venue_only_in_body_triggers_fallback(self, resolver):
        """Venue only in body text should trigger search for alternatives."""
        low_prominence_venue = {"name": "Hidden Bar", "entity_type": "venue", "importance_score": 0.9}
        high_prominence_venue = {"name": "Main Stage", "entity_type": "venue", "importance_score": 0.95}

        poster_text = """Main Stage
        Friday Night Party
        Special Guest: DJ Star
        Line 4
        Line 5

        After party at Hidden Bar
        """
        all_venues = [low_prominence_venue, high_prominence_venue]

        result = resolver._validate_venue_prominence(low_prominence_venue, poster_text, all_venues)

        # Should return Main Stage as it's in title area with higher importance
        assert result is not None
        assert result["name"] == "Main Stage"

    def test_no_alternative_keeps_original(self, resolver):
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

        result = resolver._validate_venue_prominence(venue_entity, poster_text, all_venues)

        # Should keep original despite not being in title area
        assert result is not None
        assert result["name"] == "Obscure Place"


class TestResolveVenueWithFallback:
    """Tests for resolve_venue_with_fallback behavior."""

    @pytest.mark.asyncio
    async def test_resolve_venue_with_cached_google_places(self) -> None:
        class StubPlaces:
            async def search_places(self, query: str, *args, **kwargs):
                if "Main Venue" in query:
                    return [
                        {
                            "displayName": {"text": "Main Venue"},
                            "formattedAddress": "Main Street 1",
                        }
                    ]
                return []

        resolver = VenueResolver(db_pool=None, places_extractor=StubPlaces())

        venues = [
            {"name": "Main Venue", "entity_type": "venue", "importance_score": 0.9},
        ]

        result = await resolver.resolve_venue_with_fallback(
            venues,
            location_hint=None,
            poster_text="",
            poster_id="poster-1",
            run_id="run-1",
            stage="stage",
        )

        assert result is not None
        assert result["name"] == "Main Venue"

    @pytest.mark.asyncio
    async def test_resolve_venue_skips_generic_terms(self) -> None:
        class StubPlaces:
            async def search_places(self, query: str, *args, **kwargs):
                if "Specific Venue" in query:
                    return [
                        {
                            "displayName": {"text": "Specific Venue"},
                            "formattedAddress": "Specific Street 2",
                        }
                    ]
                return []

        resolver = VenueResolver(db_pool=None, places_extractor=StubPlaces())

        venues = [
            {"name": "Venue", "entity_type": "venue", "importance_score": 0.95},
            {"name": "Specific Venue", "entity_type": "venue", "importance_score": 0.9},
        ]

        result = await resolver.resolve_venue_with_fallback(
            venues,
            location_hint=None,
            poster_text="",
            poster_id="poster-2",
            run_id="run-2",
            stage="stage",
        )

        assert result is not None
        assert result["name"] == "Specific Venue"

    @pytest.mark.asyncio
    async def test_resolve_venue_handles_google_places_failure(self) -> None:
        class StubPlaces:
            async def search_places(self, query: str, *args, **kwargs):
                if "Broken Venue" in query:
                    raise RuntimeError("Places API down")
                return [
                    {
                        "displayName": {"text": "Fallback Venue"},
                        "formattedAddress": "Fallback Road 3",
                    }
                ]

        resolver = VenueResolver(db_pool=None, places_extractor=StubPlaces())

        venues = [
            {"name": "Broken Venue", "entity_type": "venue", "importance_score": 0.95},
            {"name": "Fallback Venue", "entity_type": "venue", "importance_score": 0.9},
        ]

        result = await resolver.resolve_venue_with_fallback(
            venues,
            location_hint=None,
            poster_text="",
            poster_id="poster-3",
            run_id="run-3",
            stage="stage",
        )

        assert result is not None
        assert result["name"] == "Fallback Venue"


class TestExtractVenueFromFallbacks:
    """Test fallback venue extraction from handles and URLs."""

    @pytest.fixture
    def resolver(self):
        return VenueResolver(db_pool=None, places_extractor=None)

    def test_extracts_from_instagram_handle(self, resolver):
        """Should extract venue from Instagram handle in poster text."""
        poster_text = "Follow us @kapitaalutrecht for more events!"

        result = resolver.extract_venue_from_fallbacks(
            poster_text=poster_text,
            user_urls=None,
            website_url=None,
            location_hint=None,
        )

        assert result is not None
        assert "kapitaalutrecht" in result["name"].lower()
        assert result["entity_type"] == "venue"
        assert result["confidence"] == 0.7  # Fallback confidence

    def test_extracts_from_url_domain(self, resolver):
        """Should extract venue from URL domain."""
        result = resolver.extract_venue_from_fallbacks(
            poster_text="",
            user_urls=["https://www.tivolivredenburg.nl/agenda/event"],
            website_url=None,
            location_hint=None,
        )

        assert result is not None
        assert "tivolivredenburg" in result["name"].lower()

    def test_matches_handle_with_url_preferred(self, resolver):
        """Should prefer matched handle+URL over standalone."""
        poster_text = "Follow @paradiso for updates"

        result = resolver.extract_venue_from_fallbacks(
            poster_text=poster_text,
            user_urls=["https://paradiso.nl/event"],
            website_url=None,
            location_hint=None,
        )

        assert result is not None
        assert "paradiso" in result["name"].lower()

    def test_appends_location_hint_to_venue_name(self, resolver):
        """Should append location_hint to venue name for disambiguation."""
        poster_text = "@kapitaal presents"

        result = resolver.extract_venue_from_fallbacks(
            poster_text=poster_text,
            user_urls=None,
            website_url=None,
            location_hint="Utrecht",
        )

        assert result is not None
        assert "Utrecht" in result["name"]

    def test_returns_none_when_no_signals(self, resolver):
        """Should return None when no venue signals found."""
        result = resolver.extract_venue_from_fallbacks(
            poster_text="Just a regular poster with no handles or links",
            user_urls=None,
            website_url=None,
            location_hint=None,
        )

        assert result is None

    def test_filters_short_handles(self, resolver):
        """Should filter out handles that are too short."""
        poster_text = "@dj plays tonight"  # 'dj' is too short

        result = resolver.extract_venue_from_fallbacks(
            poster_text=poster_text,
            user_urls=None,
            website_url=None,
            location_hint=None,
        )

        assert result is None

    def test_filters_user_prefix_handles(self, resolver):
        """Should filter out handles starting with 'user'."""
        poster_text = "Photo by @user12345"

        result = resolver.extract_venue_from_fallbacks(
            poster_text=poster_text,
            user_urls=None,
            website_url=None,
            location_hint=None,
        )

        assert result is None


class TestNormalizeVenueName:
    """Test venue name normalization for matching."""

    @pytest.fixture
    def resolver(self):
        return VenueResolver(db_pool=None, places_extractor=None)

    def test_removes_punctuation(self, resolver):
        """Should remove punctuation for comparison."""
        assert resolver.normalize_venue_name("Café Tilt!") == "cafe tilt"
        assert resolver.normalize_venue_name("Club 'Night'") == "club night"

    def test_strips_diacritics(self, resolver):
        """Should strip diacritics (accents) for matching."""
        assert resolver.normalize_venue_name("Café") == "cafe"
        assert resolver.normalize_venue_name("Müller") == "muller"
        assert resolver.normalize_venue_name("España") == "espana"

    def test_lowercases_and_trims(self, resolver):
        """Should lowercase and trim whitespace."""
        assert resolver.normalize_venue_name("  CLUB ABC  ") == "club abc"

    def test_collapses_multiple_spaces(self, resolver):
        """Should collapse multiple spaces to single space."""
        assert resolver.normalize_venue_name("Club   De    Pers") == "club de pers"


class TestExtractCityFromPlace:
    """Test city extraction from Google Places results."""

    @pytest.fixture
    def resolver(self):
        return VenueResolver(db_pool=None, places_extractor=None)

    def test_extracts_from_address_components(self, resolver):
        """Should extract city from addressComponents."""
        venue_result = {
            "name": "Paradiso",
            "addressComponents": [
                {"types": ["street_number"], "longText": "8"},
                {"types": ["route"], "longText": "Weteringschans"},
                {"types": ["locality"], "longText": "Amsterdam"},
                {"types": ["country"], "longText": "Netherlands"},
            ],
        }

        city = resolver.extract_city_from_place(venue_result)

        assert city == "Amsterdam"

    def test_extracts_from_formatted_address(self, resolver):
        """Should extract city from formatted address when no components."""
        venue_result = {
            "name": "Club ABC",
            "address": "Oudegracht 245, Utrecht, Netherlands",
        }

        city = resolver.extract_city_from_place(venue_result)

        assert city == "Utrecht"

    def test_returns_none_when_no_city_found(self, resolver):
        """Should return None when city cannot be determined."""
        venue_result = {"name": "Unknown Venue"}

        city = resolver.extract_city_from_place(venue_result)

        assert city is None

    def test_handles_legacy_address_component_format(self, resolver):
        """Should handle legacy long_name format."""
        venue_result = {
            "address_components": [
                {"types": ["locality"], "long_name": "Rotterdam"},
            ],
        }

        city = resolver.extract_city_from_place(venue_result)

        assert city == "Rotterdam"


class TestBuildVenueResult:
    """Test building venue result from Google Places data."""

    @pytest.fixture
    def resolver(self):
        return VenueResolver(db_pool=None, places_extractor=None)

    def test_builds_complete_result(self, resolver):
        """Should build venue result with all available fields."""
        place = {
            "displayName": {"text": "Paradiso Amsterdam"},
            "address": "Weteringschans 6-8, Amsterdam",
            "rating": 4.5,
            "googleMapsUri": "https://maps.google.com/...",
            "internationalPhoneNumber": "+31 20 626 4521",
            "websiteUri": "https://paradiso.nl",
            "userRatingCount": 5000,
            "editorialSummary": {"text": "Historic concert venue"},
        }
        venue_entity = {"name": "Paradiso"}

        result = resolver._build_venue_result(place, venue_entity)

        assert result["name"] == "Paradiso Amsterdam"
        assert result["address"] == "Weteringschans 6-8, Amsterdam"
        assert result["rating"] == 4.5
        assert result["website"] == "https://paradiso.nl"
        assert result["editorial_summary"] == "Historic concert venue"

    def test_falls_back_to_venue_entity_name(self, resolver):
        """Should fall back to venue_entity name when displayName missing."""
        place = {"address": "Some Address"}
        venue_entity = {"name": "Original Name"}

        result = resolver._build_venue_result(place, venue_entity)

        assert result["name"] == "Original Name"

    def test_handles_string_display_name(self, resolver):
        """Should handle displayName as string (not dict)."""
        place = {"displayName": "Simple Name"}
        venue_entity = {"name": "Fallback"}

        result = resolver._build_venue_result(place, venue_entity)

        assert result["name"] == "Simple Name"


class TestVenueResolverStorage:
    """Tests for venue storage and caching behavior."""

    @pytest.mark.asyncio
    async def test_get_cached_venue_data_skips_generic_terms(self) -> None:
        resolver = VenueResolver(db_pool=MagicMock(), places_extractor=None)
        resolver._fetch_one = AsyncMock()

        result = await resolver._get_cached_venue_data("The Venue", '{"name": "Provided"}')

        assert result == '{"name": "Provided"}'
        resolver._fetch_one.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_get_cached_venue_data_uses_cached_dict(self) -> None:
        resolver = VenueResolver(db_pool=MagicMock(), places_extractor=None)
        resolver._fetch_one = AsyncMock(return_value={"google_places": {"name": "Cached"}})

        result = await resolver._get_cached_venue_data("The Paradise", None)

        assert result == json.dumps({"name": "Cached"})

    @pytest.mark.asyncio
    async def test_update_existing_venue_entity_with_google_places(self) -> None:
        resolver = VenueResolver(db_pool=MagicMock(), places_extractor=None)
        resolver._execute = AsyncMock()

        existing = {"entity_id": "entity-1", "google_places": None}

        await resolver._update_existing_venue_entity(existing, {"confidence": 0.7}, "{}")

        assert resolver._execute.await_count == 1
        assert "google_places" in resolver._execute.await_args.args[0]

    @pytest.mark.asyncio
    async def test_update_existing_venue_entity_without_google_places(self) -> None:
        resolver = VenueResolver(db_pool=MagicMock(), places_extractor=None)
        resolver._execute = AsyncMock()

        existing = {"entity_id": "entity-2", "google_places": {"name": "Old"}}

        await resolver._update_existing_venue_entity(existing, {"confidence": 0.8}, None)

        assert resolver._execute.await_count == 1
        assert "google_places" not in resolver._execute.await_args.args[0]

    @pytest.mark.asyncio
    async def test_insert_new_venue_entity_uses_cached_venue_data(self) -> None:
        resolver = VenueResolver(db_pool=MagicMock(), places_extractor=None)
        resolver._execute = AsyncMock()
        resolver._get_cached_venue_data = AsyncMock(return_value="cached-json")

        await resolver._insert_new_venue_entity(
            "poster-1",
            "Paradise",
            {"confidence": 0.9},
            "{}",
        )

        assert resolver._execute.await_count == 1
        assert resolver._execute.await_args.args[5] == "cached-json"

    @pytest.mark.asyncio
    async def test_store_venue_entity_updates_existing(self) -> None:
        resolver = VenueResolver(db_pool=MagicMock(), places_extractor=None)
        resolver._delete_existing_venue_entities = AsyncMock()
        resolver._fetch_existing_venue_entity = AsyncMock(return_value={"entity_id": "1"})
        resolver._update_existing_venue_entity = AsyncMock()
        resolver._insert_new_venue_entity = AsyncMock()

        await resolver.store_venue_entity(
            "poster-1",
            {"name": "Venue", "confidence": 0.8},
            {"name": "Venue"},
        )

        resolver._update_existing_venue_entity.assert_awaited_once()
        resolver._insert_new_venue_entity.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_store_venue_entity_inserts_when_missing(self) -> None:
        resolver = VenueResolver(db_pool=MagicMock(), places_extractor=None)
        resolver._delete_existing_venue_entities = AsyncMock()
        resolver._fetch_existing_venue_entity = AsyncMock(return_value=None)
        resolver._update_existing_venue_entity = AsyncMock()
        resolver._insert_new_venue_entity = AsyncMock()

        await resolver.store_venue_entity(
            "poster-2",
            {"name": "Venue", "confidence": 0.8},
            None,
        )

        resolver._insert_new_venue_entity.assert_awaited_once()
        resolver._update_existing_venue_entity.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_store_venue_entity_parses_string_venue_data(self) -> None:
        resolver = VenueResolver(db_pool=MagicMock(), places_extractor=None)
        resolver._delete_existing_venue_entities = AsyncMock()
        resolver._fetch_existing_venue_entity = AsyncMock(return_value=None)
        resolver._update_existing_venue_entity = AsyncMock()
        resolver._insert_new_venue_entity = AsyncMock()

        await resolver.store_venue_entity(
            "poster-3",
            {"name": "Venue", "confidence": 0.8},
            '{"name": "Parsed"}',
        )

        assert resolver._insert_new_venue_entity.await_args is not None
        assert resolver._insert_new_venue_entity.await_args.kwargs["venue_data"] == {"name": "Parsed"}


class TestVenueResolverHelpers:
    def test_get_place_name_prefers_display_name_dict(self) -> None:
        resolver = VenueResolver(db_pool=MagicMock(), places_extractor=None)
        place = {"displayName": {"text": "Display"}, "name": "Fallback"}

        assert resolver._get_place_name(place) == "Display"

    def test_get_place_name_falls_back_to_name(self) -> None:
        resolver = VenueResolver(db_pool=MagicMock(), places_extractor=None)
        place = {"displayName": "", "name": "Fallback"}

        assert resolver._get_place_name(place) == "Fallback"

    def test_determine_venue_name_prefers_venue_data(self) -> None:
        resolver = VenueResolver(db_pool=MagicMock(), places_extractor=None)
        venue_name = resolver._determine_venue_name(
            {"name": "Original"}, {"name": "Resolved"}
        )

        assert venue_name == "Resolved"

    def test_normalize_venue_data_parses_json_string(self) -> None:
        resolver = VenueResolver(db_pool=MagicMock(), places_extractor=None)
        parsed = resolver._normalize_venue_data('{"name": "Parsed"}')

        assert parsed == {"name": "Parsed"}
