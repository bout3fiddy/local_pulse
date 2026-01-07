"""
Tests for SpotifyEnrichmentProvider (Adapter implementing EnrichmentProviderProtocol)

Test Coverage:
    - can_enrich() for musical vs non-musical entity types
    - enrich() with user-provided Spotify URLs
    - enrich() API search when no URL provided
    - Profile validation and rejection of empty profiles
    - Best match selection (exact name match preference)
    - Edge cases (empty name, invalid URLs)

Design Principles:
    - Tests behavior, not implementation details
    - Uses fixtures for reusable test data (DRY)
    - Mocks external dependencies (Spotify API)
    - Single responsibility per test method (SRP)
"""

from unittest.mock import Mock

import pytest

from apps.enrichment.protocols import EnrichmentData
from apps.enrichment.services.entity_validator import EntityValidator
from apps.enrichment.services.spotify_provider import (
    SPOTIFY_ENRICHMENT_LIMIT,
    SpotifyEnrichmentProvider,
)

# =============================================================================
# Test Constants
# =============================================================================

VALID_ARTIST_ID = "4Z8W4fKeB5YxbusRsdQVPb"
VALID_SPOTIFY_URL = f"https://open.spotify.com/artist/{VALID_ARTIST_ID}"
INVALID_SPOTIFY_URL = "https://open.spotify.com/artist/invalid-slug"


# =============================================================================
# Fixtures - Reusable Test Data (DRY Principle)
# =============================================================================


@pytest.fixture
def mock_spotify_extractor() -> Mock:
    """Create a mock SpotifyExtractor for testing without API calls."""
    extractor = Mock()
    extractor.search_artists = Mock(return_value=[])
    extractor.get_artist_details = Mock(return_value={})
    extractor.is_spotify_profile_valid = Mock(return_value=True)
    return extractor


@pytest.fixture
def provider(mock_spotify_extractor: Mock) -> SpotifyEnrichmentProvider:
    """Create a SpotifyEnrichmentProvider with mocked dependencies."""
    return SpotifyEnrichmentProvider(
        spotify_extractor=mock_spotify_extractor,
        entity_validator=EntityValidator(),
    )


@pytest.fixture
def musical_entity() -> dict:
    """Sample musical performer entity for enrichment."""
    return {
        "name": "Test Artist",
        "entity_type": "musical_performer",
    }


@pytest.fixture
def musical_entity_with_spotify_url() -> dict:
    """Musical entity with user-provided Spotify URL."""
    return {
        "name": "Test Artist",
        "entity_type": "musical_performer",
        "known_urls": {"spotify": VALID_SPOTIFY_URL},
    }


@pytest.fixture
def venue_entity() -> dict:
    """Sample venue entity (should not be enrichable by Spotify)."""
    return {
        "name": "Test Venue",
        "entity_type": "venue",
    }


@pytest.fixture
def sample_artist_search_results() -> list[dict]:
    """Sample Spotify artist search results."""
    return [
        {
            "id": "artist1",
            "name": "Different Artist",
            "popularity": 50,
            "uri": "spotify:artist:artist1",
            "genres": ["rock"],
            "followers": {"total": 1000},
        },
        {
            "id": VALID_ARTIST_ID,
            "name": "Test Artist",  # Exact match
            "popularity": 75,
            "uri": f"spotify:artist:{VALID_ARTIST_ID}",
            "genres": ["indie rock"],
            "followers": {"total": 50000},
        },
    ]


@pytest.fixture
def sample_artist_details() -> dict:
    """Sample Spotify artist details."""
    return {
        "followers": {"total": 50000},
        "popularity": 75,
        "top_tracks": {"tracks": [{"id": "track1", "name": "Hit Song"}]},
        "albums": {"items": [{"id": "album1", "name": "Best Album"}]},
    }


# =============================================================================
# Test Classes - Organized by Functionality
# =============================================================================


