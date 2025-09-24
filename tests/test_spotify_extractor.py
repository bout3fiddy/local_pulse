"""
Test Suite for Spotify Extractor

Purpose:
    Comprehensive test coverage for the Spotify API extractor including unit tests
    for all major functionality, error handling, cost tracking, and integration tests.

Test Coverage:
    - SpotifyExtractor initialization and configuration
    - Artist search functionality with various parameters
    - Detailed artist information extraction
    - Album, track, and related artist retrieval
    - Cost calculation and tracking integration
    - Error handling for API failures and configuration issues
    - Rich display formatting functions
    - Command-line interface functionality

Design Decisions:
    - Mock external API calls to avoid dependency on actual Spotify API
    - Test both success and failure scenarios comprehensively
    - Validate data structure consistency and completeness
    - Test cost tracking integration with realistic scenarios
    - Use fixtures for common test data and configurations
"""

import pytest
import json
import os
from unittest.mock import Mock, patch, MagicMock
from typing import Dict, List, Any

# Import the module under test
from de_onderbuik.extractors.spotify_extractor import (
    SpotifyExtractor,
    SpotifyAPIError,
    SpotifyConfigurationError,
    display_rich_artist_results,
    SPOTIFY_RATE_LIMITS
)
from de_onderbuik.utils.cost_calculator import APIProvider


# Test fixtures
@pytest.fixture
def mock_spotify_credentials():
    """Mock Spotify API credentials for testing."""
    return {
        "client_id": "test_client_id_12345",
        "client_secret": "test_client_secret_67890"
    }


@pytest.fixture
def sample_artist_data():
    """Sample artist data matching Spotify API response format."""
    return {
        "id": "4Z8W4fKeB5YxbusRsdQVPb",
        "name": "Radiohead",
        "popularity": 85,
        "followers": {"total": 5234567, "href": None},
        "genres": ["alternative rock", "art rock", "electronic", "experimental rock"],
        "images": [
            {
                "url": "https://i.scdn.co/image/ab6761610000e5eb5d6b8f0c8b1b3f5e5f5e5f5e",
                "height": 640,
                "width": 640
            }
        ],
        "external_urls": {"spotify": "https://open.spotify.com/artist/4Z8W4fKeB5YxbusRsdQVPb"},
        "uri": "spotify:artist:4Z8W4fKeB5YxbusRsdQVPb",
        "href": "https://api.spotify.com/v1/artists/4Z8W4fKeB5YxbusRsdQVPb"
    }


@pytest.fixture
def sample_search_response(sample_artist_data):
    """Sample search response from Spotify API."""
    return {
        "artists": {
            "href": "https://api.spotify.com/v1/search",
            "items": [sample_artist_data],
            "limit": 20,
            "next": None,
            "offset": 0,
            "previous": None,
            "total": 1
        }
    }


@pytest.fixture
def sample_albums_data():
    """Sample albums data for artist."""
    return {
        "href": "https://api.spotify.com/v1/artists/4Z8W4fKeB5YxbusRsdQVPb/albums",
        "items": [
            {
                "id": "6400dnyeDyD2mIFHfkwHdN",
                "name": "OK Computer",
                "album_type": "album",
                "release_date": "1997-06-16",
                "release_date_precision": "day",
                "total_tracks": 12,
                "images": [{"url": "https://i.scdn.co/image/album1", "height": 640, "width": 640}],
                "external_urls": {"spotify": "https://open.spotify.com/album/6400dnyeDyD2mIFHfkwHdN"},
                "available_markets": ["US", "GB", "CA"],
                "uri": "spotify:album:6400dnyeDyD2mIFHfkwHdN"
            },
            {
                "id": "7dxKtc08dYeRVHt3p9CZJn",
                "name": "In Rainbows",
                "album_type": "album",
                "release_date": "2007-10-10",
                "release_date_precision": "day",
                "total_tracks": 10,
                "images": [{"url": "https://i.scdn.co/image/album2", "height": 640, "width": 640}],
                "external_urls": {"spotify": "https://open.spotify.com/album/7dxKtc08dYeRVHt3p9CZJn"},
                "available_markets": ["US", "GB", "CA"],
                "uri": "spotify:album:7dxKtc08dYeRVHt3p9CZJn"
            }
        ],
        "limit": 50,
        "next": None,
        "offset": 0,
        "previous": None,
        "total": 2
    }


