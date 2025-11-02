"""
Test Suite for SoundCloud Extractor

Purpose:
    Comprehensive test coverage for the SoundCloud API extractor including unit tests
    for all major functionality, error handling, and integration tests.

Test Coverage:
    - SoundCloudExtractor initialization and configuration
    - Artist search functionality with various parameters
    - Detailed artist information extraction
    - Error handling for API failures and configuration issues
    - Embed URL generation
    - Artist description extraction

Design Decisions:
    - Mock external API calls to avoid dependency on actual SoundCloud API
    - Test both success and failure scenarios comprehensively
    - Validate data structure consistency and completeness
    - Use fixtures for common test data and configurations
"""

import os
from unittest.mock import Mock, patch

import pytest
import requests

from apps.enrichment.extractors.soundcloud_extractor import (
    SoundCloudAPIError,
    SoundCloudConfigurationError,
    SoundCloudExtractor,
)


# Test fixtures
@pytest.fixture
def mock_soundcloud_credentials():
    """Mock SoundCloud API credentials for testing."""
    return {
        "client_id": "test_client_id_12345",
        "client_secret": "test_client_secret_67890"
    }


@pytest.fixture
def sample_user_data():
    """Sample user data matching SoundCloud API response format."""
    return {
        "id": 123456,
        "username": "dj-dab",
        "full_name": "DJ Dab",
        "followers_count": 500,
        "track_count": 25,
        "playlist_count": 5,
        "description": "DJ and producer from Netherlands",
        "avatar_url": "https://i1.sndcdn.com/avatars-123456.jpg",
        "permalink_url": "https://soundcloud.com/boss-jafa-97230",
        "uri": "https://api.soundcloud.com/users/123456"
    }


@pytest.fixture
def sample_search_response(sample_user_data):
    """Sample search response from SoundCloud API."""
    return [sample_user_data]


@pytest.fixture
def mock_access_token_response():
    """Mock OAuth2 token response."""
    return {
        "access_token": "test_access_token_12345",
        "expires_in": 3600,
        "token_type": "bearer"
    }


class TestSoundCloudExtractorInitialization:
    """Test SoundCloudExtractor initialization and configuration."""

    def test_initialization_with_credentials(self, mock_soundcloud_credentials, mock_access_token_response):
        """Test successful initialization with provided credentials."""
        with patch('apps.enrichment.extractors.soundcloud_extractor.requests.post') as mock_post, \
             patch('apps.enrichment.extractors.soundcloud_extractor.requests.get') as mock_get:
            
            # Mock token request
            mock_token_response = Mock()
            mock_token_response.status_code = 200
            mock_token_response.json.return_value = mock_access_token_response
            mock_post.return_value = mock_token_response
            
            # Mock connection test
            mock_test_response = Mock()
            mock_test_response.status_code = 200
            mock_test_response.json.return_value = []
            mock_get.return_value = mock_test_response

            extractor = SoundCloudExtractor(
                client_id=mock_soundcloud_credentials["client_id"],
                client_secret=mock_soundcloud_credentials["client_secret"]
            )

            assert extractor.client_id == mock_soundcloud_credentials["client_id"]
            assert extractor.client_secret == mock_soundcloud_credentials["client_secret"]
            assert extractor.timeout == 30.0  # Default timeout
            assert extractor.access_token == "test_access_token_12345"

    def test_initialization_with_env_vars(self, mock_soundcloud_credentials, mock_access_token_response):
        """Test initialization using environment variables."""
        with patch.dict(os.environ, {
            'SOUNDCLOUD_CLIENT_ID': mock_soundcloud_credentials["client_id"],
            'SOUNDCLOUD_CLIENT_SECRET': mock_soundcloud_credentials["client_secret"]
        }), \
        patch('apps.enrichment.extractors.soundcloud_extractor.requests.post') as mock_post, \
        patch('apps.enrichment.extractors.soundcloud_extractor.requests.get') as mock_get:

            # Mock token request
            mock_token_response = Mock()
            mock_token_response.status_code = 200
            mock_token_response.json.return_value = mock_access_token_response
            mock_post.return_value = mock_token_response
            
            # Mock connection test
            mock_test_response = Mock()
            mock_test_response.status_code = 200
            mock_test_response.json.return_value = []
            mock_get.return_value = mock_test_response

            extractor = SoundCloudExtractor()

            assert extractor.client_id == mock_soundcloud_credentials["client_id"]
            assert extractor.client_secret == mock_soundcloud_credentials["client_secret"]

    def test_initialization_missing_client_id(self):
        """Test initialization failure when client ID is missing."""
        with pytest.raises(SoundCloudConfigurationError) as exc_info:
            SoundCloudExtractor(client_secret="test_secret")

        assert "Client ID is required" in str(exc_info.value)

    def test_initialization_missing_client_secret(self):
        """Test initialization failure when client secret is missing."""
        with pytest.raises(SoundCloudConfigurationError) as exc_info:
            SoundCloudExtractor(client_id="test_id")

        assert "Client Secret is required" in str(exc_info.value)


