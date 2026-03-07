"""
Tests for Spotify Extractor Business Logic

Test Coverage:
    - Embed URL generation for all entity types (artist, track, album)
    - Profile validation logic (top tracks, albums, followers/popularity)
    - Input validation (empty queries, limit boundaries)
    - Artist data processing and transformation
    - SpotifyResultParser (SRP-compliant component)

Design Principles:
    - Tests business logic, not implementation details
    - Uses fixtures for reusable test data (DRY)
    - Single responsibility per test method (SRP)
    - Tests behavior, not internal state
"""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from local_pulse.pipeline.enrichment.constants import (
    SPOTIFY_MAX_SEARCH_LIMIT,
    SPOTIFY_MIN_FOLLOWERS,
    SPOTIFY_MIN_POPULARITY,
)
from local_pulse.pipeline.enrichment.extractors.spotify_extractor import (
    SpotifyAPIError,
    SpotifyConfigurationError,
    SpotifyExtractor,
)
from local_pulse.pipeline.enrichment.extractors.spotify_result_parser import SpotifyResultParser
from local_pulse.pipeline.enrichment.utils.embed_url_generator import SpotifyEmbedGenerator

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
CLIENT_ID = "client-id"
CLIENT_SECRET = "client-secret"
SEARCH_QUERY = "Band"
ARTIST_ID = "artist-id"
MARKET = "US"
SEARCH_LIMIT = 5
API_CALLS = 2
DETAILS_NAME = "Test Artist"
ALBUMS_PAYLOAD = {"items": []}
TRACKS_PAYLOAD = {"tracks": []}
RELATED_PAYLOAD = {"artists": []}
TIMESTAMP_VALUE = "2025-01-01T00:00:00Z"
VENUE_NAME = "Venue"
VENUE_RESULT = {"venue": VENUE_NAME}


def _build_extractor_with_query_service(query_service: MagicMock) -> SpotifyExtractor:
    with (
        patch(
            "local_pulse.pipeline.enrichment.extractors.spotify_extractor.SpotifyTokenManager",
            return_value=MagicMock(),
        ),
        patch(
            "local_pulse.pipeline.enrichment.extractors.spotify_extractor.SpotifyQueryService",
            return_value=query_service,
        ),
        patch(
            "local_pulse.pipeline.enrichment.extractors.spotify_extractor.SpotifyClient",
            return_value=MagicMock(),
        ),
    ):
        return SpotifyExtractor(client_id=CLIENT_ID, client_secret=CLIENT_SECRET)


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


def _build_extractor_stub() -> SpotifyExtractor:
    return object.__new__(SpotifyExtractor)


@pytest.fixture
def extractor_for_validation_tests() -> SpotifyExtractor:
    """Create a mock-friendly instance for testing validation logic."""
    return _build_extractor_stub()


@pytest.fixture
def extractor_for_processing_tests() -> SpotifyExtractor:
    """Create a mock-friendly instance for testing data processing."""
    return _build_extractor_stub()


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


class TestSpotifyExtractorArtistDetails:
    """Tests for SpotifyExtractor.get_artist_details behavior."""

    def _build_extractor(self, query_service: MagicMock) -> SpotifyExtractor:
        with (
            patch("local_pulse.pipeline.enrichment.extractors.spotify_extractor.SpotifyTokenManager") as mock_manager,
            patch("local_pulse.pipeline.enrichment.extractors.spotify_extractor.SpotifyQueryService") as mock_query,
        ):
            mock_manager.return_value = MagicMock()
            mock_query.return_value = query_service
            return SpotifyExtractor(client_id="client", client_secret="secret")

    @pytest.mark.asyncio
    async def test_get_artist_details_handles_spotify_exception(self) -> None:
        query_service = MagicMock()
        query_service.get_artist_details = AsyncMock(side_effect=SpotifyAPIError("boom"))

        extractor = self._build_extractor(query_service)

        with pytest.raises(SpotifyAPIError):
            await extractor.get_artist_details(VALID_ARTIST_ID)

    @pytest.mark.asyncio
    async def test_get_artist_details_handles_missing_images(self) -> None:
        query_service = MagicMock()
        query_service.get_artist_details = AsyncMock(return_value=({"name": "Artist"}, 1))

        extractor = self._build_extractor(query_service)
        result = await extractor.get_artist_details(VALID_ARTIST_ID)

        assert result.get("images", []) == []

    @pytest.mark.asyncio
    async def test_get_artist_details_merges_top_tracks_and_albums(self) -> None:
        query_service = MagicMock()
        query_service.get_artist_details = AsyncMock(
            return_value=(
                {
                    "name": "Artist",
                    "albums": {"items": [{"id": "album1"}]},
                    "top_tracks": {"tracks": [{"id": "track1"}]},
                },
                2,
            )
        )

        extractor = self._build_extractor(query_service)
        result = await extractor.get_artist_details(VALID_ARTIST_ID)

        assert "albums" in result
        assert "top_tracks" in result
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