@pytest.fixture
def sample_top_tracks_data():
    """Sample top tracks data for artist."""
    return {
        "tracks": [
            {
                "id": "15WzzFhUDXnmT9zR3kMgqT",
                "name": "Creep",
                "popularity": 88,
                "duration_ms": 238266,
                "explicit": False,
                "preview_url": "https://p.scdn.co/mp3-preview/track1",
                "track_number": 2,
                "album": {
                    "id": "6400dnyeDyD2mIFHfkwHdN",
                    "name": "Pablo Honey",
                    "release_date": "1993-02-22"
                },
                "external_urls": {"spotify": "https://open.spotify.com/track/15WzzFhUDXnmT9zR3kMgqT"},
                "uri": "spotify:track:15WzzFhUDXnmT9zR3kMgqT"
            }
        ]
    }


@pytest.fixture
def sample_related_artists_data():
    """Sample related artists data."""
    return {
        "artists": [
            {
                "id": "776Uo845nYHJpNaStv1Ds4",
                "name": "Thom Yorke",
                "popularity": 65,
                "followers": {"total": 1234567},
                "genres": ["alternative rock", "electronic"],
                "images": [{"url": "https://i.scdn.co/image/related1", "height": 640, "width": 640}],
                "external_urls": {"spotify": "https://open.spotify.com/artist/776Uo845nYHJpNaStv1Ds4"},
                "uri": "spotify:artist:776Uo845nYHJpNaStv1Ds4",
                "href": "https://api.spotify.com/v1/artists/776Uo845nYHJpNaStv1Ds4"
            }
        ]
    }


class TestSpotifyExtractorInitialization:
    """Test SpotifyExtractor initialization and configuration."""
    
    def test_initialization_with_credentials(self, mock_spotify_credentials):
        """Test successful initialization with provided credentials."""
        with patch('de_onderbuik.extractors.spotify_extractor.spotipy') as mock_spotipy, \
             patch('de_onderbuik.extractors.spotify_extractor.SpotifyClientCredentials') as mock_creds:
            
            # Mock the Spotify client
            mock_client = Mock()
            mock_client.search.return_value = {"artists": {"items": []}}
            mock_spotipy.Spotify.return_value = mock_client
            
            # Initialize extractor
            extractor = SpotifyExtractor(
                client_id=mock_spotify_credentials["client_id"],
                client_secret=mock_spotify_credentials["client_secret"]
            )
            
            assert extractor.client_id == mock_spotify_credentials["client_id"]
            assert extractor.client_secret == mock_spotify_credentials["client_secret"]
            assert extractor.timeout == 30.0  # Default timeout
            assert extractor.client == mock_client
    
    def test_initialization_with_env_vars(self, mock_spotify_credentials):
        """Test initialization using environment variables."""
        with patch.dict(os.environ, {
            'SPOTIFY_CLIENT_ID': mock_spotify_credentials["client_id"],
            'SPOTIFY_CLIENT_SECRET': mock_spotify_credentials["client_secret"]
        }), \
        patch('de_onderbuik.extractors.spotify_extractor.spotipy') as mock_spotipy, \
        patch('de_onderbuik.extractors.spotify_extractor.SpotifyClientCredentials'):
            
            mock_client = Mock()
            mock_client.search.return_value = {"artists": {"items": []}}
            mock_spotipy.Spotify.return_value = mock_client
            
            extractor = SpotifyExtractor()
            
            assert extractor.client_id == mock_spotify_credentials["client_id"]
            assert extractor.client_secret == mock_spotify_credentials["client_secret"]
    
    def test_initialization_missing_client_id(self):
        """Test initialization failure when client ID is missing."""
        with patch('de_onderbuik.extractors.spotify_extractor.spotipy'):
            with pytest.raises(SpotifyConfigurationError) as exc_info:
                SpotifyExtractor(client_secret="test_secret")
            
            assert "Client ID is required" in str(exc_info.value)
    
    def test_initialization_missing_client_secret(self):
        """Test initialization failure when client secret is missing."""
        with patch('de_onderbuik.extractors.spotify_extractor.spotipy'):
            with pytest.raises(SpotifyConfigurationError) as exc_info:
                SpotifyExtractor(client_id="test_id")
            
            assert "Client Secret is required" in str(exc_info.value)
    
    def test_initialization_missing_spotipy_library(self):
        """Test initialization failure when spotipy is not installed."""
        with patch('de_onderbuik.extractors.spotify_extractor.spotipy', None):
            with pytest.raises(SpotifyConfigurationError) as exc_info:
                SpotifyExtractor(client_id="test_id", client_secret="test_secret")
            
            assert "spotipy library is required" in str(exc_info.value)
    
    def test_connection_test_failure(self, mock_spotify_credentials):
        """Test initialization failure when connection test fails."""
        with patch('de_onderbuik.extractors.spotify_extractor.spotipy') as mock_spotipy, \
             patch('de_onderbuik.extractors.spotify_extractor.SpotifyClientCredentials'):
            
            # Mock client that fails connection test
            mock_client = Mock()
            mock_client.search.side_effect = Exception("Connection failed")
            mock_spotipy.Spotify.return_value = mock_client
            
            with pytest.raises(SpotifyConfigurationError) as exc_info:
                SpotifyExtractor(**mock_spotify_credentials)
            
            assert "Failed to connect to Spotify API" in str(exc_info.value)