class TestSoundCloudExtractorArtistSearch:
    """Test artist search functionality."""

    @pytest.fixture
    def mock_extractor(self, mock_soundcloud_credentials, mock_access_token_response, sample_search_response):
        """Create a mock SoundCloudExtractor for testing."""
        with patch('apps.enrichment.extractors.soundcloud_extractor.requests.post') as mock_post, \
             patch('apps.enrichment.extractors.soundcloud_extractor.requests.get') as mock_get, \
             patch('apps.enrichment.extractors.soundcloud_extractor.requests.Session') as mock_session:

            # Mock token request
            mock_token_response = Mock()
            mock_token_response.status_code = 200
            mock_token_response.json.return_value = mock_access_token_response
            mock_post.return_value = mock_token_response
            
            # Mock session and search
            mock_session_instance = Mock()
            mock_session.return_value = mock_session_instance
            
            mock_search_response = Mock()
            mock_search_response.status_code = 200
            mock_search_response.json.return_value = sample_search_response
            mock_session_instance.get.return_value = mock_search_response
            
            # Mock connection test
            mock_test_response = Mock()
            mock_test_response.status_code = 200
            mock_test_response.json.return_value = []
            mock_get.return_value = mock_test_response

            extractor = SoundCloudExtractor(**mock_soundcloud_credentials)
            extractor.session = mock_session_instance
            extractor.access_token = "test_access_token"
            return extractor

    def test_successful_artist_search(self, mock_extractor, sample_user_data):
        """Test successful artist search with results."""
        results = mock_extractor.search_artists("DJ Dab")

        assert len(results) == 1
        assert results[0]["name"] == "DJ Dab"
        assert results[0]["id"] == "123456"
        assert results[0]["followers"]["total"] == 500
        assert results[0]["description"] == "DJ and producer from Netherlands"

    def test_search_empty_query(self, mock_extractor):
        """Test artist search with empty query."""
        with pytest.raises(SoundCloudAPIError) as exc_info:
            mock_extractor.search_artists("")

        assert "Search query cannot be empty" in str(exc_info.value)

    def test_search_invalid_limit(self, mock_extractor):
        """Test artist search with invalid limit values."""
        with pytest.raises(SoundCloudAPIError) as exc_info:
            mock_extractor.search_artists("test", limit=0)

        assert "Search limit must be between 1 and 200" in str(exc_info.value)

        with pytest.raises(SoundCloudAPIError) as exc_info:
            mock_extractor.search_artists("test", limit=201)

        assert "Search limit must be between 1 and 200" in str(exc_info.value)

    def test_search_no_results(self, mock_extractor):
        """Test artist search with no results."""
        mock_extractor.session.get.return_value.json.return_value = []
        
        results = mock_extractor.search_artists("nonexistentartist12345")

        assert len(results) == 0
        assert isinstance(results, list)


class TestSoundCloudExtractorArtistDetails:
    """Test detailed artist information extraction."""

    @pytest.fixture
    def mock_extractor_with_details(self, mock_soundcloud_credentials, mock_access_token_response, sample_user_data):
        """Create mock extractor with detailed data responses."""
        with patch('apps.enrichment.extractors.soundcloud_extractor.requests.post') as mock_post, \
             patch('apps.enrichment.extractors.soundcloud_extractor.requests.get') as mock_get, \
             patch('apps.enrichment.extractors.soundcloud_extractor.requests.Session') as mock_session:

            # Mock token request
            mock_token_response = Mock()
            mock_token_response.status_code = 200
            mock_token_response.json.return_value = mock_access_token_response
            mock_post.return_value = mock_token_response
            
            # Mock session
            mock_session_instance = Mock()
            mock_session.return_value = mock_session_instance
            
            # Mock user details
            mock_user_response = Mock()
            mock_user_response.status_code = 200
            mock_user_response.json.return_value = sample_user_data
            
            # Mock tracks
            mock_tracks_response = Mock()
            mock_tracks_response.status_code = 200
            mock_tracks_response.json.return_value = [
                {
                    "id": 789012,
                    "title": "Track 1",
                    "duration": 180000,
                    "playback_count": 100,
                    "permalink_url": "https://soundcloud.com/user/track1"
                }
            ]
            
            def mock_get_side_effect(*args, **kwargs):
                url = args[0] if args else kwargs.get('url', '')
                if '/users/123456' in url and '/tracks' not in url:
                    return mock_user_response
                elif '/tracks' in url:
                    return mock_tracks_response
                return mock_user_response
            
            mock_session_instance.get.side_effect = mock_get_side_effect
            
            # Mock connection test
            mock_test_response = Mock()
            mock_test_response.status_code = 200
            mock_test_response.json.return_value = []
            mock_get.return_value = mock_test_response

            extractor = SoundCloudExtractor(**mock_soundcloud_credentials)
            extractor.session = mock_session_instance
            extractor.access_token = "test_access_token"
            return extractor

    def test_get_artist_details_full(self, mock_extractor_with_details):
        """Test getting full artist details with tracks."""
        artist_id = "123456"

        details = mock_extractor_with_details.get_artist_details(
            artist_id,
            include_tracks=True,
            max_tracks=10
        )

        # Verify basic artist information
        assert details["name"] == "DJ Dab"
        assert details["id"] == artist_id
        assert details["followers"]["total"] == 500
        assert details["description"] == "DJ and producer from Netherlands"

        # Verify tracks are included
        assert "tracks" in details
        assert len(details["tracks"]["tracks"]) == 1
        assert details["tracks"]["tracks"][0]["title"] == "Track 1"

        # Verify metadata
        assert "metadata" in details
        assert details["metadata"]["source"] == "soundcloud"

    def test_get_artist_details_minimal(self, mock_extractor_with_details):
        """Test getting minimal artist details without tracks."""
        artist_id = "123456"

        details = mock_extractor_with_details.get_artist_details(
            artist_id,
            include_tracks=False
        )

        # Verify basic artist information is present
        assert details["name"] == "DJ Dab"
        assert details["id"] == artist_id

        # Verify tracks are not included
        assert "tracks" not in details or details.get("tracks", {}).get("tracks") == []

    def test_get_artist_details_empty_id(self, mock_extractor_with_details):
        """Test getting artist details with empty ID."""
        with pytest.raises(SoundCloudAPIError) as exc_info:
            mock_extractor_with_details.get_artist_details("")

        assert "Artist ID cannot be empty" in str(exc_info.value)


