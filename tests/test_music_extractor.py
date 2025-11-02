"""
Test Suite for Music Extractor

Purpose:
    Comprehensive test coverage for the Music extractor wrapper including unit tests
    for fallback logic, similarity matching, and integration with Spotify and SoundCloud.

Test Coverage:
    - MusicExtractor initialization
    - Spotify-first search with fallback to SoundCloud
    - Similarity matching logic
    - Fallback scenarios (poor match, no results, API failures)
    - Obscure artist cases (DJ Dab example)

Design Decisions:
    - Mock both Spotify and SoundCloud extractors
    - Test fallback logic comprehensively
    - Validate similarity threshold enforcement
    - Test edge cases for obscure artists
"""

from unittest.mock import Mock, patch

import pytest

from apps.enrichment.extractors.music_extractor import (
    MusicExtractor,
    MusicExtractorError,
)


@pytest.fixture
def mock_spotify_artist():
    """Mock Spotify artist data."""
    return {
        "id": "spotify_artist_id",
        "name": "DJ Diesel",
        "popularity": 75,
        "followers": {"total": 1000000},
        "genres": ["hip hop", "electronic"],
        "uri": "spotify:artist:spotify_artist_id",
        "embed_urls": {
            "spotify_embed": "https://open.spotify.com/embed/artist/spotify_artist_id"
        }
    }


@pytest.fixture
def mock_soundcloud_artist():
    """Mock SoundCloud artist data."""
    return {
        "id": "123456",
        "name": "DJ Dab",
        "popularity": 5,
        "followers": {"total": 500},
        "genres": [],
        "description": "DJ and producer from Netherlands",
        "uri": "https://api.soundcloud.com/users/123456",
        "external_urls": {"soundcloud": "https://soundcloud.com/boss-jafa-97230"},
        "embed_urls": {
            "soundcloud_embed": "https://w.soundcloud.com/player/?url=https://soundcloud.com/boss-jafa-97230"
        }
    }


class TestMusicExtractorInitialization:
    """Test MusicExtractor initialization."""

    def test_initialization_with_both_extractors(self, mock_spotify_artist, mock_soundcloud_artist):
        """Test successful initialization with both extractors."""
        with patch('apps.enrichment.extractors.music_extractor.SpotifyExtractor') as mock_spotify_class, \
             patch('apps.enrichment.extractors.music_extractor.SoundCloudExtractor') as mock_soundcloud_class:
            
            mock_spotify_instance = Mock()
            mock_spotify_class.return_value = mock_spotify_instance
            
            mock_soundcloud_instance = Mock()
            mock_soundcloud_class.return_value = mock_soundcloud_instance

            extractor = MusicExtractor()

            assert extractor.spotify_extractor == mock_spotify_instance
            assert extractor.soundcloud_extractor == mock_soundcloud_instance

    def test_initialization_with_spotify_only(self, mock_spotify_artist):
        """Test initialization with only Spotify extractor."""
        with patch('apps.enrichment.extractors.music_extractor.SpotifyExtractor') as mock_spotify_class, \
             patch('apps.enrichment.extractors.music_extractor.SoundCloudExtractor') as mock_soundcloud_class:
            
            mock_spotify_instance = Mock()
            mock_spotify_class.return_value = mock_spotify_instance
            
            mock_soundcloud_class.side_effect = Exception("Not configured")

            extractor = MusicExtractor()

            assert extractor.spotify_extractor == mock_spotify_instance
            assert extractor.soundcloud_extractor is None

    def test_initialization_with_soundcloud_only(self, mock_soundcloud_artist):
        """Test initialization with only SoundCloud extractor."""
        with patch('apps.enrichment.extractors.music_extractor.SpotifyExtractor') as mock_spotify_class, \
             patch('apps.enrichment.extractors.music_extractor.SoundCloudExtractor') as mock_soundcloud_class:
            
            mock_spotify_class.side_effect = Exception("Not configured")
            
            mock_soundcloud_instance = Mock()
            mock_soundcloud_class.return_value = mock_soundcloud_instance

            extractor = MusicExtractor()

            assert extractor.spotify_extractor is None
            assert extractor.soundcloud_extractor == mock_soundcloud_instance

    def test_initialization_no_extractors(self):
        """Test initialization failure when no extractors are available."""
        with patch('apps.enrichment.extractors.music_extractor.SpotifyExtractor') as mock_spotify_class, \
             patch('apps.enrichment.extractors.music_extractor.SoundCloudExtractor') as mock_soundcloud_class:
            
            mock_spotify_class.side_effect = Exception("Not configured")
            mock_soundcloud_class.side_effect = Exception("Not configured")

            with pytest.raises(MusicExtractorError) as exc_info:
                MusicExtractor()

            assert "At least one music extractor" in str(exc_info.value)