class TestSpotifyExtractorArtistSearch:
    """Test artist search functionality."""
    
    @pytest.fixture
    def mock_extractor(self, mock_spotify_credentials, sample_search_response):
        """Create a mock SpotifyExtractor for testing."""
        with patch('de_onderbuik.extractors.spotify_extractor.spotipy') as mock_spotipy, \
             patch('de_onderbuik.extractors.spotify_extractor.SpotifyClientCredentials'):
            
            mock_client = Mock()
            mock_client.search.return_value = sample_search_response
            mock_spotipy.Spotify.return_value = mock_client
            
            extractor = SpotifyExtractor(**mock_spotify_credentials)
            extractor.client = mock_client
            return extractor
    
    def test_successful_artist_search(self, mock_extractor, sample_search_response):
        """Test successful artist search with results."""
        results = mock_extractor.search_artists("Radiohead")
        
        assert len(results) == 1
        assert results[0]["name"] == "Radiohead"
        assert results[0]["id"] == "4Z8W4fKeB5YxbusRsdQVPb"
        assert results[0]["popularity"] == 85
        assert "alternative rock" in results[0]["genres"]
        assert results[0]["followers"]["total"] == 5234567
    
    def test_search_with_parameters(self, mock_extractor):
        """Test artist search with custom parameters."""
        mock_extractor.search_artists(
            query="indie rock",
            limit=10,
            market="GB",
            include_external=True
        )
        
        # Verify the search was called with correct parameters
        mock_extractor.client.search.assert_called_with(
            q="indie rock",
            type="artist",
            limit=10,
            market="GB"
        )
    
    def test_search_empty_query(self, mock_extractor):
        """Test artist search with empty query."""
        with pytest.raises(SpotifyAPIError) as exc_info:
            mock_extractor.search_artists("")
        
        assert "Search query cannot be empty" in str(exc_info.value)
    
    def test_search_invalid_limit(self, mock_extractor):
        """Test artist search with invalid limit values."""
        with pytest.raises(SpotifyAPIError) as exc_info:
            mock_extractor.search_artists("test", limit=0)
        
        assert "Search limit must be between 1 and 50" in str(exc_info.value)
        
        with pytest.raises(SpotifyAPIError) as exc_info:
            mock_extractor.search_artists("test", limit=51)
        
        assert "Search limit must be between 1 and 50" in str(exc_info.value)
    
    def test_search_api_error(self, mock_extractor):
        """Test handling of Spotify API errors during search."""
        from spotipy.exceptions import SpotifyException
        
        mock_extractor.client.search.side_effect = SpotifyException(
            http_status=429, 
            code=-1, 
            msg="Rate limit exceeded"
        )
        
        with pytest.raises(SpotifyAPIError) as exc_info:
            mock_extractor.search_artists("test")
        
        assert "Failed to search artists" in str(exc_info.value)
    
    def test_search_no_results(self, mock_extractor):
        """Test artist search with no results."""
        mock_extractor.client.search.return_value = {"artists": {"items": []}}
        
        results = mock_extractor.search_artists("nonexistentartist12345")
        
        assert len(results) == 0
        assert isinstance(results, list)