class TestCanEnrich:
    """Tests for SpotifyEnrichmentProvider.can_enrich() method.

    Spotify should only enrich musical entity types (performers, DJs, bands).
    Non-musical entities (venues, organizations) should return False.
    """

    def test_can_enrich_musical_performer_returns_true(self, provider: SpotifyEnrichmentProvider):
        """Musical performers should be enrichable by Spotify."""
        assert provider.can_enrich("musical_performer") is True

    def test_can_enrich_band_type_returns_true(self, provider: SpotifyEnrichmentProvider):
        """Band type entities should be enrichable (normalized to musical_performer)."""
        assert provider.can_enrich("band") is True

    def test_can_enrich_dj_type_returns_true(self, provider: SpotifyEnrichmentProvider):
        """DJ type entities should be enrichable (normalized to musical_performer)."""
        assert provider.can_enrich("dj") is True

    def test_can_enrich_musician_type_returns_true(self, provider: SpotifyEnrichmentProvider):
        """Musician type entities should be enrichable (normalized to musical_performer)."""
        assert provider.can_enrich("musician") is True

    def test_can_enrich_venue_returns_false(self, provider: SpotifyEnrichmentProvider):
        """Venues should not be enrichable by Spotify."""
        assert provider.can_enrich("venue") is False

    def test_can_enrich_organization_returns_false(self, provider: SpotifyEnrichmentProvider):
        """Organizations should not be enrichable by Spotify."""
        assert provider.can_enrich("organization") is False

    def test_can_enrich_visual_artist_returns_false(self, provider: SpotifyEnrichmentProvider):
        """Visual artists (non-musical performers) should not be enrichable."""
        assert provider.can_enrich("visual_artist") is False

    def test_can_enrich_event_returns_false(self, provider: SpotifyEnrichmentProvider):
        """Events should not be enrichable by Spotify."""
        assert provider.can_enrich("event") is False


class TestEnrichWithUserProvidedUrl:
    """Tests for enrichment with user-provided Spotify URLs.

    When an entity has a known Spotify URL, it should be used directly
    without making API calls for search.
    """

    @pytest.mark.asyncio
    async def test_enrich_with_valid_user_provided_url_skips_api_search(
        self,
        provider: SpotifyEnrichmentProvider,
        mock_spotify_extractor: Mock,
        musical_entity_with_spotify_url: dict,
    ):
        """Valid user-provided URL should skip API search and return directly."""
        result = await provider.enrich(musical_entity_with_spotify_url)

        # Should NOT call search_artists since we have a valid URL
        mock_spotify_extractor.search_artists.assert_not_called()

        # Should return enrichment data with the user-provided URL
        assert result is not None
        assert isinstance(result, EnrichmentData)
        assert result.provider_data["url"] == VALID_SPOTIFY_URL
        assert result.provider_data["source"] == "user_provided"
        assert result.provider_name == "spotify"

    @pytest.mark.asyncio
    async def test_enrich_with_invalid_user_provided_url_falls_back_to_api_search(
        self,
        provider: SpotifyEnrichmentProvider,
        mock_spotify_extractor: Mock,
    ):
        """Invalid user-provided URL should fall back to API search."""
        mock_spotify_extractor.search_artists.return_value = []  # No results

        entity = {
            "name": "Test Artist",
            "entity_type": "musical_performer",
            "known_urls": {"spotify": INVALID_SPOTIFY_URL},
        }

        result = await provider.enrich(entity)

        # Should call search_artists as fallback
        mock_spotify_extractor.search_artists.assert_called_once()
        # No results from search, so should return None
        assert result is None


class TestEnrichApiSearch:
    """Tests for enrichment via Spotify API search.

    When no user-provided URL exists, the provider should search
    the Spotify API for matching artists.
    """

    @pytest.mark.asyncio
    async def test_enrich_searches_api_when_no_url_provided(
        self,
        provider: SpotifyEnrichmentProvider,
        mock_spotify_extractor: Mock,
        musical_entity: dict,
        sample_artist_search_results: list[dict],
        sample_artist_details: dict,
    ):
        """Should search Spotify API when no user URL is provided."""
        mock_spotify_extractor.search_artists.return_value = sample_artist_search_results
        mock_spotify_extractor.get_artist_details.return_value = sample_artist_details
        mock_spotify_extractor.is_spotify_profile_valid.return_value = True

        result = await provider.enrich(musical_entity)

        # Should call search_artists
        mock_spotify_extractor.search_artists.assert_called_once()
        call_args = mock_spotify_extractor.search_artists.call_args
        assert call_args[0][0] == "Test Artist"  # Entity name
        assert call_args[1]["limit"] == SPOTIFY_ENRICHMENT_LIMIT

        # Should return enrichment data
        assert result is not None
        assert isinstance(result, EnrichmentData)
        assert result.provider_name == "spotify"

    @pytest.mark.asyncio
    async def test_enrich_returns_none_when_no_search_results(
        self,
        provider: SpotifyEnrichmentProvider,
        mock_spotify_extractor: Mock,
        musical_entity: dict,
    ):
        """Should return None when Spotify search finds no artists."""
        mock_spotify_extractor.search_artists.return_value = []

        result = await provider.enrich(musical_entity)

        assert result is None


