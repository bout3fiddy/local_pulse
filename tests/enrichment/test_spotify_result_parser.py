"""
Tests for SpotifyResultParser - Spotify API Response Transformation.

Tests the static methods that transform raw Spotify API responses into
standardized data structures.
"""

from unittest.mock import patch

import pytest

from local_pulse.pipeline.enrichment.extractors.spotify_result_parser import SpotifyResultParser
from local_pulse.pipeline.enrichment.constants import SPOTIFY_MIN_FOLLOWERS, SPOTIFY_MIN_POPULARITY

# =============================================================================
# Test Fixtures
# =============================================================================


@pytest.fixture
def basic_artist_data() -> dict:
    """Raw artist data from Spotify API."""
    return {
        "id": "artist123",
        "name": "Test Artist",
        "popularity": 75,
        "followers": {"total": 1000},
        "genres": ["rock", "alternative"],
        "images": [{"url": "https://example.com/image.jpg", "height": 300, "width": 300}],
        "uri": "spotify:artist:artist123",
        "href": "https://api.spotify.com/v1/artists/artist123",
        "external_urls": {"spotify": "https://open.spotify.com/artist/artist123"},
    }


@pytest.fixture
def minimal_artist_data() -> dict:
    """Artist data with minimal fields."""
    return {
        "id": "minimal123",
        "name": "Minimal Artist",
    }


@pytest.fixture
def basic_album_data() -> dict:
    """Raw album data from Spotify API."""
    return {
        "id": "album456",
        "name": "Test Album",
        "album_type": "album",
        "release_date": "2023-06-15",
        "release_date_precision": "day",
        "total_tracks": 12,
        "images": [{"url": "https://example.com/album.jpg", "height": 640, "width": 640}],
        "external_urls": {"spotify": "https://open.spotify.com/album/album456"},
        "available_markets": ["US", "NL", "GB"],
        "uri": "spotify:album:album456",
    }


@pytest.fixture
def basic_track_data() -> dict:
    """Raw track data from Spotify API."""
    return {
        "id": "track789",
        "name": "Test Track",
        "popularity": 80,
        "duration_ms": 240000,
        "explicit": False,
        "preview_url": "https://example.com/preview.mp3",
        "track_number": 5,
        "external_urls": {"spotify": "https://open.spotify.com/track/track789"},
        "uri": "spotify:track:track789",
        "album": {
            "id": "album456",
            "name": "Test Album",
            "release_date": "2023-06-15",
            "external_urls": {"spotify": "https://open.spotify.com/album/album456"},
        },
    }


@pytest.fixture
def track_data_without_album() -> dict:
    """Track data without album information."""
    return {
        "id": "track_no_album",
        "name": "Orphan Track",
        "popularity": 50,
        "duration_ms": 180000,
        "explicit": True,
        "preview_url": None,
        "track_number": 1,
        "external_urls": {"spotify": "https://open.spotify.com/track/track_no_album"},
        "uri": "spotify:track:track_no_album",
    }


# =============================================================================
# Tests for process_artist_data
# =============================================================================


class TestProcessArtistDataBasic:
    """Tests for basic artist data processing without external URLs."""

    def test_basic_fields_extraction(self, basic_artist_data: dict) -> None:
        """Test that basic artist fields are correctly extracted."""
        result = SpotifyResultParser.process_artist_data(basic_artist_data)

        assert result["id"] == "artist123"
        assert result["name"] == "Test Artist"
        assert result["popularity"] == 75
        assert result["followers"] == {"total": 1000}
        assert result["genres"] == ["rock", "alternative"]
        assert len(result["images"]) == 1
        assert result["uri"] == "spotify:artist:artist123"
        assert result["href"] == "https://api.spotify.com/v1/artists/artist123"

    def test_minimal_artist_with_defaults(self, minimal_artist_data: dict) -> None:
        """Test that missing fields get default values."""
        result = SpotifyResultParser.process_artist_data(minimal_artist_data)

        assert result["id"] == "minimal123"
        assert result["name"] == "Minimal Artist"
        assert result["popularity"] is None
        assert result["followers"] == {}
        assert result["genres"] == []
        assert result["images"] == []
        assert result["uri"] is None
        assert result["href"] is None

    def test_no_external_data_by_default(self, basic_artist_data: dict) -> None:
        """Test that external URLs are not included by default."""
        result = SpotifyResultParser.process_artist_data(basic_artist_data)

        assert "external_urls" not in result
        assert "embed_urls" not in result
        assert "metadata" not in result