class TestSpotifyExtractorArtistDetails:
    """Test detailed artist information extraction."""
    
    @pytest.fixture
    def mock_extractor_with_details(
        self, 
        mock_spotify_credentials, 
        sample_artist_data,
        sample_albums_data,
        sample_top_tracks_data,
        sample_related_artists_data
    ):
        """Create mock extractor with detailed data responses."""
        with patch('de_onderbuik.extractors.spotify_extractor.spotipy') as mock_spotipy, \
             patch('de_onderbuik.extractors.spotify_extractor.SpotifyClientCredentials'):
            
            mock_client = Mock()
            mock_client.search.return_value = {"artists": {"items": []}}
            mock_client.artist.return_value = sample_artist_data
            mock_client.artist_albums.return_value = sample_albums_data
            mock_client.artist_top_tracks.return_value = sample_top_tracks_data
            mock_client.recommendations.return_value = {
                "tracks": [
                    {
                        "artists": [{"id": "test_artist_1", "name": "Test Artist 1", "external_urls": {}}]
                    },
                    {
                        "artists": [{"id": "test_artist_2", "name": "Test Artist 2", "external_urls": {}}]
                    }
                ]
            }
            mock_client.artist.return_value = {
                "id": "test_artist_1",
                "name": "Test Artist 1",
                "popularity": 65,
                "followers": {"total": 100000},
                "genres": ["rock"],
                "external_urls": {"spotify": "https://open.spotify.com/artist/test_artist_1"}
            }
            mock_spotipy.Spotify.return_value = mock_client
            
            extractor = SpotifyExtractor(**mock_spotify_credentials)
            return extractor
    
    def test_get_artist_details_full(self, mock_extractor_with_details):
        """Test getting full artist details with all components."""
        artist_id = "4Z8W4fKeB5YxbusRsdQVPb"
        
        details = mock_extractor_with_details.get_artist_details(
            artist_id,
            include_albums=True,
            include_top_tracks=True,
            include_related_artists=True
        )
        
        # Verify basic artist information
        assert details["name"] == "Radiohead"
        assert details["id"] == artist_id
        assert details["popularity"] == 85
        
        # Verify albums are included
        assert "albums" in details
        assert len(details["albums"]["items"]) == 2
        assert details["albums"]["items"][0]["name"] == "OK Computer"
        
        # Verify top tracks are included
        assert "top_tracks" in details
        assert len(details["top_tracks"]["tracks"]) == 1
        assert details["top_tracks"]["tracks"][0]["name"] == "Creep"
        
        # Verify related artists are included
        assert "related_artists" in details
        assert len(details["related_artists"]["artists"]) == 1
        assert details["related_artists"]["artists"][0]["name"] == "Thom Yorke"
        
        # Verify metadata
        assert "extraction_metadata" in details
        assert details["extraction_metadata"]["include_albums"] is True
    
    def test_get_artist_details_minimal(self, mock_extractor_with_details):
        """Test getting minimal artist details without additional data."""
        artist_id = "4Z8W4fKeB5YxbusRsdQVPb"
        
        details = mock_extractor_with_details.get_artist_details(
            artist_id,
            include_albums=False,
            include_top_tracks=False,
            include_related_artists=False
        )
        
        # Verify basic artist information is present
        assert details["name"] == "Radiohead"
        assert details["id"] == artist_id
        
        # Verify additional data is not included
        assert "albums" not in details
        assert "top_tracks" not in details
        assert "related_artists" not in details
    
    def test_get_artist_details_empty_id(self, mock_extractor_with_details):
        """Test getting artist details with empty ID."""
        with pytest.raises(SpotifyAPIError) as exc_info:
            mock_extractor_with_details.get_artist_details("")
        
        assert "Artist ID cannot be empty" in str(exc_info.value)
    
    def test_get_artist_details_api_error(self, mock_extractor_with_details):
        """Test handling of API errors during artist details extraction."""
        from spotipy.exceptions import SpotifyException
        
        mock_extractor_with_details.client.artist.side_effect = SpotifyException(
            http_status=404,
            code=-1,
            msg="Artist not found"
        )
        
        with pytest.raises(SpotifyAPIError) as exc_info:
            mock_extractor_with_details.get_artist_details("invalid_id")
        
        assert "Failed to get artist details" in str(exc_info.value)


