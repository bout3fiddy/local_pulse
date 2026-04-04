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
