"""
Tests for Google Places API Extractor

Test Coverage:
    - Happy path place search with various query types
    - Edge cases (empty queries, malformed responses)
    - Error conditions (missing API key, network failures, API errors)
    - Response parsing with different place data structures
    - Configuration parameters (field masks, result limits)
    - Performance boundaries and timeout handling
"""

import os
import sys
from unittest.mock import AsyncMock, Mock, patch

import httpx
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from apps.experimental.google_places_extractor import (
    APIKeyMissingError,
    APIRequestError,
    GooglePlacesExtractor,
    display_places_rich,
)
from tests.constants import (
    API_MAX_RESULTS,
    DEFAULT_PAGE_SIZE,
    EXPECTED_RESULT_COUNT_2,
    EXPECTED_RESULT_COUNT_20,
    GOOGLE_PLACES_TIMEOUT,
    TEST_LATITUDE,
    TEST_LONGITUDE,
    TEST_RATING,
    TEST_RATING_COUNT,
)


@pytest.fixture
def mock_api_key():
    """Provide a mock API key for testing."""
    return "test_google_places_api_key_12345"


@pytest.fixture
def extractor_with_mock_key(mock_api_key):
    """Create extractor instance with mock API key."""
    return GooglePlacesExtractor(api_key=mock_api_key)


@pytest.fixture
def sample_places_response():
    """Sample comprehensive Google Places API response for testing."""
    return {
        "places": [
            {
                "id": "ChIJN1t_tDeuEmsRUsoyG83frY4",
                "displayName": {"text": "Blue Bottle Coffee"},
                "formattedAddress": "1 Ferry Building, San Francisco, CA 94111, USA",
                "shortFormattedAddress": "1 Ferry Building",
                "primaryType": "cafe",
                "rating": 4.2,
                "userRatingCount": 1205,
                "types": ["cafe", "food", "point_of_interest"],
                "businessStatus": "OPERATIONAL",
                "websiteUri": "https://bluebottlecoffee.com",
                "internationalPhoneNumber": "+1 415-394-7601",
                "nationalPhoneNumber": "(415) 394-7601",
                "googleMapsUri": "https://maps.google.com/?cid=12345",
                "location": {"latitude": 37.7956, "longitude": -122.3936},
                "plusCode": {
                    "globalCode": "849VQWVM+R2",
                    "compoundCode": "QWVM+R2 San Francisco, CA, USA",
                },
                "currentOpeningHours": {
                    "openNow": True,
                    "periods": [
                        {
                            "open": {"day": 0, "hour": 6, "minute": 0},
                            "close": {"day": 0, "hour": 20, "minute": 0},
                        }
                    ],
                },
                "priceLevel": "PRICE_LEVEL_MODERATE",
                "editorialSummary": {
                    "text": "Specialty coffee roaster with artisanal brewing methods"
                },
                "photos": [
                    {"name": "photo1", "widthPx": 400, "heightPx": 300},
                    {"name": "photo2", "widthPx": 400, "heightPx": 300},
                ],
                "reviews": [
                    {"text": "Great coffee!", "rating": 5},
                    {"text": "Nice atmosphere", "rating": 4},
                ],
                "paymentOptions": {"acceptsCreditCards": True, "acceptsNfc": True},
                "accessibilityOptions": {
                    "wheelchairAccessibleEntrance": True,
                    "wheelchairAccessibleParking": False,
                },
            },
            {
                "id": "ChIJN1t_tDeuEmsRUsoyG83frY5",
                "displayName": {"text": "Ritual Coffee Roasters"},
                "formattedAddress": "1026 Valencia St, San Francisco, CA 94110, USA",
                "shortFormattedAddress": "1026 Valencia St",
                "primaryType": "cafe",
                "rating": 4.1,
                "userRatingCount": 892,
                "types": ["cafe", "food"],
                "businessStatus": "OPERATIONAL",
                "websiteUri": "https://ritualcoffee.com",
                "internationalPhoneNumber": "+1 415-641-1024",
                "location": {"latitude": 37.7567, "longitude": -122.4211},
            },
        ]
    }