class TestSpotifyExtractorAlbums:
    """Test album retrieval functionality."""
    
    @pytest.fixture
    def mock_extractor_albums(self, mock_spotify_credentials, sample_albums_data):
        """Create mock extractor for album testing."""
        with patch('de_onderbuik.extractors.spotify_extractor.spotipy') as mock_spotipy, \
             patch('de_onderbuik.extractors.spotify_extractor.SpotifyClientCredentials'):
            
            mock_client = Mock()
            mock_client.search.return_value = {"artists": {"items": []}}
            mock_client.artist_albums.return_value = sample_albums_data
            mock_spotipy.Spotify.return_value = mock_client
            
            extractor = SpotifyExtractor(**mock_spotify_credentials)
            return extractor
    
    def test_get_artist_albums_success(self, mock_extractor_albums):
        """Test successful album retrieval."""
        artist_id = "4Z8W4fKeB5YxbusRsdQVPb"
        
        albums = mock_extractor_albums.get_artist_albums(artist_id)
        
        assert albums["total"] == 2
        assert len(albums["items"]) == 2
        assert albums["items"][0]["name"] == "OK Computer"
        assert albums["items"][0]["album_type"] == "album"
        assert albums["items"][0]["release_date"] == "1997-06-16"
        assert "metadata" in albums
    
    def test_get_artist_albums_with_parameters(self, mock_extractor_albums):
        """Test album retrieval with custom parameters."""
        artist_id = "4Z8W4fKeB5YxbusRsdQVPb"
        
        mock_extractor_albums.get_artist_albums(
            artist_id=artist_id,
            album_type="album",
            market="US",
            limit=20,
            offset=10
        )
        
        # Verify correct API call
        mock_extractor_albums.client.artist_albums.assert_called_with(
            artist_id=artist_id,
            album_type="album",
            market="US",
            limit=20,
            offset=10
        )