class TestProfileValidation:
    """Tests for profile content validation.

    Empty or invalid Spotify profiles should be rejected to avoid
    storing low-quality data.
    """

    @pytest.mark.asyncio
    async def test_enrich_validates_profile_content_rejects_empty(
        self,
        provider: SpotifyEnrichmentProvider,
        mock_spotify_extractor: Mock,
        musical_entity: dict,
        sample_artist_search_results: list[dict],
    ):
        """Should reject profiles that fail validation."""
        mock_spotify_extractor.search_artists.return_value = sample_artist_search_results
        mock_spotify_extractor.get_artist_details.return_value = {
            "followers": {"total": 0},
            "popularity": 0,
        }
        mock_spotify_extractor.is_spotify_profile_valid.return_value = False

        result = await provider.enrich(musical_entity)

        # Should call profile validation
        mock_spotify_extractor.is_spotify_profile_valid.assert_called()
        # Invalid profile should return None
        assert result is None

    @pytest.mark.asyncio
    async def test_enrich_accepts_valid_profile_with_tracks(
        self,
        provider: SpotifyEnrichmentProvider,
        mock_spotify_extractor: Mock,
        musical_entity: dict,
        sample_artist_search_results: list[dict],
        sample_artist_details: dict,
    ):
        """Should accept profiles with valid content (tracks, albums, etc.)."""
        mock_spotify_extractor.search_artists.return_value = sample_artist_search_results
        mock_spotify_extractor.get_artist_details.return_value = sample_artist_details
        mock_spotify_extractor.is_spotify_profile_valid.return_value = True

        result = await provider.enrich(musical_entity)

        assert result is not None
        assert "url" in result.provider_data
        assert "top_tracks" in result.provider_data


