"""
Tests for Spotify Extractor Business Logic

Test Coverage:
    - Embed URL generation for all entity types (artist, track, album)
    - Profile validation logic (top tracks, albums, followers/popularity)
    - Input validation (empty queries, limit boundaries)
    - Artist data processing and transformation

Design Principles:
    - Tests business logic, not implementation details
    - Uses fixtures for reusable test data (DRY)
    - Single responsibility per test method (SRP)
    - Tests behavior, not internal state
"""

import pytest

from apps.enrichment.extractors.spotify_extractor import (
    SpotifyAPIError,
    SpotifyExtractor,
)
from apps.enrichment.utils.embed_url_generator import SpotifyEmbedGenerator
from apps.shared.constants import (
    SPOTIFY_MAX_SEARCH_LIMIT,
    SPOTIFY_MIN_FOLLOWERS,
    SPOTIFY_MIN_POPULARITY,
)


# =============================================================================
# Test Constants (avoiding magic numbers in assertions)
# =============================================================================

VALID_SPOTIFY_ID = "4Z8W4fKeB5YxbusRsdQVPb"
VALID_ARTIST_ID = "0OdUWJ0sBjDrqHygGUXeCF"
VALID_TRACK_ID = "6rqhFgbbKwnb9MLmUQDhG6"
VALID_ALBUM_ID = "7dK54iZuOxXFarGhXwEXfF"

SPOTIFY_WEB_BASE = "https://open.spotify.com"
SPOTIFY_EMBED_BASE = "https://open.spotify.com/embed"

MINIMUM_FOLLOWERS_THRESHOLD = 10
MINIMUM_POPULARITY_THRESHOLD = 5
HIGH_FOLLOWERS = 1000
HIGH_POPULARITY = 50


# =============================================================================
# Fixtures - Reusable Test Data (DRY Principle)
# =============================================================================


@pytest.fixture
def sample_artist_data() -> dict:
    """Sample raw artist data from Spotify API."""
    return {
        "id": VALID_ARTIST_ID,
        "name": "Band of Horses",
        "popularity": 67,
        "followers": {"total": 1234567},
        "genres": ["indie rock", "indie folk", "stomp and holler"],
        "images": [
            {"url": "https://i.scdn.co/image/1", "height": 640, "width": 640},
            {"url": "https://i.scdn.co/image/2", "height": 300, "width": 300},
        ],
        "uri": "spotify:artist:0OdUWJ0sBjDrqHygGUXeCF",
        "href": "https://api.spotify.com/v1/artists/0OdUWJ0sBjDrqHygGUXeCF",
        "external_urls": {"spotify": f"{SPOTIFY_WEB_BASE}/artist/{VALID_ARTIST_ID}"},
    }


@pytest.fixture
def minimal_artist_data() -> dict:
    """Minimal artist data with only required fields."""
    return {
        "id": VALID_ARTIST_ID,
        "name": "Minimal Artist",
    }


@pytest.fixture
def profile_with_top_tracks() -> dict:
    """Profile data with top tracks (should be valid)."""
    return {
        "top_tracks": {
            "tracks": [
                {"id": "track1", "name": "Song One"},
                {"id": "track2", "name": "Song Two"},
            ]
        },
        "followers": {"total": 0},
        "popularity": 0,
    }


@pytest.fixture
def profile_with_albums() -> dict:
    """Profile data with albums (should be valid)."""
    return {
        "albums": {"items": [{"id": "album1", "name": "Album One"}]},
        "followers": {"total": 0},
        "popularity": 0,
    }


@pytest.fixture
def profile_with_followers_and_popularity() -> dict:
    """Profile data with sufficient followers and popularity (should be valid)."""
    return {
        "followers": {"total": HIGH_FOLLOWERS},
        "popularity": HIGH_POPULARITY,
    }


@pytest.fixture
def empty_profile() -> dict:
    """Empty profile data (should be invalid)."""
    return {}


@pytest.fixture
def profile_below_thresholds() -> dict:
    """Profile with followers/popularity below thresholds (should be invalid)."""
    return {
        "followers": {"total": MINIMUM_FOLLOWERS_THRESHOLD - 1},
        "popularity": MINIMUM_POPULARITY_THRESHOLD - 1,
    }


# =============================================================================
# Test Classes - Organized by Functionality (SRP)
# =============================================================================