class TestSpotifyExtractorTracks:
    """Test top tracks retrieval functionality."""
    
    @pytest.fixture
    def mock_extractor_tracks(self, mock_spotify_credentials, sample_top_tracks_data):
        """Create mock extractor for tracks testing."""
        with patch('de_onderbuik.extractors.spotify_extractor.spotipy') as mock_spotipy, \
             patch('de_onderbuik.extractors.spotify_extractor.SpotifyClientCredentials'):
            
            mock_client = Mock()
            mock_client.search.return_value = {"artists": {"items": []}}
            mock_client.artist_top_tracks.return_value = sample_top_tracks_data
            mock_spotipy.Spotify.return_value = mock_client
            
            extractor = SpotifyExtractor(**mock_spotify_credentials)
            return extractor
    
    def test_get_artist_top_tracks_success(self, mock_extractor_tracks):
        """Test successful top tracks retrieval."""
        artist_id = "4Z8W4fKeB5YxbusRsdQVPb"
        
        tracks = mock_extractor_tracks.get_artist_top_tracks(artist_id)
        
        assert len(tracks["tracks"]) == 1
        assert tracks["tracks"][0]["name"] == "Creep"
        assert tracks["tracks"][0]["popularity"] == 88
        assert tracks["tracks"][0]["duration_ms"] == 238266
        assert "metadata" in tracks


class TestSpotifyExtractorRelatedArtists:
    """Test related artists retrieval functionality."""
    
    @pytest.fixture
    def mock_extractor_related(self, mock_spotify_credentials, sample_related_artists_data):
        """Create mock extractor for related artists testing."""
        with patch('de_onderbuik.extractors.spotify_extractor.spotipy') as mock_spotipy, \
             patch('de_onderbuik.extractors.spotify_extractor.SpotifyClientCredentials'):
            
            mock_client = Mock()
            mock_client.search.return_value = {"artists": {"items": []}}
            mock_client.recommendations.return_value = {
                "tracks": [
                    {
                        "artists": [{"id": "test_artist_1", "name": "Test Artist 1", "external_urls": {}}]
                    },
                    {
                        "artists": [{"id": "test_artist_2", "name": "Test Artist 2", "external_urls": {}}]
                    }
                ]
            }
            mock_client.artist.return_value = {
                "id": "test_artist_1",
                "name": "Test Artist 1",
                "popularity": 65,
                "followers": {"total": 100000},
                "genres": ["rock"],
                "external_urls": {"spotify": "https://open.spotify.com/artist/test_artist_1"}
            }
            mock_spotipy.Spotify.return_value = mock_client
            
            extractor = SpotifyExtractor(**mock_spotify_credentials)
            return extractor
    
    def test_get_related_artists_success(self, mock_extractor_related):
        """Test successful related artists retrieval."""
        artist_id = "4Z8W4fKeB5YxbusRsdQVPb"
        
        related = mock_extractor_related.get_related_artists(artist_id)
        
        assert related["count"] == 2
        assert len(related["artists"]) == 2
        assert related["artists"][0]["name"] == "Test Artist 1"
        assert related["artists"][0]["popularity"] == 65
        assert "metadata" in related


class TestSpotifyExtractorVenueSearch:
    """Test venue search functionality (integration suggestions)."""
    
    @pytest.fixture
    def mock_extractor_venue(self, mock_spotify_credentials):
        """Create mock extractor for venue testing."""
        with patch('de_onderbuik.extractors.spotify_extractor.spotipy') as mock_spotipy, \
             patch('de_onderbuik.extractors.spotify_extractor.SpotifyClientCredentials'):
            
            mock_client = Mock()
            mock_client.search.return_value = {"artists": {"items": []}}
            mock_spotipy.Spotify.return_value = mock_client
            
            extractor = SpotifyExtractor(**mock_spotify_credentials)
            return extractor
    
    def test_search_venues_by_artist(self, mock_extractor_venue):
        """Test venue search functionality returns integration suggestions."""
        result = mock_extractor_venue.search_venues_by_artist("Radiohead", "London")
        
        assert result["artist_name"] == "Radiohead"
        assert result["location"] == "London"
        assert result["venue_data"] == []  # No direct venue data from Spotify
        assert "integration_suggestions" in result
        assert "apis_to_consider" in result["integration_suggestions"]
        
        # Verify suggested APIs are included
        suggested_apis = [api["name"] for api in result["integration_suggestions"]["apis_to_consider"]]
        assert "Songkick API" in suggested_apis
        assert "Bandsintown API" in suggested_apis
        assert "Ticketmaster Discovery API" in suggested_apis