class TestGooglePlacesExtractorInit:
    """Test GooglePlacesExtractor initialization."""

    def test_init_with_api_key_parameter(self, mock_api_key):
        """Test initialization with API key parameter."""
        extractor = GooglePlacesExtractor(api_key=mock_api_key)
        assert extractor.api_key == mock_api_key
        assert extractor.timeout == GOOGLE_PLACES_TIMEOUT  # Default timeout

    def test_init_with_custom_timeout(self, mock_api_key):
        """Test initialization with custom timeout."""
        custom_timeout = 30.0
        extractor = GooglePlacesExtractor(api_key=mock_api_key, timeout=custom_timeout)
        assert extractor.timeout == custom_timeout

    @patch.dict(os.environ, {"GOOGLE_PLACES_API_KEY": "env_api_key_123"}, clear=True)
    def test_init_with_env_var_api_key(self):
        """Test initialization using environment variable API key."""
        with patch(
            "apps.experimental.google_places_extractor.settings.google_places_api_key",
            "env_api_key_123",
        ):
            extractor = GooglePlacesExtractor()
        assert extractor.api_key == "env_api_key_123"

    @patch.dict(os.environ, {}, clear=True)
    def test_init_missing_api_key_raises_error(self):
        """Test that missing API key raises APIKeyMissingError."""
        with (
            patch("apps.experimental.google_places_extractor.settings.google_places_api_key", None),
            pytest.raises(APIKeyMissingError) as exc_info,
        ):
            GooglePlacesExtractor()

        assert "Google Places API key required" in str(exc_info.value)

    def test_init_sets_api_key_and_timeout(self, extractor_with_mock_key, mock_api_key):
        """Test that initialization sets API key and timeout correctly."""
        assert extractor_with_mock_key.api_key == mock_api_key
        assert extractor_with_mock_key.timeout == GOOGLE_PLACES_TIMEOUT


