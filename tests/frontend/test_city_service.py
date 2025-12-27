"""Tests for city_service."""

import pytest

from apps.frontend.services.city_service import (
    city_to_color,
    extract_city_from_google_places,
)


class TestCityToColor:
    """Tests for city_to_color function."""

    def test_empty_string_returns_default(self) -> None:
        """Empty string should return default gray color."""
        assert city_to_color("") == "#64748b"

    def test_none_returns_default(self) -> None:
        """None should return default gray color."""
        assert city_to_color(None) == "#64748b"

    def test_same_city_returns_same_color(self) -> None:
        """Same city should always return the same color (deterministic)."""
        color1 = city_to_color("Utrecht")
        color2 = city_to_color("Utrecht")
        assert color1 == color2

    def test_different_cities_likely_different_colors(self) -> None:
        """Different cities should likely return different colors."""
        cities = ["Amsterdam", "Utrecht", "Rotterdam", "Den Haag", "Eindhoven"]
        colors = [city_to_color(city) for city in cities]
        # At least some colors should be different (not all the same)
        unique_colors = set(colors)
        assert len(unique_colors) > 1

    def test_returns_valid_hex_color(self) -> None:
        """Should return a valid hex color format."""
        color = city_to_color("Amsterdam")
        assert color.startswith("#")
        assert len(color) == 7
        # Validate hex characters (excluding #)
        hex_part = color[1:]
        assert all(c in "0123456789abcdef" for c in hex_part.lower())

    def test_case_sensitivity(self) -> None:
        """Different cases should produce different colors (hash-based)."""
        color_lower = city_to_color("amsterdam")
        color_upper = city_to_color("AMSTERDAM")
        color_mixed = city_to_color("Amsterdam")
        # These should be different due to hash-based generation
        assert color_lower != color_mixed or color_upper != color_mixed

    def test_whitespace_only_returns_default(self) -> None:
        """Whitespace-only string is still truthy, should not return default."""
        # Note: "   " is truthy in Python, so it will generate a color
        color = city_to_color("   ")
        # This will actually hash the whitespace string
        assert color.startswith("#")