class TestProcessArtistDataWithExternalUrls:
    """Tests for artist data processing with external URLs included."""

    def test_external_urls_included(self, basic_artist_data: dict) -> None:
        """Test that external URLs are included when flag is set."""
        result = SpotifyResultParser.process_artist_data(basic_artist_data, include_external=True)

        assert "external_urls" in result
        assert result["external_urls"]["spotify"] == "https://open.spotify.com/artist/artist123"

    def test_embed_urls_generated(self, basic_artist_data: dict) -> None:
        """Test that embed URLs are generated correctly."""
        result = SpotifyResultParser.process_artist_data(basic_artist_data, include_external=True)

        assert "embed_urls" in result
        embed_urls = result["embed_urls"]
        assert "spotify_web" in embed_urls
        assert "spotify_uri" in embed_urls
        assert "spotify_embed" in embed_urls

    def test_metadata_populated(self, basic_artist_data: dict) -> None:
        """Test that metadata section is populated."""
        result = SpotifyResultParser.process_artist_data(basic_artist_data, include_external=True)

        assert "metadata" in result
        metadata = result["metadata"]
        assert metadata["total_followers"] == 1000
        assert metadata["genre_count"] == 2
        assert metadata["image_count"] == 1
        assert metadata["has_images"] is True
        assert metadata["spotify_url"] == "https://open.spotify.com/artist/artist123"
        assert metadata["spotify_uri"] == "spotify:artist:artist123"
        assert "extraction_timestamp" in metadata

    def test_metadata_with_empty_fields(self, minimal_artist_data: dict) -> None:
        """Test metadata with minimal artist data."""
        result = SpotifyResultParser.process_artist_data(minimal_artist_data, include_external=True)

        metadata = result["metadata"]
        assert metadata["total_followers"] == 0
        assert metadata["genre_count"] == 0
        assert metadata["image_count"] == 0
        assert metadata["has_images"] is False


# =============================================================================
# Tests for process_album_data
# =============================================================================


class TestProcessAlbumData:
    """Tests for album data processing."""

    def test_complete_album_extraction(self, basic_album_data: dict) -> None:
        """Test that all album fields are correctly extracted."""
        result = SpotifyResultParser.process_album_data(basic_album_data)

        assert result["id"] == "album456"
        assert result["name"] == "Test Album"
        assert result["album_type"] == "album"
        assert result["release_date"] == "2023-06-15"
        assert result["release_date_precision"] == "day"
        assert result["total_tracks"] == 12
        assert len(result["images"]) == 1
        assert result["markets"] == ["US", "NL", "GB"]
        assert result["uri"] == "spotify:album:album456"

    def test_album_external_urls(self, basic_album_data: dict) -> None:
        """Test that album external URLs are extracted."""
        result = SpotifyResultParser.process_album_data(basic_album_data)

        assert "external_urls" in result
        assert result["external_urls"]["spotify"] == "https://open.spotify.com/album/album456"

    def test_album_embed_urls_generated(self, basic_album_data: dict) -> None:
        """Test that album embed URLs are generated."""
        result = SpotifyResultParser.process_album_data(basic_album_data)

        assert "embed_urls" in result
        embed_urls = result["embed_urls"]
        assert "spotify_embed" in embed_urls
        assert "album456" in embed_urls["spotify_embed"]

    def test_album_with_missing_fields(self) -> None:
        """Test album with minimal fields."""
        minimal_album = {"id": "album_minimal", "name": "Minimal Album"}
        result = SpotifyResultParser.process_album_data(minimal_album)

        assert result["id"] == "album_minimal"
        assert result["name"] == "Minimal Album"
        assert result["album_type"] is None
        assert result["release_date"] is None
        assert result["images"] == []
        assert result["markets"] == []


# =============================================================================
# Tests for process_track_data
# =============================================================================