class TestSearchPlaces:
    """Test search_places method functionality."""

    @pytest.mark.asyncio
    async def test_search_places_success(
        self, extractor_with_mock_key, sample_places_response
    ):
        """Test successful place search."""
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = sample_places_response

        with patch("httpx.AsyncClient") as mock_client_class:
            mock_client = AsyncMock()
            mock_client.post.return_value = mock_response
            mock_client_class.return_value.__aenter__.return_value = mock_client

            result = await extractor_with_mock_key.search_places("coffee shops in San Francisco")

        assert len(result) == EXPECTED_RESULT_COUNT_2
        assert result[0]["name"] == "Blue Bottle Coffee"
        assert result[0]["address"] == "1 Ferry Building, San Francisco, CA 94111, USA"
        assert result[0]["rating"] == TEST_RATING
        assert result[0]["user_rating_count"] == TEST_RATING_COUNT
        assert result[0]["location"]["latitude"] == TEST_LATITUDE
        assert result[0]["location"]["longitude"] == TEST_LONGITUDE
        assert "cafe" in result[0]["types"]

        assert result[0]["id"] == "ChIJN1t_tDeuEmsRUsoyG83frY4"
        assert result[0]["website"] == "https://bluebottlecoffee.com"
        assert result[0]["phone_international"] == "+1 415-394-7601"
        assert result[0]["phone_national"] == "(415) 394-7601"
        assert result[0]["google_maps_uri"] == "https://maps.google.com/?cid=12345"
        assert result[0]["primary_type"] == "cafe"
        assert result[0]["short_address"] == "1 Ferry Building"
        assert (
            result[0]["editorial_summary"]
            == "Specialty coffee roaster with artisanal brewing methods"
        )
        assert result[0]["price_level"] == "PRICE_LEVEL_MODERATE"
        assert len(result[0]["photos"]) == EXPECTED_RESULT_COUNT_2
        assert len(result[0]["reviews"]) == EXPECTED_RESULT_COUNT_2
        assert result[0]["payment_options"]["acceptsCreditCards"]
        assert result[0]["accessibility_options"]["wheelchairAccessibleEntrance"]

    @pytest.mark.asyncio
    async def test_search_places_empty_query_returns_empty_list(self, extractor_with_mock_key):
        """Test that empty query returns empty results."""
        result = await extractor_with_mock_key.search_places("")
        assert result == []

        result = await extractor_with_mock_key.search_places("   ")
        assert result == []

    @pytest.mark.asyncio
    async def test_search_places_api_error_raises_exception(self, extractor_with_mock_key):
        """Test that API errors raise APIRequestError."""
        mock_response = Mock()
        mock_response.status_code = 400
        mock_response.text = "Bad Request: Invalid query"

        with patch("httpx.AsyncClient") as mock_client_class:
            mock_client = AsyncMock()
            mock_client.post.return_value = mock_response
            mock_client_class.return_value.__aenter__.return_value = mock_client

            with pytest.raises(APIRequestError) as exc_info:
                await extractor_with_mock_key.search_places("invalid query")

        assert "API request failed with status 400" in str(exc_info.value)
        assert "Bad Request: Invalid query" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_search_places_handles_quota_error(self, extractor_with_mock_key):
        """Test that quota errors raise APIRequestError."""
        mock_response = Mock()
        mock_response.status_code = 429
        mock_response.text = "Quota exceeded"

        with patch("httpx.AsyncClient") as mock_client_class:
            mock_client = AsyncMock()
            mock_client.post.return_value = mock_response
            mock_client_class.return_value.__aenter__.return_value = mock_client

            with pytest.raises(APIRequestError) as exc_info:
                await extractor_with_mock_key.search_places("coffee shops")

        assert "Quota exceeded" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_search_places_returns_empty_on_no_results(self, extractor_with_mock_key):
        """Test that empty results return an empty list."""
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"places": []}

        with patch("httpx.AsyncClient") as mock_client_class:
            mock_client = AsyncMock()
            mock_client.post.return_value = mock_response
            mock_client_class.return_value.__aenter__.return_value = mock_client

            result = await extractor_with_mock_key.search_places("empty query")

        assert result == []

    @pytest.mark.asyncio
    async def test_search_places_timeout_raises_exception(self, extractor_with_mock_key):
        """Test that request timeout raises APIRequestError."""
        with patch("httpx.AsyncClient") as mock_client_class:
            mock_client = AsyncMock()
            mock_client.post.side_effect = httpx.TimeoutException("Request timed out")
            mock_client_class.return_value.__aenter__.return_value = mock_client

            with pytest.raises(APIRequestError) as exc_info:
                await extractor_with_mock_key.search_places("coffee shops")

        assert "API request timeout" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_search_places_network_error_raises_exception(self, extractor_with_mock_key):
        """Test that network errors raise APIRequestError."""
        with patch("httpx.AsyncClient") as mock_client_class:
            mock_client = AsyncMock()
            mock_client.post.side_effect = httpx.HTTPStatusError(
                "Network error", request=Mock(), response=Mock()
            )
            mock_client_class.return_value.__aenter__.return_value = mock_client

            with pytest.raises(APIRequestError) as exc_info:
                await extractor_with_mock_key.search_places("coffee shops")

        assert "API request failed for query" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_search_places_with_custom_parameters(self, extractor_with_mock_key):
        """Test search with custom parameters."""
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"places": []}

        with patch("httpx.AsyncClient") as mock_client_class:
            mock_client = AsyncMock()
            mock_client.post.return_value = mock_response
            mock_client_class.return_value.__aenter__.return_value = mock_client

            await extractor_with_mock_key.search_places(
                "restaurants",
                max_results=10,
                field_mask="places.displayName,places.rating",
                include_only_open=True,
            )

            mock_client.post.assert_called_once()
            call_args = mock_client.post.call_args

            headers = call_args[1]["headers"]
            assert headers["X-Goog-FieldMask"] == "places.displayName,places.rating"

            payload = call_args[1]["json"]
            assert payload["textQuery"] == "restaurants"
            assert payload["maxResultCount"] == DEFAULT_PAGE_SIZE
            assert payload["openNow"] is True

    @pytest.mark.asyncio
    async def test_search_places_max_results_capped_at_api_limit(self, extractor_with_mock_key):
        """Test that max_results is capped at API maximum."""
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"places": []}

        with patch("httpx.AsyncClient") as mock_client_class:
            mock_client = AsyncMock()
            mock_client.post.return_value = mock_response
            mock_client_class.return_value.__aenter__.return_value = mock_client

            await extractor_with_mock_key.search_places("restaurants", max_results=50)

            payload = mock_client.post.call_args[1]["json"]
            assert payload["maxResultCount"] == API_MAX_RESULTS