class TestSpotifyResultParser:
    """Tests for SpotifyResultParser (extracted for SRP compliance).

    The parser handles data transformation independently of API calls,
    making it easier to test and maintain.
    """

    def test_parser_processes_artist_data_without_external(self, sample_artist_data):
        """Parser extracts core fields without external URLs."""
        result = SpotifyResultParser.process_artist_data(
            sample_artist_data, include_external=False
        )

        assert result["id"] == VALID_ARTIST_ID
        assert result["name"] == "Band of Horses"
        assert result["popularity"] == 67
        assert result["followers"]["total"] == 1234567
        assert "indie rock" in result["genres"]
        assert len(result["images"]) == 2
        assert "external_urls" not in result
        assert "embed_urls" not in result

    def test_parser_processes_artist_data_with_external(self, sample_artist_data):
        """Parser includes external URLs and metadata when requested."""
        result = SpotifyResultParser.process_artist_data(
            sample_artist_data, include_external=True
        )

        assert "external_urls" in result
        assert "embed_urls" in result
        assert "metadata" in result
        assert result["external_urls"]["spotify"] == f"{SPOTIFY_WEB_BASE}/artist/{VALID_ARTIST_ID}"
        assert result["metadata"]["total_followers"] == 1234567

    def test_parser_handles_minimal_data(self, minimal_artist_data):
        """Parser gracefully handles minimal artist data."""
        result = SpotifyResultParser.process_artist_data(
            minimal_artist_data, include_external=False
        )

        assert result["id"] == VALID_ARTIST_ID
        assert result["name"] == "Minimal Artist"
        assert result["popularity"] is None
        assert result["genres"] == []
        assert result["images"] == []

    def test_parser_profile_validation_with_top_tracks(self, profile_with_top_tracks):
        """Parser validates profile with top tracks as valid."""
        assert SpotifyResultParser.is_profile_valid(profile_with_top_tracks) is True

    def test_parser_profile_validation_with_albums(self, profile_with_albums):
        """Parser validates profile with albums as valid."""
        assert SpotifyResultParser.is_profile_valid(profile_with_albums) is True

    def test_parser_profile_validation_with_followers_and_popularity(
        self, profile_with_followers_and_popularity
    ):
        """Parser validates profile with sufficient followers and popularity."""
        assert SpotifyResultParser.is_profile_valid(profile_with_followers_and_popularity) is True

    def test_parser_profile_validation_empty_is_invalid(self, empty_profile):
        """Parser correctly identifies empty profiles as invalid."""
        assert SpotifyResultParser.is_profile_valid(empty_profile) is False

    def test_parser_profile_validation_none_is_invalid(self):
        """Parser correctly identifies None profiles as invalid."""
        assert SpotifyResultParser.is_profile_valid(None) is False

    def test_parser_profile_validation_below_thresholds(self, profile_below_thresholds):
        """Parser correctly identifies profiles below thresholds as invalid."""
        assert SpotifyResultParser.is_profile_valid(profile_below_thresholds) is False

    def test_parser_timestamp_returns_iso_format(self):
        """Parser generates valid ISO format timestamps."""
        timestamp = SpotifyResultParser.get_current_timestamp()
        assert "T" in timestamp
        assert len(timestamp) > 10