class TestSoundCloudExtractorEmbedURLs:
    """Test embed URL generation."""

    @pytest.fixture
    def mock_extractor(self, mock_soundcloud_credentials, mock_access_token_response):
        """Create mock extractor for embed URL testing."""
        with patch('apps.enrichment.extractors.soundcloud_extractor.requests.post') as mock_post, \
             patch('apps.enrichment.extractors.soundcloud_extractor.requests.get') as mock_get, \
             patch('apps.enrichment.extractors.soundcloud_extractor.requests.Session'):

            # Mock token request
            mock_token_response = Mock()
            mock_token_response.status_code = 200
            mock_token_response.json.return_value = mock_access_token_response
            mock_post.return_value = mock_token_response
            
            # Mock connection test
            mock_test_response = Mock()
            mock_test_response.status_code = 200
            mock_test_response.json.return_value = []
            mock_get.return_value = mock_test_response

            extractor = SoundCloudExtractor(**mock_soundcloud_credentials)
            return extractor

    def test_generate_embed_urls(self, mock_extractor):
        """Test embed URL generation."""
        permalink = "https://soundcloud.com/boss-jafa-97230"
        user_id = "123456"

        embed_urls = mock_extractor._generate_embed_urls(permalink, user_id)

        assert "soundcloud_web" in embed_urls
        assert embed_urls["soundcloud_web"] == permalink
        assert "soundcloud_embed" in embed_urls
        assert "soundcloud.com" in embed_urls["soundcloud_embed"]
        assert "soundcloud_embed_compact" in embed_urls

    def test_generate_embed_urls_empty(self, mock_extractor):
        """Test embed URL generation with empty inputs."""
        embed_urls = mock_extractor._generate_embed_urls("", None)

        assert embed_urls == {}


class TestSoundCloudExtractorDataProcessing:
    """Test internal data processing methods."""

    @pytest.fixture
    def mock_extractor(self, mock_soundcloud_credentials, mock_access_token_response):
        """Create mock extractor for data processing testing."""
        with patch('apps.enrichment.extractors.soundcloud_extractor.requests.post') as mock_post, \
             patch('apps.enrichment.extractors.soundcloud_extractor.requests.get') as mock_get, \
             patch('apps.enrichment.extractors.soundcloud_extractor.requests.Session'):

            # Mock token request
            mock_token_response = Mock()
            mock_token_response.status_code = 200
            mock_token_response.json.return_value = mock_access_token_response
            mock_post.return_value = mock_token_response
            
            # Mock connection test
            mock_test_response = Mock()
            mock_test_response.status_code = 200
            mock_test_response.json.return_value = []
            mock_get.return_value = mock_test_response

            extractor = SoundCloudExtractor(**mock_soundcloud_credentials)
            return extractor

    def test_process_artist_data_basic(self, mock_extractor, sample_user_data):
        """Test basic artist data processing."""
        processed = mock_extractor._process_artist_data(
            sample_user_data,
            include_external=False
        )

        assert processed["id"] == "123456"
        assert processed["name"] == "DJ Dab"
        assert processed["followers"]["total"] == 500
        assert processed["description"] == "DJ and producer from Netherlands"

        # External data should not be included
        assert "external_urls" not in processed or not processed.get("external_urls")
        assert "metadata" not in processed

    def test_process_artist_data_with_external(self, mock_extractor, sample_user_data):
        """Test artist data processing with external information."""
        processed = mock_extractor._process_artist_data(
            sample_user_data,
            include_external=True
        )

        assert processed["external_urls"]["soundcloud"] == "https://soundcloud.com/boss-jafa-97230"
        assert "embed_urls" in processed
        assert "metadata" in processed
        assert processed["metadata"]["total_followers"] == 500
        assert processed["metadata"]["track_count"] == 25
        assert processed["metadata"]["has_description"] is True
        assert processed["metadata"]["source"] == "soundcloud"