class TestResponseParsing:
    """Test response parsing functionality."""

    def test_parse_response_complete_data(self, extractor_with_mock_key, sample_places_response):
        """Test parsing response with complete place data."""
        result = extractor_with_mock_key._parse_response(sample_places_response)

        assert len(result) == EXPECTED_RESULT_COUNT_2
        place = result[0]
        assert place["name"] == "Blue Bottle Coffee"
        assert place["address"] == "1 Ferry Building, San Francisco, CA 94111, USA"
        assert place["rating"] == TEST_RATING
        assert place["user_rating_count"] == TEST_RATING_COUNT
        assert place["types"] == ["cafe", "food", "point_of_interest"]
        assert place["business_status"] == "OPERATIONAL"
        assert place["location"]["latitude"] == TEST_LATITUDE
        assert place["location"]["longitude"] == TEST_LONGITUDE

    def test_parse_response_missing_optional_fields(self, extractor_with_mock_key):
        """Test parsing response with missing optional fields."""
        response_data = {
            "places": [
                {
                    "displayName": {"text": "Simple Cafe"},
                    "formattedAddress": "123 Main St, City, State",
                    # Missing rating, userRatingCount, types, etc.
                }
            ]
        }

        result = extractor_with_mock_key._parse_response(response_data)

        assert len(result) == 1
        place = result[0]
        assert place["name"] == "Simple Cafe"
        assert place["address"] == "123 Main St, City, State"
        assert place["rating"] == 0.0  # Default value
        assert place["user_rating_count"] == 0  # Default value
        assert place["types"] == []  # Default value
        assert place["business_status"] == ""  # Default value
        assert place["location"]["latitude"] == 0.0
        assert place["location"]["longitude"] == 0.0

    def test_parse_response_empty_places_array(self, extractor_with_mock_key):
        """Test parsing response with empty places array."""
        response_data = {"places": []}

        result = extractor_with_mock_key._parse_response(response_data)

        assert result == []

    def test_parse_response_malformed_place_data_skipped(self, extractor_with_mock_key):
        """Test that malformed place data is handled gracefully."""
        response_data = {
            "places": [
                {"displayName": {"text": "Good Cafe"}, "formattedAddress": "123 Good St"},
                {
                    # Malformed data - missing displayName structure
                    "formattedAddress": "456 Bad St"
                },
                {
                    "displayName": {"text": "Another Good Cafe"},
                    "formattedAddress": "789 Another St",
                },
            ]
        }

        with patch("apps.experimental.google_places_extractor.logger"):
            result = extractor_with_mock_key._parse_response(response_data)

        # Should process all entries, with empty name for malformed data
        assert len(result) == 3
        assert result[0]["name"] == "Good Cafe"
        assert result[1]["name"] == ""  # Empty name for malformed entry
        assert result[1]["address"] == "456 Bad St"
        assert result[2]["name"] == "Another Good Cafe"