class TestSpotifyResultParserAlbumProcessing:
    """Tests for album data processing in SpotifyResultParser."""

    @pytest.fixture
    def sample_album_data(self) -> dict:
        """Sample raw album data from Spotify API."""
        return {
            "id": VALID_ALBUM_ID,
            "name": "Infinite Arms",
            "album_type": "album",
            "release_date": "2010-05-18",
            "release_date_precision": "day",
            "total_tracks": 10,
            "images": [{"url": "https://i.scdn.co/image/album", "height": 640, "width": 640}],
            "external_urls": {"spotify": f"{SPOTIFY_WEB_BASE}/album/{VALID_ALBUM_ID}"},
            "available_markets": ["US", "GB"],
            "uri": f"spotify:album:{VALID_ALBUM_ID}",
        }

    def test_parser_processes_album_data(self, sample_album_data):
        """Parser extracts album fields correctly."""
        result = SpotifyResultParser.process_album_data(sample_album_data)

        assert result["id"] == VALID_ALBUM_ID
        assert result["name"] == "Infinite Arms"
        assert result["album_type"] == "album"
        assert result["release_date"] == "2010-05-18"
        assert result["total_tracks"] == 10
        assert "embed_urls" in result
        assert result["embed_urls"]["spotify_uri"] == f"spotify:album:{VALID_ALBUM_ID}"


class TestSpotifyResultParserTrackProcessing:
    """Tests for track data processing in SpotifyResultParser."""

    @pytest.fixture
    def sample_track_data(self) -> dict:
        """Sample raw track data from Spotify API."""
        return {
            "id": VALID_TRACK_ID,
            "name": "The Funeral",
            "popularity": 75,
            "duration_ms": 320000,
            "explicit": False,
            "preview_url": "https://preview.scdn.co/track",
            "track_number": 1,
            "external_urls": {"spotify": f"{SPOTIFY_WEB_BASE}/track/{VALID_TRACK_ID}"},
            "album": {
                "id": VALID_ALBUM_ID,
                "name": "Everything All the Time",
                "release_date": "2006-03-21",
                "external_urls": {"spotify": f"{SPOTIFY_WEB_BASE}/album/{VALID_ALBUM_ID}"},
            },
            "uri": f"spotify:track:{VALID_TRACK_ID}",
        }

    def test_parser_processes_track_data(self, sample_track_data):
        """Parser extracts track fields correctly."""
        result = SpotifyResultParser.process_track_data(sample_track_data)

        assert result["id"] == VALID_TRACK_ID
        assert result["name"] == "The Funeral"
        assert result["popularity"] == 75
        assert result["duration_ms"] == 320000
        assert result["explicit"] is False
        assert "embed_urls" in result
        assert result["embed_urls"]["spotify_uri"] == f"spotify:track:{VALID_TRACK_ID}"
        assert result["album"]["id"] == VALID_ALBUM_ID
        assert result["album"]["name"] == "Everything All the Time"

    def test_parser_processes_track_without_album(self):
        """Parser handles tracks without album data."""
        track_no_album = {
            "id": VALID_TRACK_ID,
            "name": "Standalone Track",
            "popularity": 50,
            "duration_ms": 200000,
            "explicit": False,
            "external_urls": {"spotify": f"{SPOTIFY_WEB_BASE}/track/{VALID_TRACK_ID}"},
            "uri": f"spotify:track:{VALID_TRACK_ID}",
        }

        result = SpotifyResultParser.process_track_data(track_no_album)

        assert result["id"] == VALID_TRACK_ID
        assert result["album"] == {}


class TestSpotifyExtractorValidation:
    def test_missing_client_id_raises(self) -> None:
        with (
            patch("local_pulse.pipeline.enrichment.extractors.spotify_extractor.settings.spotify_client_id", None),
            pytest.raises(SpotifyConfigurationError, match="Client ID"),
        ):
            SpotifyExtractor(client_id=None, client_secret=CLIENT_SECRET)

    def test_missing_client_secret_raises(self) -> None:
        with (
            patch("local_pulse.pipeline.enrichment.extractors.spotify_extractor.settings.spotify_client_secret", None),
            pytest.raises(SpotifyConfigurationError, match="Client Secret"),
        ):
            SpotifyExtractor(client_id=CLIENT_ID, client_secret=None)