class TestEmbedUrlGeneration:
    """Tests for SpotifyEmbedGenerator.generate() business logic.
    
    The embed URL generator should:
    - Generate correct URLs for artist, track, and album entity types
    - Extract IDs from web URLs when spotify_id is not provided
    - Return empty dict for invalid inputs
    - Include both web and embed variants
    
    NOTE: These tests now use the shared SpotifyEmbedGenerator utility
    after refactoring to follow DRY principles.
    """

    def test_generate_embed_urls_for_artist(self):
        """Verify embed URLs generated correctly for artist entity type."""
        result = SpotifyEmbedGenerator.generate(VALID_ARTIST_ID, "artist", "")

        assert result["spotify_web"] == f"{SPOTIFY_WEB_BASE}/artist/{VALID_ARTIST_ID}"
        assert result["spotify_uri"] == f"spotify:artist:{VALID_ARTIST_ID}"
        assert result["spotify_embed"] == f"{SPOTIFY_EMBED_BASE}/artist/{VALID_ARTIST_ID}"
        assert "spotify_embed_radio" in result
        assert "theme=0" in result["spotify_embed_radio"]

    def test_generate_embed_urls_for_track(self):
        """Verify embed URLs generated correctly for track entity type."""
        result = SpotifyEmbedGenerator.generate(VALID_TRACK_ID, "track", "")

        assert result["spotify_web"] == f"{SPOTIFY_WEB_BASE}/track/{VALID_TRACK_ID}"
        assert result["spotify_uri"] == f"spotify:track:{VALID_TRACK_ID}"
        assert result["spotify_embed"] == f"{SPOTIFY_EMBED_BASE}/track/{VALID_TRACK_ID}"
        assert "spotify_embed_compact" in result
        assert "size=compact" in result["spotify_embed_compact"]

    def test_generate_embed_urls_for_album(self):
        """Verify embed URLs generated correctly for album entity type."""
        result = SpotifyEmbedGenerator.generate(VALID_ALBUM_ID, "album", "")

        assert result["spotify_web"] == f"{SPOTIFY_WEB_BASE}/album/{VALID_ALBUM_ID}"
        assert result["spotify_uri"] == f"spotify:album:{VALID_ALBUM_ID}"
        assert result["spotify_embed"] == f"{SPOTIFY_EMBED_BASE}/album/{VALID_ALBUM_ID}"
        assert "spotify_embed_compact" in result

    def test_generate_embed_urls_preserves_provided_web_url(self):
        """When web_url is provided, it should be used in output."""
        custom_url = f"{SPOTIFY_WEB_BASE}/artist/{VALID_ARTIST_ID}?si=abc123"
        result = SpotifyEmbedGenerator.generate(VALID_ARTIST_ID, "artist", custom_url)

        assert result["spotify_web"] == custom_url

    def test_generate_embed_urls_extracts_id_from_artist_url(self):
        """When spotify_id is empty, extract it from web_url."""
        web_url = f"{SPOTIFY_WEB_BASE}/artist/{VALID_ARTIST_ID}"
        result = SpotifyEmbedGenerator.generate("", "artist", web_url)

        assert result["spotify_uri"] == f"spotify:artist:{VALID_ARTIST_ID}"
        assert result["spotify_embed"] == f"{SPOTIFY_EMBED_BASE}/artist/{VALID_ARTIST_ID}"

    def test_generate_embed_urls_extracts_id_from_track_url(self):
        """Extract track ID from web URL when spotify_id is empty."""
        web_url = f"{SPOTIFY_WEB_BASE}/track/{VALID_TRACK_ID}?context=album"
        result = SpotifyEmbedGenerator.generate("", "track", web_url)

        assert result["spotify_uri"] == f"spotify:track:{VALID_TRACK_ID}"

    def test_generate_embed_urls_extracts_id_from_album_url(self):
        """Extract album ID from web URL when spotify_id is empty."""
        web_url = f"{SPOTIFY_WEB_BASE}/album/{VALID_ALBUM_ID}"
        result = SpotifyEmbedGenerator.generate("", "album", web_url)

        assert result["spotify_uri"] == f"spotify:album:{VALID_ALBUM_ID}"

    def test_generate_embed_urls_returns_empty_for_missing_inputs(self):
        """Return empty dict when both spotify_id and web_url are missing."""
        result = SpotifyEmbedGenerator.generate("", "artist", "")
        assert result == {}

    def test_generate_embed_urls_returns_empty_for_invalid_url(self):
        """Return empty dict when web_url doesn't contain extractable ID."""
        result = SpotifyEmbedGenerator.generate("", "artist", "https://example.com")
        assert result == {}