class TestHelperMethods:
    """Test helper methods."""

    def test_build_request_headers(self, extractor_with_mock_key, mock_api_key):
        """Test request headers construction."""
        field_mask = "places.displayName,places.rating"

        headers = extractor_with_mock_key._build_request_headers(field_mask)

        expected_headers = {
            "Content-Type": "application/json",
            "X-Goog-Api-Key": mock_api_key,
            "X-Goog-FieldMask": field_mask,
            "User-Agent": "Local-Pulse-Enrichment/1.0",
        }
        assert headers == expected_headers

    def test_build_request_payload_basic(self, extractor_with_mock_key):
        """Test basic request payload construction."""
        payload = extractor_with_mock_key._build_request_payload(
            "coffee shops", 10, include_only_open=False
        )

        expected_payload = {"textQuery": "coffee shops", "maxResultCount": 10}
        assert payload == expected_payload

    def test_build_request_payload_with_open_now(self, extractor_with_mock_key):
        """Test request payload with openNow filter."""
        payload = extractor_with_mock_key._build_request_payload(
            "restaurants", 15, include_only_open=True
        )

        expected_payload = {"textQuery": "restaurants", "maxResultCount": 15, "openNow": True}
        assert payload == expected_payload

    def test_build_request_payload_max_results_capped(self, extractor_with_mock_key):
        """Test that max results is capped at API limit."""
        payload = extractor_with_mock_key._build_request_payload(
            "places",
            100,  # Above API limit
            include_only_open=False,
        )

        assert payload["maxResultCount"] == API_MAX_RESULTS  # API maximum


class TestRichDisplayFunctionality:
    """Test Rich display functionality."""

    @patch("apps.enrichment.utils.rich_utils.print_panel")
    @patch("apps.enrichment.utils.rich_utils.get_console")
    def test_display_places_rich_with_places(self, mock_get_console, _mock_print_panel):
        """Test Rich display with places data."""
        mock_get_console.return_value = None  # Force fallback path

        # Extract places data like the real parser would
        places = [
            {
                "id": "test_id",
                "name": "Test Place",
                "address": "123 Test St",
                "rating": 4.5,
                "user_rating_count": 100,
                "website": "https://test.com",
                "phone_international": "+1 234-567-8900",
                "google_maps_uri": "https://maps.google.com/test",
                "location": {"latitude": 37.7749, "longitude": -122.4194},
                "primary_type": "restaurant",
                "business_status": "OPERATIONAL",
                "types": ["restaurant", "food"],
                "editorial_summary": "Great test restaurant",
                "photos": [{"name": "photo1"}],
                "reviews": [{"text": "Great!", "rating": 5}],
                "accessibility_options": {"wheelchairAccessibleEntrance": True},
                "payment_options": {"acceptsCreditCards": True, "acceptsNfc": True},
            }
        ]

        with patch("builtins.print") as mock_print:
            display_places_rich(places, "test query")

            # Assert fallback prints were used
            mock_print.assert_called()
            printed_texts = [str(call.args[0]) for call in mock_print.call_args_list]
            assert any("Found 1 places" in text for text in printed_texts)
            assert any("Test Place" in text for text in printed_texts)

    @patch("apps.enrichment.utils.rich_utils.print_panel")
    @patch("apps.enrichment.utils.rich_utils.get_console")
    def test_display_places_rich_empty_results(self, mock_get_console, _mock_print_panel):
        """Test Rich display with empty results."""
        mock_get_console.return_value = None  # Force fallback path

        with patch("builtins.print") as mock_print:
            display_places_rich([], "empty query")

            mock_print.assert_called()
            printed_texts = [str(call.args[0]) for call in mock_print.call_args_list]
            assert any("Found 0 places" in text for text in printed_texts)