class TestMusicExtractorSpotifyFirst:
    """Test Spotify-first search logic."""

    @pytest.fixture
    def mock_extractor(self, mock_spotify_artist, mock_soundcloud_artist):
        """Create mock extractor with both providers."""
        with patch('apps.enrichment.extractors.music_extractor.SpotifyExtractor') as mock_spotify_class, \
             patch('apps.enrichment.extractors.music_extractor.SoundCloudExtractor') as mock_soundcloud_class:
            
            mock_spotify_instance = Mock()
            mock_spotify_class.return_value = mock_spotify_instance
            
            mock_soundcloud_instance = Mock()
            mock_soundcloud_class.return_value = mock_soundcloud_instance

            extractor = MusicExtractor()
            extractor.spotify_extractor = mock_spotify_instance
            extractor.soundcloud_extractor = mock_soundcloud_instance
            return extractor

    def test_exact_match_on_spotify(self, mock_extractor, mock_spotify_artist):
        """Test exact match found on Spotify."""
        mock_extractor.spotify_extractor.search_artists.return_value = [mock_spotify_artist]
        mock_extractor.soundcloud_extractor.search_artists.return_value = []

        result = mock_extractor.search_artists("DJ Diesel", min_similarity=0.6)

        assert result is not None
        assert result["source"] == "spotify"
        assert result["name"] == "DJ Diesel"
        assert result["_similarity"] == 1.0  # Exact match
        # SoundCloud should not be called
        mock_extractor.soundcloud_extractor.search_artists.assert_not_called()

    def test_good_match_on_spotify(self, mock_extractor, mock_spotify_artist):
        """Test good similarity match found on Spotify."""
        # Create artist with similar name
        similar_artist = mock_spotify_artist.copy()
        similar_artist["name"] = "DJ Diesel Official"
        
        mock_extractor.spotify_extractor.search_artists.return_value = [similar_artist]
        mock_extractor.soundcloud_extractor.search_artists.return_value = []

        result = mock_extractor.search_artists("DJ Diesel", min_similarity=0.6)

        assert result is not None
        assert result["source"] == "spotify"
        assert result["_similarity"] >= 0.6
        # SoundCloud should not be called
        mock_extractor.soundcloud_extractor.search_artists.assert_not_called()

    def test_poor_match_falls_back_to_soundcloud(self, mock_extractor, mock_spotify_artist, mock_soundcloud_artist):
        """Test poor Spotify match triggers SoundCloud fallback."""
        # Create artist with poor similarity
        poor_match_artist = mock_spotify_artist.copy()
        poor_match_artist["name"] = "Different Artist Name"
        
        mock_extractor.spotify_extractor.search_artists.return_value = [poor_match_artist]
        mock_extractor.soundcloud_extractor.search_artists.return_value = [mock_soundcloud_artist]

        result = mock_extractor.search_artists("DJ Dab", min_similarity=0.6)

        assert result is not None
        assert result["source"] == "soundcloud"
        assert result["name"] == "DJ Dab"
        # SoundCloud should be called
        mock_extractor.soundcloud_extractor.search_artists.assert_called_once()

    def test_no_spotify_results_falls_back(self, mock_extractor, mock_soundcloud_artist):
        """Test no Spotify results triggers SoundCloud fallback."""
        mock_extractor.spotify_extractor.search_artists.return_value = []
        mock_extractor.soundcloud_extractor.search_artists.return_value = [mock_soundcloud_artist]

        result = mock_extractor.search_artists("DJ Dab", min_similarity=0.6)

        assert result is not None
        assert result["source"] == "soundcloud"
        assert result["name"] == "DJ Dab"

    def test_spotify_failure_falls_back(self, mock_extractor, mock_soundcloud_artist):
        """Test Spotify API failure triggers SoundCloud fallback."""
        mock_extractor.spotify_extractor.search_artists.side_effect = Exception("Spotify API error")
        mock_extractor.soundcloud_extractor.search_artists.return_value = [mock_soundcloud_artist]

        result = mock_extractor.search_artists("DJ Dab", min_similarity=0.6)

        assert result is not None
        assert result["source"] == "soundcloud"
        assert result["name"] == "DJ Dab"