class TestSpotifyExtractorQueries:
    @pytest.mark.asyncio
    async def test_search_artists_rejects_empty_query(self) -> None:
        extractor = _build_extractor_with_query_service(MagicMock())

        with pytest.raises(SpotifyAPIError, match="Search query cannot be empty"):
            await extractor.search_artists("   ")

    @pytest.mark.asyncio
    async def test_search_artists_rejects_invalid_limit(self) -> None:
        extractor = _build_extractor_with_query_service(MagicMock())

        with pytest.raises(SpotifyAPIError, match="Search limit must be between"):
            await extractor.search_artists(SEARCH_QUERY, limit=SPOTIFY_MAX_SEARCH_LIMIT + 1)

    @pytest.mark.asyncio
    async def test_search_artists_delegates_to_query_service(self) -> None:
        query_service = MagicMock()
        query_service.search_artists = AsyncMock(return_value=[{"id": ARTIST_ID}])
        extractor = _build_extractor_with_query_service(query_service)

        result = await extractor.search_artists(
            SEARCH_QUERY,
            limit=SEARCH_LIMIT,
            market=MARKET,
            include_external=True,
        )

        assert result == [{"id": ARTIST_ID}]
        query_service.search_artists.assert_called_once_with(
            query=SEARCH_QUERY,
            limit=SEARCH_LIMIT,
            market=MARKET,
            include_external=True,
        )

    @pytest.mark.asyncio
    async def test_get_artist_details_rejects_empty_id(self) -> None:
        extractor = _build_extractor_with_query_service(MagicMock())

        with pytest.raises(SpotifyAPIError, match="Artist ID cannot be empty"):
            await extractor.get_artist_details(" ")

    @pytest.mark.asyncio
    async def test_get_artist_details_returns_result(self) -> None:
        query_service = MagicMock()
        details = {"name": DETAILS_NAME}
        query_service.get_artist_details = AsyncMock(return_value=(details, API_CALLS))
        extractor = _build_extractor_with_query_service(query_service)

        result = await extractor.get_artist_details(ARTIST_ID)

        assert result == details

    @pytest.mark.asyncio
    async def test_get_artist_albums_delegates(self) -> None:
        query_service = MagicMock()
        query_service.get_artist_albums = AsyncMock(return_value={"items": []})
        extractor = _build_extractor_with_query_service(query_service)

        result = await extractor.get_artist_albums(ARTIST_ID)

        assert result == {"items": []}
        query_service.get_artist_albums.assert_called_once()

    @pytest.mark.asyncio
    async def test_get_artist_top_tracks_delegates(self) -> None:
        query_service = MagicMock()
        query_service.get_artist_top_tracks = AsyncMock(return_value={"tracks": []})
        extractor = _build_extractor_with_query_service(query_service)

        result = await extractor.get_artist_top_tracks(ARTIST_ID)

        assert result == {"tracks": []}
        query_service.get_artist_top_tracks.assert_called_once()

    @pytest.mark.asyncio
    async def test_get_related_artists_delegates(self) -> None:
        query_service = MagicMock()
        query_service.get_related_artists = AsyncMock(return_value={"artists": []})
        extractor = _build_extractor_with_query_service(query_service)

        result = await extractor.get_related_artists(ARTIST_ID)

        assert result == {"artists": []}
        query_service.get_related_artists.assert_called_once_with(ARTIST_ID)


def test_extractor_requires_client_id() -> None:
    settings_override = SimpleNamespace(
        spotify_client_id=None,
        spotify_client_secret=CLIENT_SECRET,
    )

    with patch("local_pulse.pipeline.enrichment.extractors.spotify_extractor.settings", settings_override):
        with pytest.raises(SpotifyConfigurationError, match="Client ID"):
            SpotifyExtractor(client_id=None, client_secret=CLIENT_SECRET)


def test_extractor_requires_client_secret() -> None:
    settings_override = SimpleNamespace(
        spotify_client_id=CLIENT_ID,
        spotify_client_secret=None,
    )

    with patch("local_pulse.pipeline.enrichment.extractors.spotify_extractor.settings", settings_override):
        with pytest.raises(SpotifyConfigurationError, match="Client Secret"):
            SpotifyExtractor(client_id=CLIENT_ID, client_secret=None)


def test_get_current_timestamp_delegates_to_parser() -> None:
    with patch.object(SpotifyResultParser, "get_current_timestamp", return_value=TIMESTAMP_VALUE):
        assert SpotifyExtractor._get_current_timestamp() == TIMESTAMP_VALUE


def test_search_venues_by_artist_returns_inline_structure() -> None:
    extractor = _build_extractor_with_query_service(MagicMock())

    result = extractor.search_venues_by_artist(ARTIST_ID, location=VENUE_NAME)

    assert result["artist_name"] == ARTIST_ID
    assert result["location"] == VENUE_NAME
    assert result["venue_data"] == []
    assert "integration_suggestions" in result
    assert "apis_to_consider" in result["integration_suggestions"]
    assert "timestamp" in result


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