class TestPerformanceAndEdgeCases:
    """Test performance boundaries and edge cases."""

    @pytest.mark.asyncio
    async def test_search_places_large_response_handling(self, extractor_with_mock_key):
        """Test handling of large API responses."""
        large_response = {
            "places": [
                {
                    "displayName": {"text": f"Place {i}"},
                    "formattedAddress": f"{i} Test Street",
                    "rating": 4.0 + (i % 10) / 10,
                    "userRatingCount": i * 10,
                    "types": ["establishment"],
                    "businessStatus": "OPERATIONAL",
                    "location": {"latitude": 37.7 + i / 1000, "longitude": -122.4 + i / 1000},
                }
                for i in range(20)
            ]
        }

        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = large_response

        with patch("httpx.AsyncClient") as mock_client_class:
            mock_client = AsyncMock()
            mock_client.post.return_value = mock_response
            mock_client_class.return_value.__aenter__.return_value = mock_client

            result = await extractor_with_mock_key.search_places("test query")

        assert len(result) == EXPECTED_RESULT_COUNT_20
        assert all(place["name"].startswith("Place") for place in result)

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "query_length,expected_success",
        [
            ("a", True),
            ("a" * 100, True),
            ("coffee shops in San Francisco with outdoor seating and wifi", True),
        ],
    )
    async def test_search_places_various_query_lengths(
        self, extractor_with_mock_key, query_length, expected_success
    ):
        """Test search with various query lengths."""
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"places": []}

        with patch("httpx.AsyncClient") as mock_client_class:
            mock_client = AsyncMock()
            mock_client.post.return_value = mock_response
            mock_client_class.return_value.__aenter__.return_value = mock_client

            if expected_success:
                result = await extractor_with_mock_key.search_places(query_length)
                assert isinstance(result, list)
            else:
                with pytest.raises(APIRequestError):
                    await extractor_with_mock_key.search_places(query_length)


@pytest.mark.asyncio
async def test_main_function_with_valid_query():
    """Test main function CLI interface with valid query."""
    test_args = ["apps/experimental/google_places_extractor.py", "test coffee shop"]

    with (
        patch.object(sys, "argv", test_args),
        patch(
            "apps.experimental.google_places_extractor.GooglePlacesExtractor"
        ) as mock_extractor_class,
    ):
        mock_extractor = Mock()
        mock_search = AsyncMock(return_value=[
            {
                "name": "Test Coffee Shop",
                "address": "123 Test St",
                "rating": 4.5,
                "user_rating_count": 100,
                "types": ["cafe", "food"],
                "business_status": "OPERATIONAL",
                "location": {"latitude": 37.7749, "longitude": -122.4194},
                "website": "https://testcoffeeshop.com",
            }
        ])
        mock_extractor.search_places = mock_search
        mock_extractor_class.return_value = mock_extractor

        with (
            patch("apps.enrichment.utils.rich_utils.print_panel") as mock_print_panel,
            patch("apps.enrichment.utils.rich_utils.get_console") as mock_get_console,
        ):
            mock_console = Mock()
            mock_get_console.return_value = mock_console

            from apps.experimental.google_places_extractor import async_main

            await async_main()

            assert mock_print_panel.call_count >= 2
            assert mock_get_console.call_count >= 1
            assert mock_console.print.call_count >= 1


def test_main_function_with_invalid_args():
    """Test main function with invalid arguments."""
    test_args = [
        "apps/experimental/google_places_extractor.py"
    ]  # Missing query argument

    with patch.object(sys, "argv", test_args):
        with pytest.raises(SystemExit) as exc_info:
            from apps.experimental.google_places_extractor import main

            main()

        assert exc_info.value.code == 1


def test_main_function_with_api_error():
    """Test main function handling API errors."""
    test_args = ["apps/experimental/google_places_extractor.py", "test query"]

    with (
        patch.object(sys, "argv", test_args),
        patch(
            "apps.experimental.google_places_extractor.GooglePlacesExtractor"
        ) as mock_extractor_class,
    ):
        mock_extractor_class.side_effect = APIKeyMissingError("API key missing")

        with pytest.raises(SystemExit) as exc_info, patch("builtins.print"):
            from apps.experimental.google_places_extractor import main

            main()

        assert exc_info.value.code == 1


if __name__ == "__main__":
    pytest.main([__file__])