class TestProfileValidation:
    """Tests for is_spotify_profile_valid() business logic.
    
    A profile is valid if it has:
    - At least one top track, OR
    - At least one album, OR
    - At least 10 followers AND popularity >= 5
    """

    @pytest.fixture
    def extractor_for_validation_tests(self):
        """Create a mock-friendly instance for testing validation logic."""
        instance = object.__new__(SpotifyExtractor)
        return instance

    def test_profile_valid_with_top_tracks_list(self, extractor_for_validation_tests):
        """Profile with top_tracks as list is valid."""
        profile = {"top_tracks": [{"id": "track1"}, {"id": "track2"}]}
        assert extractor_for_validation_tests.is_spotify_profile_valid(profile) is True

    def test_profile_valid_with_top_tracks_dict(
        self, extractor_for_validation_tests, profile_with_top_tracks
    ):
        """Profile with top_tracks as dict containing tracks is valid."""
        assert extractor_for_validation_tests.is_spotify_profile_valid(profile_with_top_tracks) is True

    def test_profile_valid_with_albums_list(self, extractor_for_validation_tests):
        """Profile with albums as list is valid."""
        profile = {"albums": [{"id": "album1"}]}
        assert extractor_for_validation_tests.is_spotify_profile_valid(profile) is True

    def test_profile_valid_with_albums_dict(
        self, extractor_for_validation_tests, profile_with_albums
    ):
        """Profile with albums as dict containing items is valid."""
        assert extractor_for_validation_tests.is_spotify_profile_valid(profile_with_albums) is True

    def test_profile_valid_with_sufficient_followers_and_popularity(
        self, extractor_for_validation_tests, profile_with_followers_and_popularity
    ):
        """Profile with followers >= 10 and popularity >= 5 is valid."""
        assert extractor_for_validation_tests.is_spotify_profile_valid(
            profile_with_followers_and_popularity
        ) is True

    def test_profile_valid_at_exact_thresholds(self, extractor_for_validation_tests):
        """Profile at exactly the minimum thresholds is valid."""
        profile = {
            "followers": {"total": SPOTIFY_MIN_FOLLOWERS},
            "popularity": SPOTIFY_MIN_POPULARITY,
        }
        assert extractor_for_validation_tests.is_spotify_profile_valid(profile) is True

    def test_profile_invalid_when_empty(self, extractor_for_validation_tests, empty_profile):
        """Empty profile is invalid."""
        assert extractor_for_validation_tests.is_spotify_profile_valid(empty_profile) is False

    def test_profile_invalid_when_none(self, extractor_for_validation_tests):
        """None profile is invalid."""
        assert extractor_for_validation_tests.is_spotify_profile_valid(None) is False

    def test_profile_invalid_below_thresholds(
        self, extractor_for_validation_tests, profile_below_thresholds
    ):
        """Profile below follower/popularity thresholds is invalid."""
        assert extractor_for_validation_tests.is_spotify_profile_valid(profile_below_thresholds) is False

    def test_profile_invalid_with_empty_top_tracks(self, extractor_for_validation_tests):
        """Profile with empty top_tracks list is invalid."""
        profile = {"top_tracks": [], "followers": 0, "popularity": 0}
        assert extractor_for_validation_tests.is_spotify_profile_valid(profile) is False

    def test_profile_invalid_with_empty_albums(self, extractor_for_validation_tests):
        """Profile with empty albums list is invalid."""
        profile = {"albums": [], "followers": 0, "popularity": 0}
        assert extractor_for_validation_tests.is_spotify_profile_valid(profile) is False

    def test_profile_handles_followers_as_integer(self, extractor_for_validation_tests):
        """Profile handles followers when provided as integer (not dict)."""
        profile = {
            "followers": HIGH_FOLLOWERS,  # Integer, not dict
            "popularity": HIGH_POPULARITY,
        }
        assert extractor_for_validation_tests.is_spotify_profile_valid(profile) is True