class TestProcessTrackData:
    """Tests for track data processing."""

    def test_complete_track_extraction(self, basic_track_data: dict) -> None:
        """Test that all track fields are correctly extracted."""
        result = SpotifyResultParser.process_track_data(basic_track_data)

        assert result["id"] == "track789"
        assert result["name"] == "Test Track"
        assert result["popularity"] == 80
        assert result["duration_ms"] == 240000
        assert result["explicit"] is False
        assert result["preview_url"] == "https://example.com/preview.mp3"
        assert result["track_number"] == 5
        assert result["uri"] == "spotify:track:track789"

    def test_track_external_urls(self, basic_track_data: dict) -> None:
        """Test that track external URLs are extracted."""
        result = SpotifyResultParser.process_track_data(basic_track_data)

        assert "external_urls" in result
        assert result["external_urls"]["spotify"] == "https://open.spotify.com/track/track789"

    def test_track_embed_urls_generated(self, basic_track_data: dict) -> None:
        """Test that track embed URLs are generated."""
        result = SpotifyResultParser.process_track_data(basic_track_data)

        assert "embed_urls" in result
        embed_urls = result["embed_urls"]
        assert "spotify_embed" in embed_urls
        assert "track789" in embed_urls["spotify_embed"]

    def test_track_with_nested_album_data(self, basic_track_data: dict) -> None:
        """Test that nested album data is correctly processed."""
        result = SpotifyResultParser.process_track_data(basic_track_data)

        assert "album" in result
        album = result["album"]
        assert album["id"] == "album456"
        assert album["name"] == "Test Album"
        assert album["release_date"] == "2023-06-15"
        assert "external_urls" in album
        assert "embed_urls" in album

    def test_track_without_album_returns_empty_album(self, track_data_without_album: dict) -> None:
        """Test that track without album returns empty album dict."""
        result = SpotifyResultParser.process_track_data(track_data_without_album)

        assert result["album"] == {}

    def test_track_with_empty_album(self) -> None:
        """Test track with empty album dict."""
        track_with_empty_album = {
            "id": "track_empty_album",
            "name": "Track Empty Album",
            "album": {},
        }
        result = SpotifyResultParser.process_track_data(track_with_empty_album)

        # Empty dict is falsy, so album should be empty
        assert result["album"] == {}


# =============================================================================
# Tests for is_profile_valid
# =============================================================================


class TestIsProfileValidWithTopTracks:
    """Tests for profile validation with top tracks."""

    def test_profile_with_top_tracks_list_is_valid(self) -> None:
        """Test that profile with top tracks list is valid."""
        spotify_data = {
            "top_tracks": [{"id": "track1", "name": "Track 1"}],
        }
        assert SpotifyResultParser.is_profile_valid(spotify_data) is True

    def test_profile_with_top_tracks_dict_format_is_valid(self) -> None:
        """Test that profile with top tracks in dict format is valid."""
        spotify_data = {
            "top_tracks": {"tracks": [{"id": "track1", "name": "Track 1"}]},
        }
        assert SpotifyResultParser.is_profile_valid(spotify_data) is True

    def test_profile_with_empty_top_tracks_list_is_not_valid_alone(self) -> None:
        """Test that empty top tracks list doesn't make profile valid by itself."""
        spotify_data = {
            "top_tracks": [],
            "followers": 0,
            "popularity": 0,
        }
        assert SpotifyResultParser.is_profile_valid(spotify_data) is False

    def test_profile_with_empty_top_tracks_dict_is_not_valid_alone(self) -> None:
        """Test that empty top tracks dict doesn't make profile valid by itself."""
        spotify_data = {
            "top_tracks": {"tracks": []},
            "followers": 0,
            "popularity": 0,
        }
        assert SpotifyResultParser.is_profile_valid(spotify_data) is False


class TestIsProfileValidWithAlbums:
    """Tests for profile validation with albums."""

    def test_profile_with_albums_list_is_valid(self) -> None:
        """Test that profile with albums list is valid."""
        spotify_data = {
            "albums": [{"id": "album1", "name": "Album 1"}],
        }
        assert SpotifyResultParser.is_profile_valid(spotify_data) is True

    def test_profile_with_albums_dict_format_is_valid(self) -> None:
        """Test that profile with albums in dict format (items key) is valid."""
        spotify_data = {
            "albums": {"items": [{"id": "album1", "name": "Album 1"}]},
        }
        assert SpotifyResultParser.is_profile_valid(spotify_data) is True

    def test_profile_with_empty_albums_list_is_not_valid_alone(self) -> None:
        """Test that empty albums list doesn't make profile valid by itself."""
        spotify_data = {
            "albums": [],
            "followers": 0,
            "popularity": 0,
        }
        assert SpotifyResultParser.is_profile_valid(spotify_data) is False

    def test_profile_with_empty_albums_dict_is_not_valid_alone(self) -> None:
        """Test that empty albums dict doesn't make profile valid by itself."""
        spotify_data = {
            "albums": {"items": []},
            "followers": 0,
            "popularity": 0,
        }
        assert SpotifyResultParser.is_profile_valid(spotify_data) is False