class TestSpotifyExtractorCostTracking:
    """Test cost tracking integration."""
    
    @pytest.fixture
    def mock_extractor_cost(self, mock_spotify_credentials):
        """Create mock extractor with cost tracking."""
        with patch('de_onderbuik.extractors.spotify_extractor.spotipy') as mock_spotipy, \
             patch('de_onderbuik.extractors.spotify_extractor.SpotifyClientCredentials'), \
             patch('de_onderbuik.extractors.spotify_extractor.get_global_cost_tracker') as mock_tracker:
            
            mock_client = Mock()
            mock_client.search.return_value = {"artists": {"items": []}}
            mock_spotipy.Spotify.return_value = mock_client
            
            # Mock cost tracker
            mock_cost_tracker = Mock()
            mock_cost_tracker.calculate_spotify_cost.return_value = 0.0
            mock_tracker.return_value = mock_cost_tracker
            
            extractor = SpotifyExtractor(**mock_spotify_credentials)
            extractor.cost_tracker = mock_cost_tracker
            return extractor
    
    def test_cost_tracking_on_search(self, mock_extractor_cost):
        """Test that cost tracking is called during artist search."""
        mock_extractor_cost.search_artists("test query")
        
        # Verify cost calculation was called
        mock_extractor_cost.cost_tracker.calculate_spotify_cost.assert_called_once()
        
        # Verify API call was tracked
        mock_extractor_cost.cost_tracker.track_api_call.assert_called_once()
        
        # Verify correct provider was used
        call_args = mock_extractor_cost.cost_tracker.track_api_call.call_args
        assert call_args[1]["provider"] == APIProvider.SPOTIFY


class TestSpotifyExtractorRichDisplay:
    """Test rich display formatting functions."""
    
    def test_display_rich_artist_results_with_console(self, sample_artist_data):
        """Test rich display with console available."""
        # Add additional data for comprehensive display test
        artist_data_with_extras = sample_artist_data.copy()
        artist_data_with_extras.update({
            "albums": {
                "items": [
                    {
                        "name": "OK Computer",
                        "album_type": "album",
                        "release_date": "1997-06-16",
                        "total_tracks": 12
                    }
                ]
            },
            "top_tracks": {
                "tracks": [
                    {
                        "name": "Creep",
                        "album": {"name": "Pablo Honey"},
                        "popularity": 88,
                        "duration_ms": 238266
                    }
                ]
            },
            "related_artists": {
                "artists": [
                    {
                        "name": "Thom Yorke",
                        "popularity": 65
                    }
                ]
            }
        })
        
        with patch('de_onderbuik.utils.rich_utils.get_console') as mock_get_console:
            mock_console = Mock()
            mock_get_console.return_value = mock_console
            
            # Should not raise any exceptions
            display_rich_artist_results(artist_data_with_extras)
            
            # Verify console.print was called
            assert mock_console.print.call_count > 0
    
    def test_display_rich_artist_results_fallback(self, sample_artist_data):
        """Test rich display fallback when console not available."""
        with patch('de_onderbuik.utils.rich_utils.get_console', return_value=None), \
             patch('builtins.print') as mock_print:
            
            display_rich_artist_results(sample_artist_data)
            
            # Verify fallback print was called
            assert mock_print.call_count > 0
            
            # Check that basic artist info was printed
            print_calls = [call[0][0] for call in mock_print.call_args_list]
            assert any("Radiohead" in str(call) for call in print_calls)


class TestSpotifyExtractorConstants:
    """Test module constants and configuration."""
    
    def test_rate_limits_defined(self):
        """Test that rate limits are properly defined."""
        assert isinstance(SPOTIFY_RATE_LIMITS, dict)
        assert "search" in SPOTIFY_RATE_LIMITS
        assert "artist" in SPOTIFY_RATE_LIMITS
        assert "albums" in SPOTIFY_RATE_LIMITS
        assert "tracks" in SPOTIFY_RATE_LIMITS
        
        # Verify all limits are positive integers
        for endpoint, limit in SPOTIFY_RATE_LIMITS.items():
            assert isinstance(limit, int)
            assert limit > 0