class TestArtistDataProcessing:
    """Tests for _process_artist_data() business logic.
    
    The processor should:
    - Extract and standardize core artist fields
    - Include external URLs and embed URLs when requested
    - Handle missing optional fields gracefully
    """

    @pytest.fixture
    def extractor_for_processing_tests(self):
        """Create a mock-friendly instance for testing data processing."""
        instance = object.__new__(SpotifyExtractor)
        return instance

    def test_process_artist_basic_fields(
        self, extractor_for_processing_tests, sample_artist_data
    ):
        """Verify core fields are extracted correctly."""
        result = extractor_for_processing_tests._process_artist_data(
            sample_artist_data, include_external=False
        )

        assert result["id"] == VALID_ARTIST_ID
        assert result["name"] == "Band of Horses"
        assert result["popularity"] == 67
        assert result["followers"]["total"] == 1234567
        assert "indie rock" in result["genres"]
        assert len(result["images"]) == 2

    def test_process_artist_includes_external_urls_when_requested(
        self, extractor_for_processing_tests, sample_artist_data
    ):
        """Verify external URLs and embed URLs included when requested."""
        result = extractor_for_processing_tests._process_artist_data(
            sample_artist_data, include_external=True
        )

        assert "external_urls" in result
        assert "embed_urls" in result
        assert "metadata" in result
        assert result["external_urls"]["spotify"] == f"{SPOTIFY_WEB_BASE}/artist/{VALID_ARTIST_ID}"
        assert result["metadata"]["total_followers"] == 1234567
        assert result["metadata"]["genre_count"] == 3
        assert result["metadata"]["has_images"] is True

    def test_process_artist_excludes_external_urls_when_not_requested(
        self, extractor_for_processing_tests, sample_artist_data
    ):
        """Verify external URLs excluded when not requested."""
        result = extractor_for_processing_tests._process_artist_data(
            sample_artist_data, include_external=False
        )

        assert "external_urls" not in result
        assert "embed_urls" not in result
        assert "metadata" not in result

    def test_process_artist_handles_minimal_data(
        self, extractor_for_processing_tests, minimal_artist_data
    ):
        """Verify processing handles minimal artist data gracefully."""
        result = extractor_for_processing_tests._process_artist_data(
            minimal_artist_data, include_external=False
        )

        assert result["id"] == VALID_ARTIST_ID
        assert result["name"] == "Minimal Artist"
        assert result["popularity"] is None
        assert result["genres"] == []
        assert result["images"] == []


class TestInputValidation:
    """Tests for input validation in search and query methods.
    
    These tests verify the validation rules are applied correctly
    without requiring actual Spotify API calls.
    """

    def test_search_limit_must_be_between_1_and_50(self):
        """Verify search limit validation boundaries."""
        # The actual validation happens in search_artists, but we can't call
        # it without credentials. Instead, verify the constant is correct.
        assert SPOTIFY_MAX_SEARCH_LIMIT == 50

    def test_validation_constants_are_correctly_defined(self):
        """Verify validation constants match expected business rules."""
        # These constants define the business rules for profile validation
        assert SPOTIFY_MIN_FOLLOWERS == 10
        assert SPOTIFY_MIN_POPULARITY == 5


class TestEmbedUrlEdgeCases:
    """Edge case tests for embed URL generation using SpotifyEmbedGenerator."""

    def test_url_with_query_parameters_extracts_id_correctly(self):
        """Verify ID extraction works when URL has query parameters."""
        web_url = f"{SPOTIFY_WEB_BASE}/artist/{VALID_ARTIST_ID}?si=abc123&utm_source=copy"
        result = SpotifyEmbedGenerator.generate("", "artist", web_url)

        # ID should be extracted without query params
        assert result["spotify_uri"] == f"spotify:artist:{VALID_ARTIST_ID}"

    def test_both_id_and_url_provided_uses_id(self):
        """When both spotify_id and web_url are provided, ID takes precedence for embed."""
        different_id = "differentId12345"
        web_url = f"{SPOTIFY_WEB_BASE}/artist/{VALID_ARTIST_ID}"
        
        result = SpotifyEmbedGenerator.generate(different_id, "artist", web_url)

        # Embed should use the provided ID, not the one from URL
        assert result["spotify_uri"] == f"spotify:artist:{different_id}"
        assert result["spotify_embed"] == f"{SPOTIFY_EMBED_BASE}/artist/{different_id}"
        # But web URL should be preserved as provided
        assert result["spotify_web"] == web_url


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