class TestBestMatchSelection:
    """Tests for best match selection from search results.

    The provider should prefer exact name matches over other results.
    """

    @pytest.mark.asyncio
    async def test_enrich_finds_best_match_prefers_exact_name(
        self,
        provider: SpotifyEnrichmentProvider,
        mock_spotify_extractor: Mock,
        sample_artist_details: dict,
    ):
        """Should prefer exact name match over first result."""
        # Search results with exact match not first
        search_results = [
            {"id": "wrong1", "name": "Test Artist Cover Band", "uri": "spotify:artist:wrong1"},
            {"id": "exact_match", "name": "Test Artist", "uri": "spotify:artist:exact_match"},
            {"id": "wrong2", "name": "DJ Test Artist Remix", "uri": "spotify:artist:wrong2"},
        ]
        mock_spotify_extractor.search_artists.return_value = search_results
        mock_spotify_extractor.get_artist_details.return_value = sample_artist_details
        mock_spotify_extractor.is_spotify_profile_valid.return_value = True

        entity = {"name": "Test Artist", "entity_type": "musical_performer"}
        await provider.enrich(entity)

        # Should select the exact match (id="exact_match"), not first result
        mock_spotify_extractor.get_artist_details.assert_called_once()
        call_args = mock_spotify_extractor.get_artist_details.call_args
        assert call_args[1]["artist_id"] == "exact_match"

    @pytest.mark.asyncio
    async def test_enrich_falls_back_to_first_result_when_no_exact_match(
        self,
        provider: SpotifyEnrichmentProvider,
        mock_spotify_extractor: Mock,
        sample_artist_details: dict,
    ):
        """Should return None when no strong name match is found."""
        # Search results with no exact match
        search_results = [
            {
                "id": "first_result",
                "name": "Test Artists Band",
                "uri": "spotify:artist:first_result",
            },
            {"id": "second", "name": "Testing Artists", "uri": "spotify:artist:second"},
        ]
        mock_spotify_extractor.search_artists.return_value = search_results
        mock_spotify_extractor.get_artist_details.return_value = sample_artist_details
        mock_spotify_extractor.is_spotify_profile_valid.return_value = True

        entity = {"name": "Test Artist", "entity_type": "musical_performer"}
        result = await provider.enrich(entity)

        assert result is None
        mock_spotify_extractor.get_artist_details.assert_not_called()

    @pytest.mark.asyncio
    async def test_enrich_rejects_near_name_miss(
        self,
        provider: SpotifyEnrichmentProvider,
        mock_spotify_extractor: Mock,
        sample_artist_details: dict,
    ):
        """Should reject close-but-wrong Spotify name matches."""
        search_results = [
            {
                "id": "wrong_match",
                "name": "DJ Basit",
                "uri": "spotify:artist:wrong_match",
            }
        ]
        mock_spotify_extractor.search_artists.return_value = search_results
        mock_spotify_extractor.get_artist_details.return_value = sample_artist_details
        mock_spotify_extractor.is_spotify_profile_valid.return_value = True

        entity = {"name": "DJ Batshit", "entity_type": "musical_performer"}
        result = await provider.enrich(entity)

        assert result is None
        mock_spotify_extractor.get_artist_details.assert_not_called()


class TestEdgeCases:
    """Tests for edge cases and error handling."""

    @pytest.mark.asyncio
    async def test_enrich_empty_name_returns_none(self, provider: SpotifyEnrichmentProvider):
        """Should return None for entities with empty names."""
        entity = {"name": "", "entity_type": "musical_performer"}
        result = await provider.enrich(entity)
        assert result is None

    @pytest.mark.asyncio
    async def test_enrich_none_name_returns_none(self, provider: SpotifyEnrichmentProvider):
        """Should return None for entities with None name."""
        entity = {"entity_type": "musical_performer"}  # No name key
        result = await provider.enrich(entity)
        assert result is None

    @pytest.mark.asyncio
    async def test_enrich_whitespace_name_returns_none(self, provider: SpotifyEnrichmentProvider):
        """Should return None for entities with whitespace-only names."""
        entity = {"name": "   ", "entity_type": "musical_performer"}
        result = await provider.enrich(entity)
        assert result is None

    @pytest.mark.asyncio
    async def test_enrich_handles_api_exception_gracefully(
        self,
        provider: SpotifyEnrichmentProvider,
        mock_spotify_extractor: Mock,
        musical_entity: dict,
    ):
        """Should handle Spotify API exceptions gracefully."""
        mock_spotify_extractor.search_artists.side_effect = Exception("API Error")

        result = await provider.enrich(musical_entity)

        # Should not raise, should return None
        assert result is None

    @pytest.mark.asyncio
    async def test_enrich_handles_missing_artist_id_gracefully(
        self,
        provider: SpotifyEnrichmentProvider,
        mock_spotify_extractor: Mock,
        musical_entity: dict,
    ):
        """Should handle artists without ID gracefully."""
        # Artist data missing 'id' field
        search_results = [{"name": "Test Artist", "uri": "spotify:artist:test"}]
        mock_spotify_extractor.search_artists.return_value = search_results

        result = await provider.enrich(musical_entity)

        # Should return None since artist has no ID
        assert result is None


class TestProviderProperties:
    """Tests for provider properties and interface compliance."""

    def test_provider_name_returns_spotify(self, provider: SpotifyEnrichmentProvider):
        """Provider name should be 'spotify'."""
        assert provider.provider_name == "spotify"

    def test_get_extractor_returns_spotify_extractor(
        self, provider: SpotifyEnrichmentProvider, mock_spotify_extractor: Mock
    ):
        """get_extractor() should return the underlying SpotifyExtractor."""
        assert provider.get_extractor() is mock_spotify_extractor


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
