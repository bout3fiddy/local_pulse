"""Unit tests for EntityValidator service."""

import pytest

from local_pulse.pipeline.enrichment.services.entity_validator import EntityValidator


@pytest.fixture
def validator():
    """Create EntityValidator instance."""
    return EntityValidator()


class TestHasUsefulContent:
    """Test content usefulness validation."""

    def test_has_soundcloud_url_is_useful(self, validator):
        """Entity with SoundCloud URL is useful."""
        enriched = {"soundcloud": {"url": "https://soundcloud.com/example"}}

        assert validator.has_useful_content(enriched) is True

    def test_empty_soundcloud_is_not_useful(self, validator):
        """Entity with empty SoundCloud dict is not useful."""
        enriched = {"soundcloud": {}}

        assert validator.has_useful_content(enriched) is False

    def test_soundcloud_without_url_is_not_useful(self, validator):
        """Entity with SoundCloud data but no URL is not useful."""
        enriched = {"soundcloud": {"username": "Artist", "followers_count": 1000}}

        assert validator.has_useful_content(enriched) is False

    def test_description_only_is_not_useful(self, validator):
        """Description-only payloads are not useful."""
        enriched = {"description": "Some description"}

        assert validator.has_useful_content(enriched) is False

    def test_social_media_url_is_useful(self, validator):
        """Entity with social media URL is useful."""
        enriched = {"social_media": {"website": "https://example.com"}}

        assert validator.has_useful_content(enriched) is True

    def test_google_places_address_is_useful(self, validator):
        """Entity with venue address is useful."""
        enriched = {"google_places": {"address": "Main St 1"}}

        assert validator.has_useful_content(enriched) is True

    def test_known_urls_is_useful(self, validator):
        """Entity with known URLs is useful."""
        enriched = {"known_urls": {"instagram": "https://instagram.com/test"}}

        assert validator.has_useful_content(enriched) is True

    def test_empty_data_is_not_useful(self, validator):
        """Empty enrichment data is not useful."""
        assert validator.has_useful_content({}) is False


class TestIsTitleMatch:
    """Test title matching detection."""

    def test_exact_match_returns_true(self, validator):
        """Exact match (case-insensitive) should be filtered."""
        assert validator.is_title_match("Summer Festival", "summer festival") is True

    def test_exact_match_with_whitespace(self, validator):
        """Exact match with leading/trailing whitespace is filtered."""
        assert validator.is_title_match("  Summer Festival  ", "Summer Festival") is True

    def test_substring_high_overlap_returns_true(self, validator):
        """Entity name that's a substring with >80% overlap is filtered."""
        assert validator.is_title_match("Amsterdam Festival", "Amsterdam Festival!") is True

    def test_substring_low_overlap_returns_false(self, validator):
        """Entity name with low overlap is not filtered."""
        assert validator.is_title_match("DJ Summer", "Utrecht Dance Festival 2024") is False

    def test_completely_different_returns_false(self, validator):
        """Completely different names are not filtered."""
        assert validator.is_title_match("Tiesto", "Amsterdam Music Festival") is False

    def test_empty_entity_name_returns_false(self, validator):
        """Empty entity name is not a match."""
        assert validator.is_title_match("", "Some Event") is False

    def test_empty_event_title_returns_false(self, validator):
        """Empty event title is not a match."""
        assert validator.is_title_match("Artist Name", "") is False

    def test_short_name_not_filtered_on_substring(self, validator):
        """Very short names (<=3 chars) skip substring check."""
        assert validator.is_title_match("DJ", "DJ Night at Club") is False


class TestIsValidSpotifyArtistUrl:
    """Test Spotify URL validation."""

    def test_valid_spotify_url(self, validator):
        """Valid Spotify artist URL with 22-char ID passes."""
        url = "https://open.spotify.com/artist/4Z8W4fKeB5YxbusRsdQVPb"

        assert validator.is_valid_spotify_artist_url(url) is True

    def test_valid_spotify_url_with_query_params(self, validator):
        """URL with query parameters is valid if ID is correct."""
        url = "https://open.spotify.com/artist/4Z8W4fKeB5YxbusRsdQVPb?si=abc123"

        assert validator.is_valid_spotify_artist_url(url) is True

    def test_rejects_slug_instead_of_id(self, validator):
        """URL with slug instead of base62 ID is invalid."""
        url = "https://open.spotify.com/artist/stranded"

        assert validator.is_valid_spotify_artist_url(url) is False

    def test_rejects_empty_id(self, validator):
        """URL with empty artist ID is invalid."""
        url = "https://open.spotify.com/artist/"

        assert validator.is_valid_spotify_artist_url(url) is False

    def test_rejects_wrong_domain(self, validator):
        """URL with wrong domain is invalid."""
        url = "https://spotify.com/artist/4Z8W4fKeB5YxbusRsdQVPb"

        assert validator.is_valid_spotify_artist_url(url) is False

    def test_rejects_track_url(self, validator):
        """Spotify track URL (not artist) is invalid."""
        url = "https://open.spotify.com/track/4Z8W4fKeB5YxbusRsdQVPb"

        assert validator.is_valid_spotify_artist_url(url) is False

    def test_rejects_empty_string(self, validator):
        """Empty string is invalid."""
        assert validator.is_valid_spotify_artist_url("") is False

    def test_rejects_none(self, validator):
        """None value is invalid."""
        assert validator.is_valid_spotify_artist_url(None) is False

    def test_rejects_special_characters_in_id(self, validator):
        """ID with special characters is invalid (must be alphanumeric)."""
        url = "https://open.spotify.com/artist/4Z8W4fKeB5Yxbus-RsdQV"

        assert validator.is_valid_spotify_artist_url(url) is False

    def test_rejects_too_short_id(self, validator):
        """ID shorter than 20 chars is invalid."""
        url = "https://open.spotify.com/artist/abc123"

        assert validator.is_valid_spotify_artist_url(url) is False


class TestSpotifyArtistNameMatch:
    """Test Spotify artist name matching logic."""

    def test_accepts_exact_match(self, validator: EntityValidator) -> None:
        """Exact names should match."""
        assert validator.is_spotify_artist_name_match("DJ Shadow", "DJ Shadow") is True

    def test_rejects_near_miss(self, validator: EntityValidator) -> None:
        """Close-but-wrong names should be rejected."""
        assert validator.is_spotify_artist_name_match("DJ Batshit", "DJ Basit") is False

    def test_accepts_noise_token_variation(self, validator: EntityValidator) -> None:
        """Noise tokens like 'The' should not prevent a match."""
        assert validator.is_spotify_artist_name_match("The XX", "XX") is True

    def test_accepts_spacing_variation(self, validator: EntityValidator) -> None:
        """Spacing differences should not prevent a match."""
        assert validator.is_spotify_artist_name_match("M83", "M 83") is True
