"""
Test Suite for VenueNameNormalizer Service

Purpose:
    Tests the venue name normalization and city extraction logic.
    Pure function tests with no external dependencies.
"""

import pytest

from local_pulse.pipeline.enrichment.services.venue_name_normalizer import VenueNameNormalizer


class TestNormalizeVenueName:
    """Test venue name normalization for comparison."""

    @pytest.fixture
    def normalizer(self):
        return VenueNameNormalizer()

    def test_removes_punctuation(self, normalizer):
        """Should remove punctuation for comparison."""
        assert normalizer.normalize_venue_name("Café Tilt!") == "cafe tilt"
        assert normalizer.normalize_venue_name("Club 'Night'") == "club night"

    def test_strips_diacritics(self, normalizer):
        """Should strip diacritics (accents) for matching."""
        assert normalizer.normalize_venue_name("Café") == "cafe"
        assert normalizer.normalize_venue_name("Müller") == "muller"
        assert normalizer.normalize_venue_name("España") == "espana"

    def test_lowercases_and_trims(self, normalizer):
        """Should lowercase and trim whitespace."""
        assert normalizer.normalize_venue_name("  CLUB ABC  ") == "club abc"

    def test_collapses_multiple_spaces(self, normalizer):
        """Should collapse multiple spaces to single space."""
        assert normalizer.normalize_venue_name("Club   De    Pers") == "club de pers"

    def test_handles_empty_string(self, normalizer):
        """Should handle empty string gracefully."""
        assert normalizer.normalize_venue_name("") == ""

    def test_preserves_alphanumerics(self, normalizer):
        """Should preserve alphanumeric characters."""
        assert normalizer.normalize_venue_name("Club 013") == "club 013"


class TestExtractCityFromPlace:
    """Test city extraction from Google Places results."""

    @pytest.fixture
    def normalizer(self):
        return VenueNameNormalizer()

    def test_extracts_from_address_components(self, normalizer):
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

        city = normalizer.extract_city_from_place(venue_result)

        assert city == "Amsterdam"

    def test_extracts_from_formatted_address(self, normalizer):
        """Should extract city from formatted address when no components."""
        venue_result = {
            "name": "Club ABC",
            "address": "Oudegracht 245, Utrecht, Netherlands",
        }

        city = normalizer.extract_city_from_place(venue_result)

        assert city == "Utrecht"

    def test_returns_none_when_no_city_found(self, normalizer):
        """Should return None when city cannot be determined."""
        venue_result = {"name": "Unknown Venue"}

        city = normalizer.extract_city_from_place(venue_result)

        assert city is None

    def test_handles_legacy_address_component_format(self, normalizer):
        """Should handle legacy long_name format."""
        venue_result = {
            "address_components": [
                {"types": ["locality"], "long_name": "Rotterdam"},
            ],
        }

        city = normalizer.extract_city_from_place(venue_result)

        assert city == "Rotterdam"

    def test_handles_longName_format(self, normalizer):
        """Should handle longName format (another legacy variant)."""
        venue_result = {
            "addressComponents": [
                {"types": ["locality"], "longName": "The Hague"},
            ],
        }

        city = normalizer.extract_city_from_place(venue_result)

        assert city == "The Hague"

    def test_skips_parts_with_numbers(self, normalizer):
        """Should skip address parts that contain numbers."""
        venue_result = {
            "address": "Some Venue, Utrecht, Netherlands",
        }

        city = normalizer.extract_city_from_place(venue_result)

        # Should extract Utrecht
        assert city == "Utrecht"

    def test_prefers_components_over_address_parsing(self, normalizer):
        """Should prefer addressComponents over formatted address."""
        venue_result = {
            "addressComponents": [
                {"types": ["locality"], "longText": "Eindhoven"},
            ],
            "address": "Some Street, Wrong City, Netherlands",
        }

        city = normalizer.extract_city_from_place(venue_result)

        assert city == "Eindhoven"

    def test_handles_formattedAddress_key(self, normalizer):
        """Should handle formattedAddress key."""
        venue_result = {
            "formattedAddress": "Markt 1, Groningen, Netherlands",
        }

        city = normalizer.extract_city_from_place(venue_result)

        assert city == "Groningen"

    def test_empty_address_components_uses_address(self, normalizer):
        """Should fall back to address parsing when components are empty."""
        venue_result = {
            "addressComponents": [],
            "address": "Oude Haven, Amsterdam, Netherlands",
        }

        city = normalizer.extract_city_from_place(venue_result)

        # Should find Amsterdam from the address
        assert city == "Amsterdam"

    def test_extract_city_from_place_handles_missing_components(self, normalizer):
        """Returns None when components exist but no locality is present."""
        venue_result = {
            "addressComponents": [
                {"types": ["country"], "longText": "Netherlands"},
            ],
        }

        city = normalizer.extract_city_from_place(venue_result)

        assert city is None

    def test_extract_city_from_place_handles_non_ascii(self, normalizer):
        """Extracts non-ASCII city names from formatted addresses."""
        venue_result = {
            "formattedAddress": "Marienplatz 1, München, Germany",
        }

        city = normalizer.extract_city_from_place(venue_result)

        assert city == "München"

    def test_extracts_city_from_direct_field(
        self, normalizer: VenueNameNormalizer
    ) -> None:
        """Direct city fields should take precedence over components."""
        venue_result = {
            "city": "Boston",
            "addressComponents": [
                {"types": ["locality"], "longText": "Chicago"},
            ],
        }

        city = normalizer.extract_city_from_place(venue_result)

        assert city == "Boston"

    def test_parse_city_skips_parts_with_digits(
        self, normalizer: VenueNameNormalizer
    ) -> None:
        """Parts containing digits should be ignored when parsing address."""
        venue_result = {"address": "123 Main St, 94110, USA"}

        city = normalizer.extract_city_from_place(venue_result)

        assert city is None

    def test_parse_city_skips_short_parts(self, normalizer: VenueNameNormalizer) -> None:
        """Very short address parts should not be treated as city names."""
        venue_result = {"address": "NY, USA"}

        city = normalizer.extract_city_from_place(venue_result)

        assert city is None