class TestMusicExtractorObscureArtists:
    """Test obscure artist cases (DJ Dab example)."""

    @pytest.fixture
    def mock_extractor(self, mock_spotify_artist, mock_soundcloud_artist):
        """Create mock extractor for obscure artist testing."""
        with patch('apps.enrichment.extractors.music_extractor.SpotifyExtractor') as mock_spotify_class, \
             patch('apps.enrichment.extractors.music_extractor.SoundCloudExtractor') as mock_soundcloud_class:
            
            mock_spotify_instance = Mock()
            mock_spotify_class.return_value = mock_spotify_instance
            
            mock_soundcloud_instance = Mock()
            mock_soundcloud_class.return_value = mock_soundcloud_instance

            extractor = MusicExtractor()
            extractor.spotify_extractor = mock_spotify_instance
            extractor.soundcloud_extractor = mock_soundcloud_instance
            return extractor

    def test_dj_dab_obscure_artist(self, mock_extractor, mock_spotify_artist, mock_soundcloud_artist):
        """Test DJ Dab case - not on Spotify, found on SoundCloud."""
        # Spotify returns wrong artist (DJ Diesel) with poor similarity
        wrong_artist = mock_spotify_artist.copy()
        wrong_artist["name"] = "DJ Diesel"
        
        mock_extractor.spotify_extractor.search_artists.return_value = [wrong_artist]
        mock_extractor.soundcloud_extractor.search_artists.return_value = [mock_soundcloud_artist]

        result = mock_extractor.search_artists("DJ Dab", min_similarity=0.6)

        # Should find DJ Dab on SoundCloud
        assert result is not None
        assert result["source"] == "soundcloud"
        assert result["name"] == "DJ Dab"
        assert result["description"] == "DJ and producer from Netherlands"
        assert result["external_urls"]["soundcloud"] == "https://soundcloud.com/boss-jafa-97230"
        assert "soundcloud_embed" in result["embed_urls"]

    def test_artist_not_found_anywhere(self, mock_extractor):
        """Test artist not found on either platform."""
        mock_extractor.spotify_extractor.search_artists.return_value = []
        mock_extractor.soundcloud_extractor.search_artists.return_value = []

        result = mock_extractor.search_artists("NonExistent Artist 12345", min_similarity=0.6)

        assert result is None

    def test_artist_poor_match_both_platforms(self, mock_extractor, mock_spotify_artist, mock_soundcloud_artist):
        """Test artist with poor matches on both platforms."""
        # Poor matches on both
        poor_match_spotify = mock_spotify_artist.copy()
        poor_match_spotify["name"] = "Different Name 1"
        
        poor_match_soundcloud = mock_soundcloud_artist.copy()
        poor_match_soundcloud["name"] = "Different Name 2"
        
        mock_extractor.spotify_extractor.search_artists.return_value = [poor_match_spotify]
        mock_extractor.soundcloud_extractor.search_artists.return_value = [poor_match_soundcloud]

        result = mock_extractor.search_artists("DJ Dab", min_similarity=0.8)  # High threshold

        assert result is None  # No good matches


class TestMusicExtractorSimilarityMatching:
    """Test similarity matching logic."""

    @pytest.fixture
    def mock_extractor(self, mock_spotify_artist):
        """Create mock extractor for similarity testing."""
        with patch('apps.enrichment.extractors.music_extractor.SpotifyExtractor') as mock_spotify_class, \
             patch('apps.enrichment.extractors.music_extractor.SoundCloudExtractor'):
            
            mock_spotify_instance = Mock()
            mock_spotify_class.return_value = mock_spotify_instance

            extractor = MusicExtractor()
            extractor.spotify_extractor = mock_spotify_instance
            extractor.soundcloud_extractor = None
            return extractor

    def test_exact_match_similarity(self, mock_extractor, mock_spotify_artist):
        """Test exact match gets similarity 1.0."""
        mock_extractor.spotify_extractor.search_artists.return_value = [mock_spotify_artist]

        result = mock_extractor.search_artists("DJ Diesel", min_similarity=0.6)

        assert result is not None
        assert result["_similarity"] == 1.0

    def test_substring_match_boost(self, mock_extractor, mock_spotify_artist):
        """Test substring match gets similarity boost."""
        artist_with_substring = mock_spotify_artist.copy()
        artist_with_substring["name"] = "DJ Dab Official"
        
        mock_extractor.spotify_extractor.search_artists.return_value = [artist_with_substring]

        result = mock_extractor.search_artists("DJ Dab", min_similarity=0.6)

        assert result is not None
        assert result["_similarity"] >= 0.8  # Boosted for substring match

    def test_case_insensitive_matching(self, mock_extractor, mock_spotify_artist):
        """Test case-insensitive matching."""
        artist_lowercase = mock_spotify_artist.copy()
        artist_lowercase["name"] = "dj diesel"
        
        mock_extractor.spotify_extractor.search_artists.return_value = [artist_lowercase]

        result = mock_extractor.search_artists("DJ Diesel", min_similarity=0.6)

        assert result is not None
        assert result["_similarity"] == 1.0  # Exact match (case-insensitive)