class TestIsProfileValidByFollowersThreshold:
    """Tests for profile validation by followers and popularity thresholds."""

    def test_profile_valid_with_followers_and_popularity_threshold(self) -> None:
        """Test profile is valid when meeting both thresholds."""
        spotify_data = {
            "followers": {"total": SPOTIFY_MIN_FOLLOWERS},
            "popularity": SPOTIFY_MIN_POPULARITY,
        }
        assert SpotifyResultParser.is_profile_valid(spotify_data) is True

    def test_profile_valid_with_followers_as_int(self) -> None:
        """Test profile is valid when followers is an int (not dict)."""
        spotify_data = {
            "followers": SPOTIFY_MIN_FOLLOWERS,
            "popularity": SPOTIFY_MIN_POPULARITY,
        }
        assert SpotifyResultParser.is_profile_valid(spotify_data) is True

    def test_profile_invalid_below_followers_threshold(self) -> None:
        """Test profile is invalid below followers threshold."""
        spotify_data = {
            "followers": {"total": SPOTIFY_MIN_FOLLOWERS - 1},
            "popularity": SPOTIFY_MIN_POPULARITY,
        }
        assert SpotifyResultParser.is_profile_valid(spotify_data) is False

    def test_profile_invalid_below_popularity_threshold(self) -> None:
        """Test profile is invalid below popularity threshold."""
        spotify_data = {
            "followers": {"total": SPOTIFY_MIN_FOLLOWERS},
            "popularity": SPOTIFY_MIN_POPULARITY - 1,
        }
        assert SpotifyResultParser.is_profile_valid(spotify_data) is False

    def test_profile_invalid_below_both_thresholds(self) -> None:
        """Test profile is invalid below both thresholds."""
        spotify_data = {
            "followers": {"total": 0},
            "popularity": 0,
        }
        assert SpotifyResultParser.is_profile_valid(spotify_data) is False

    def test_profile_valid_well_above_thresholds(self) -> None:
        """Test profile is valid well above thresholds."""
        spotify_data = {
            "followers": {"total": 100000},
            "popularity": 80,
        }
        assert SpotifyResultParser.is_profile_valid(spotify_data) is True


class TestIsProfileValidEmptyReturnsfalse:
    """Tests for is_profile_valid with None/empty data."""

    def test_none_data_returns_false(self) -> None:
        """Test that None data returns False."""
        assert SpotifyResultParser.is_profile_valid(None) is False

    def test_empty_dict_returns_false(self) -> None:
        """Test that empty dict returns False."""
        assert SpotifyResultParser.is_profile_valid({}) is False

    def test_dict_with_only_zeros_returns_false(self) -> None:
        """Test that dict with only zero values returns False."""
        spotify_data = {
            "followers": 0,
            "popularity": 0,
        }
        assert SpotifyResultParser.is_profile_valid(spotify_data) is False

    def test_dict_with_missing_optional_fields_returns_false(self) -> None:
        """Test that None for top_tracks/albums doesn't make profile valid."""
        spotify_data = {
            "top_tracks": None,
            "albums": None,
        }
        assert SpotifyResultParser.is_profile_valid(spotify_data) is False


# =============================================================================
# Tests for get_current_timestamp
# =============================================================================


class TestGetCurrentTimestamp:
    """Tests for timestamp generation."""

    def test_returns_iso_format(self) -> None:
        """Test that timestamp is in ISO format."""
        timestamp = SpotifyResultParser.get_current_timestamp()

        # Should be in ISO format: YYYY-MM-DDTHH:MM:SS.ffffff
        assert "T" in timestamp
        assert len(timestamp) >= 19  # At minimum YYYY-MM-DDTHH:MM:SS

    def test_returns_string(self) -> None:
        """Test that timestamp returns a string."""
        timestamp = SpotifyResultParser.get_current_timestamp()
        assert isinstance(timestamp, str)

    @patch("local_pulse.pipeline.enrichment.extractors.spotify_result_parser.datetime")
    def test_uses_current_datetime(self, mock_datetime) -> None:
        """Test that get_current_timestamp uses datetime.now()."""
        mock_datetime.now.return_value.isoformat.return_value = "2024-01-15T10:30:00"

        result = SpotifyResultParser.get_current_timestamp()

        mock_datetime.now.assert_called_once()
        assert result == "2024-01-15T10:30:00"