class TestExtractCityFromGooglePlaces:
    """Tests for extract_city_from_google_places function."""

    def test_none_input(self) -> None:
        """None input should return None."""
        assert extract_city_from_google_places(None) is None

    def test_empty_dict(self) -> None:
        """Empty dict should return None."""
        assert extract_city_from_google_places({}) is None

    def test_non_dict_input_returns_none(self) -> None:
        """Non-dict input should return None."""
        assert extract_city_from_google_places("not a dict") is None
        assert extract_city_from_google_places([]) is None
        assert extract_city_from_google_places(123) is None

    # Strategy 1: addressComponents (New API format)
    def test_strategy_1_address_components_new_format_with_long_text(self) -> None:
        """Test addressComponents with longText field (New API format)."""
        data = {
            "addressComponents": [
                {"types": ["street_number"], "longText": "123"},
                {"types": ["route"], "longText": "Oudegracht"},
                {"types": ["locality"], "longText": "Utrecht"},
                {"types": ["country"], "longText": "Netherlands"},
            ]
        }
        assert extract_city_from_google_places(data) == "Utrecht"

    def test_strategy_1_address_components_new_format_with_long_name(self) -> None:
        """Test addressComponents with longName field."""
        data = {
            "addressComponents": [
                {"types": ["street_number"], "longName": "42"},
                {"types": ["route"], "longName": "Damrak"},
                {"types": ["locality"], "longName": "Amsterdam"},
                {"types": ["country"], "longName": "Netherlands"},
            ]
        }
        assert extract_city_from_google_places(data) == "Amsterdam"

    def test_strategy_1_address_components_with_short_text_fallback(self) -> None:
        """Test addressComponents falling back to shortText."""
        data = {
            "addressComponents": [
                {"types": ["locality"], "shortText": "Rotterdam"},
            ]
        }
        assert extract_city_from_google_places(data) == "Rotterdam"

    def test_strategy_1_no_locality_type(self) -> None:
        """Test addressComponents without locality type falls through."""
        data = {
            "addressComponents": [
                {"types": ["street_number"], "longText": "123"},
                {"types": ["country"], "longText": "Netherlands"},
            ]
        }
        # Should return None as no locality found and no other strategies match
        assert extract_city_from_google_places(data) is None

    # Strategy 2: address_components (old format)
    def test_strategy_2_address_components_old_format_with_long_name(self) -> None:
        """Test address_components with long_name field (old API format)."""
        data = {
            "address_components": [
                {"types": ["street_number"], "long_name": "1"},
                {"types": ["route"], "long_name": "Markt"},
                {"types": ["locality"], "long_name": "Delft"},
                {"types": ["country"], "long_name": "Netherlands"},
            ]
        }
        assert extract_city_from_google_places(data) == "Delft"

    def test_strategy_2_address_components_old_format_with_short_name_fallback(
        self,
    ) -> None:
        """Test address_components falling back to short_name."""
        data = {
            "address_components": [
                {"types": ["locality"], "short_name": "Den Haag"},
            ]
        }
        assert extract_city_from_google_places(data) == "Den Haag"

    def test_strategy_2_falls_through_when_strategy_1_fails(self) -> None:
        """Test that strategy 2 is tried when strategy 1 has no locality."""
        data = {
            "addressComponents": [
                {"types": ["country"], "longText": "Netherlands"},
            ],
            "address_components": [
                {"types": ["locality"], "long_name": "Groningen"},
            ],
        }
        assert extract_city_from_google_places(data) == "Groningen"

    # Strategy 3: Parse from formatted address
    def test_strategy_3_street_in_city_format(self) -> None:
        """Test parsing 'Street in City' format."""
        data = {"formattedAddress": "Rhoneweg 6 in Amsterdam"}
        assert extract_city_from_google_places(data) == "Amsterdam"

    def test_strategy_3_street_in_city_with_country_filtered(self) -> None:
        """Test 'Street in City Netherlands' filters out country."""
        data = {"formattedAddress": "Vredenburgkade 11 in Utrecht Netherlands"}
        assert extract_city_from_google_places(data) == "Utrecht"

    def test_strategy_3_street_in_city_nederland_filtered(self) -> None:
        """Test 'Street in City Nederland' filters out Dutch country name."""
        data = {"formattedAddress": "Kalverstraat 1 in Amsterdam Nederland"}
        assert extract_city_from_google_places(data) == "Amsterdam"

    def test_strategy_3_street_in_city_nl_filtered(self) -> None:
        """Test 'Street in City NL' filters out country code."""
        data = {"formattedAddress": "Neude 5 in Utrecht NL"}
        assert extract_city_from_google_places(data) == "Utrecht"

    def test_strategy_3_postal_code_format(self) -> None:
        """Test parsing address with postal code before city."""
        data = {"formattedAddress": "Vredenburgkade 11, 3511 WC Utrecht"}
        assert extract_city_from_google_places(data) == "Utrecht"

    def test_strategy_3_postal_code_format_with_country(self) -> None:
        """Test parsing address with postal code and country filtered."""
        data = {"formattedAddress": "Damrak 1, 1012 LG Amsterdam, Netherlands"}
        assert extract_city_from_google_places(data) == "Amsterdam"

    def test_strategy_3_comma_separated_city(self) -> None:
        """Test parsing comma-separated address with city."""
        data = {"formattedAddress": "Main Street 123, Rotterdam, Netherlands"}
        assert extract_city_from_google_places(data) == "Rotterdam"

    def test_strategy_3_address_field(self) -> None:
        """Test using 'address' field instead of 'formattedAddress'."""
        data = {"address": "Stationsplein 1, 3511 ED Utrecht"}
        assert extract_city_from_google_places(data) == "Utrecht"

    def test_strategy_3_formatted_address_snake_case(self) -> None:
        """Test using 'formatted_address' field (snake_case)."""
        data = {"formatted_address": "Coolsingel 10, 3012 AA Rotterdam"}
        assert extract_city_from_google_places(data) == "Rotterdam"

    def test_strategy_3_filters_country_codes(self) -> None:
        """Test that short uppercase country codes are filtered."""
        data = {"formattedAddress": "Street 1, 1234 AB Amsterdam, NL"}
        # NL should be filtered as country code
        assert extract_city_from_google_places(data) == "Amsterdam"

    def test_strategy_3_skips_country_name_parts(self) -> None:
        """Test that country names as address parts are skipped."""
        data = {"formattedAddress": "Street 1, Netherlands"}
        # Only has country, no city - should return None
        assert extract_city_from_google_places(data) is None

    def test_strategy_3_multi_word_city(self) -> None:
        """Test parsing multi-word city name."""
        data = {"formattedAddress": "Plein 1, 2511 CR Den Haag"}
        assert extract_city_from_google_places(data) == "Den Haag"

    # Strategy 4: Direct field names
    def test_strategy_4_city_field(self) -> None:
        """Test direct 'city' field."""
        data = {"city": "Eindhoven"}
        assert extract_city_from_google_places(data) == "Eindhoven"

    def test_strategy_4_locality_field(self) -> None:
        """Test direct 'locality' field."""
        data = {"locality": "Maastricht"}
        assert extract_city_from_google_places(data) == "Maastricht"

    def test_strategy_4_administrative_area_level_2(self) -> None:
        """Test 'administrative_area_level_2' field as fallback."""
        data = {"administrative_area_level_2": "Arnhem"}
        assert extract_city_from_google_places(data) == "Arnhem"

    def test_strategy_4_city_takes_precedence(self) -> None:
        """Test 'city' field takes precedence over 'locality'."""
        data = {"city": "Tilburg", "locality": "Other"}
        assert extract_city_from_google_places(data) == "Tilburg"

    # Priority tests - earlier strategies should win
    def test_strategy_1_takes_precedence_over_strategy_4(self) -> None:
        """Test addressComponents takes precedence over direct fields."""
        data = {
            "addressComponents": [
                {"types": ["locality"], "longText": "Amsterdam"},
            ],
            "city": "Rotterdam",
        }
        assert extract_city_from_google_places(data) == "Amsterdam"

    def test_strategy_2_takes_precedence_over_strategy_3(self) -> None:
        """Test address_components takes precedence over formatted address."""
        data = {
            "address_components": [
                {"types": ["locality"], "long_name": "Utrecht"},
            ],
            "formattedAddress": "Street 1 in Amsterdam",
        }
        assert extract_city_from_google_places(data) == "Utrecht"

    # Edge cases
    def test_empty_address_components(self) -> None:
        """Test empty addressComponents array."""
        data = {"addressComponents": []}
        assert extract_city_from_google_places(data) is None

    def test_locality_with_empty_values(self) -> None:
        """Test locality component with empty string values."""
        data = {
            "addressComponents": [
                {"types": ["locality"], "longText": "", "longName": "", "shortText": ""},
            ]
        }
        # Empty strings are falsy, should fall through
        assert extract_city_from_google_places(data) is None

    def test_types_not_a_list(self) -> None:
        """Test handling of types field that isn't a list."""
        data = {
            "addressComponents": [
                {"types": "locality", "longText": "Amsterdam"},  # types is string, not list
            ]
        }
        # Should not match because types check expects list
        assert extract_city_from_google_places(data) is None

    def test_holland_filtered_in_street_format(self) -> None:
        """Test 'holland' is also filtered out."""
        data = {"formattedAddress": "Street 1 in Amsterdam Holland"}
        assert extract_city_from_google_places(data) == "Amsterdam"

    def test_real_google_places_response_structure(self) -> None:
        """Test with a realistic Google Places API response structure."""
        data = {
            "id": "ChIJVXealLU_xkcRja_At0z9AGY",
            "displayName": {"text": "TivoliVredenburg", "languageCode": "nl"},
            "addressComponents": [
                {"longText": "11", "shortText": "11", "types": ["street_number"]},
                {
                    "longText": "Vredenburgkade",
                    "shortText": "Vredenburgkade",
                    "types": ["route"],
                },
                {
                    "longText": "Utrecht",
                    "shortText": "Utrecht",
                    "types": ["locality", "political"],
                },
                {
                    "longText": "Utrecht",
                    "shortText": "Utrecht",
                    "types": ["administrative_area_level_2", "political"],
                },
                {
                    "longText": "Utrecht",
                    "shortText": "UT",
                    "types": ["administrative_area_level_1", "political"],
                },
                {
                    "longText": "Netherlands",
                    "shortText": "NL",
                    "types": ["country", "political"],
                },
                {
                    "longText": "3511 WC",
                    "shortText": "3511 WC",
                    "types": ["postal_code"],
                },
            ],
            "formattedAddress": "Vredenburgkade 11, 3511 WC Utrecht, Netherlands",
        }
        assert extract_city_from_google_places(data) == "Utrecht"