class TestSpotifyExtractorDataProcessing:
    """Test internal data processing methods."""
    
    @pytest.fixture
    def mock_extractor_processing(self, mock_spotify_credentials):
        """Create mock extractor for data processing testing."""
        with patch('de_onderbuik.extractors.spotify_extractor.spotipy') as mock_spotipy, \
             patch('de_onderbuik.extractors.spotify_extractor.SpotifyClientCredentials'):
            
            mock_client = Mock()
            mock_client.search.return_value = {"artists": {"items": []}}
            mock_spotipy.Spotify.return_value = mock_client
            
            extractor = SpotifyExtractor(**mock_spotify_credentials)
            return extractor
    
    def test_process_artist_data_basic(self, mock_extractor_processing, sample_artist_data):
        """Test basic artist data processing."""
        processed = mock_extractor_processing._process_artist_data(
            sample_artist_data, 
            include_external=False
        )
        
        assert processed["id"] == sample_artist_data["id"]
        assert processed["name"] == sample_artist_data["name"]
        assert processed["popularity"] == sample_artist_data["popularity"]
        assert processed["followers"] == sample_artist_data["followers"]
        assert processed["genres"] == sample_artist_data["genres"]
        
        # External data should not be included
        assert "external_urls" not in processed or not processed.get("external_urls")
        assert "metadata" not in processed
    
    def test_process_artist_data_with_external(self, mock_extractor_processing, sample_artist_data):
        """Test artist data processing with external information."""
        processed = mock_extractor_processing._process_artist_data(
            sample_artist_data, 
            include_external=True
        )
        
        assert processed["external_urls"] == sample_artist_data["external_urls"]
        assert "metadata" in processed
        assert processed["metadata"]["total_followers"] == 5234567
        assert processed["metadata"]["genre_count"] == 4
        assert processed["metadata"]["has_images"] is True
    
    def test_get_current_timestamp(self, mock_extractor_processing):
        """Test timestamp generation."""
        timestamp = mock_extractor_processing._get_current_timestamp()
        
        assert isinstance(timestamp, str)
        assert len(timestamp) > 0
        
        # Should be in ISO format
        from datetime import datetime
        parsed = datetime.fromisoformat(timestamp)
        assert isinstance(parsed, datetime)


def test_spotify_extractor_integration():
    """Integration test for the complete Spotify extractor workflow."""
    sample_data = {
        "artists": {
            "items": [
                {
                    "id": "test_id",
                    "name": "Test Artist",
                    "popularity": 75,
                    "followers": {"total": 100000},
                    "genres": ["rock"],
                    "images": [],
                    "external_urls": {"spotify": "https://open.spotify.com/artist/test_id"},
                    "uri": "spotify:artist:test_id",
                    "href": "https://api.spotify.com/v1/artists/test_id"
                }
            ]
        }
    }
    
    with patch('de_onderbuik.extractors.spotify_extractor.spotipy') as mock_spotipy, \
         patch('de_onderbuik.extractors.spotify_extractor.SpotifyClientCredentials'), \
         patch.dict(os.environ, {
             'SPOTIFY_CLIENT_ID': 'test_client_id',
             'SPOTIFY_CLIENT_SECRET': 'test_client_secret'
         }):
        
        mock_client = Mock()
        mock_client.search.return_value = sample_data
        mock_spotipy.Spotify.return_value = mock_client
        
        # Initialize extractor
        extractor = SpotifyExtractor()
        
        # Test search
        results = extractor.search_artists("Test Artist")
        
        assert len(results) == 1
        assert results[0]["name"] == "Test Artist"
        assert results[0]["popularity"] == 75
        
        # Verify API was called correctly
        mock_client.search.assert_called_with(
            q="Test Artist",
            type="artist", 
            limit=20,
            market="US"
        )
