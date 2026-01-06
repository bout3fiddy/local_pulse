"""Additional tests for Google Places extractor edge cases."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import httpx
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

# Ensure package initialization avoids circular import during experimental module load.
import apps.enrichment.extractors  # noqa: F401
from apps.experimental.google_places_extractor import (
    APIRequestError,
    GooglePlacesExtractor,
    async_main,
    display_places_rich,
)
from apps.enrichment.utils.cost_calculator import CostCalculationError
from apps.shared.constants import GOOGLE_PLACES_API_MAX_RESULTS, HTTP_OK
from tests.constants import TEST_LATITUDE, TEST_LONGITUDE, TEST_RATING, TEST_RATING_COUNT

API_KEY = "test-google-places-key"
QUERY = "coffee in amsterdam"
REGION_CODE = "NL"
FIELD_MASK = "places.displayName"
MAX_RESULTS_OVER_LIMIT = GOOGLE_PLACES_API_MAX_RESULTS + 1
EXPECTED_MAX_RESULTS = GOOGLE_PLACES_API_MAX_RESULTS
EXPECTED_NAME = "Cafe"
ERROR_MESSAGE = "boom"
NON_OK_STATUS = HTTP_OK + 1
TIMEOUT_FRAGMENT = "timeout"
NON_OK_FRAGMENT = "status"
RICH_QUERY = "rich query"
PLACE_NAME = "Test Cafe"
PLACE_ADDRESS = "123 Lane"
PLACE_WEBSITE = "https://example.com"
PRICE_LEVEL = "PRICE_LEVEL_EXPENSIVE"
OPEN_NOW_STATUS = False
EDITORIAL_SUMMARY = "Summary"
GOOGLE_MAPS_URI = "https://maps.example.com"
GOOGLE_MAPS_EMBED = "https://maps.example.com/embed"
GOOGLE_STREET_VIEW = "https://maps.example.com/street"
GOOGLE_DIRECTIONS = "https://maps.example.com/directions"
GOOGLE_SEARCH = "https://maps.example.com/search"
PHOTO_NAME = "photo1"
REVIEW_TEXT = "Great"
PHONE_NUMBER = "+1 555 000 0000"
EMPTY_RESPONSE = {}
PLACE_NAME_TWO = "Second Place"
PLACE_ADDRESS_TWO = "456 Lane"


@dataclass
class DummyResponse:
    status_code: int
    data: dict[str, Any]
    text: str = ""

    def json(self) -> dict[str, Any]:
        return self.data


class DummyClient:
    def __init__(self, response: DummyResponse, *, raise_exc: Exception | None = None) -> None:
        self._response = response
        self._raise_exc = raise_exc

    async def post(self, _url: str, *, headers: dict[str, str], json: dict[str, Any]) -> DummyResponse:
        if self._raise_exc:
            raise self._raise_exc
        return self._response


class DummyAsyncClient:
    def __init__(self, client: DummyClient) -> None:
        self._client = client

    async def __aenter__(self) -> DummyClient:
        return self._client

    async def __aexit__(self, exc_type: object, exc: object, tb: object) -> bool:
        return False


def test_build_request_headers_includes_required_fields() -> None:
    extractor = GooglePlacesExtractor(api_key=API_KEY)

    headers = extractor._build_request_headers(FIELD_MASK)

    assert headers["Content-Type"] == "application/json"
    assert headers["X-Goog-Api-Key"] == API_KEY
    assert headers["X-Goog-FieldMask"] == FIELD_MASK


def test_build_request_payload_caps_results_and_includes_options() -> None:
    extractor = GooglePlacesExtractor(api_key=API_KEY)

    payload = extractor._build_request_payload(
        QUERY,
        MAX_RESULTS_OVER_LIMIT,
        include_only_open=True,
        region_code=REGION_CODE,
    )

    assert payload["textQuery"] == QUERY
    assert payload["maxResultCount"] == EXPECTED_MAX_RESULTS
    assert payload["openNow"] is True
    assert payload["regionCode"] == REGION_CODE


def test_parse_response_skips_invalid_place() -> None:
    extractor = GooglePlacesExtractor(api_key=API_KEY)

    response_data = {
        "places": [
            "invalid",
            {"displayName": {"text": EXPECTED_NAME}},
        ]
    }

    places = extractor._parse_response(response_data)

    assert len(places) == 1
    assert places[0]["name"] == EXPECTED_NAME


@pytest.mark.asyncio
async def test_search_places_returns_empty_for_blank_query() -> None:
    extractor = GooglePlacesExtractor(api_key=API_KEY)

    result = await extractor.search_places("   ")

    assert result == []


@pytest.mark.asyncio
async def test_search_places_raises_on_non_200(monkeypatch: pytest.MonkeyPatch) -> None:
    extractor = GooglePlacesExtractor(api_key=API_KEY)
    response = DummyResponse(status_code=NON_OK_STATUS, data={}, text=ERROR_MESSAGE)

    monkeypatch.setattr(
        "apps.experimental.google_places_extractor.async_http_client",
        lambda timeout: DummyAsyncClient(DummyClient(response)),
    )

    with pytest.raises(APIRequestError, match=NON_OK_FRAGMENT):
        await extractor.search_places(QUERY)


@pytest.mark.asyncio
async def test_search_places_raises_on_error_payload(monkeypatch: pytest.MonkeyPatch) -> None:
    extractor = GooglePlacesExtractor(api_key=API_KEY)
    response = DummyResponse(status_code=HTTP_OK, data={"error": ERROR_MESSAGE})

    monkeypatch.setattr(
        "apps.experimental.google_places_extractor.async_http_client",
        lambda timeout: DummyAsyncClient(DummyClient(response)),
    )

    with pytest.raises(APIRequestError, match=ERROR_MESSAGE):
        await extractor.search_places(QUERY)


@pytest.mark.asyncio
async def test_search_places_handles_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    extractor = GooglePlacesExtractor(api_key=API_KEY)
    response = DummyResponse(status_code=HTTP_OK, data={"places": []})

    timeout_exc = httpx.TimeoutException(ERROR_MESSAGE)

    monkeypatch.setattr(
        "apps.experimental.google_places_extractor.async_http_client",
        lambda timeout: DummyAsyncClient(DummyClient(response, raise_exc=timeout_exc)),
    )

    with pytest.raises(APIRequestError, match=TIMEOUT_FRAGMENT):
        await extractor.search_places(QUERY)


@pytest.mark.asyncio
async def test_search_places_logs_empty_response_and_cost_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    extractor = GooglePlacesExtractor(api_key=API_KEY)
    response = DummyResponse(status_code=HTTP_OK, data=EMPTY_RESPONSE)

    cost_tracker = MagicMock()
    cost_tracker.calculate_google_places_cost.side_effect = CostCalculationError("cost")
    cost_tracker.track_api_call = MagicMock()
    extractor.cost_tracker = cost_tracker

    monkeypatch.setattr(
        "apps.experimental.google_places_extractor.async_http_client",
        lambda timeout: DummyAsyncClient(DummyClient(response)),
    )

    results = await extractor.search_places(QUERY)

    assert results == []


def test_display_places_rich_with_console_empty_results() -> None:
    mock_console = MagicMock()

    with (
        patch("apps.enrichment.utils.rich_utils.get_console", return_value=mock_console),
        patch("apps.enrichment.utils.rich_utils.print_panel") as mock_print_panel,
    ):
        display_places_rich([], RICH_QUERY)

    mock_print_panel.assert_called_once()
    mock_console.print.assert_not_called()


def test_display_places_rich_falls_back_when_console_missing(
    capsys: pytest.CaptureFixture,
) -> None:
    places = [
        {
            "name": PLACE_NAME,
            "address": PLACE_ADDRESS,
            "rating": TEST_RATING,
            "user_rating_count": TEST_RATING_COUNT,
            "website": PLACE_WEBSITE,
        }
    ]

    with patch("apps.enrichment.utils.rich_utils.get_console", return_value=None):
        display_places_rich(places, RICH_QUERY)

    captured = capsys.readouterr()
    assert PLACE_NAME in captured.out
    assert PLACE_ADDRESS in captured.out


def test_display_places_rich_adds_spacing_between_places() -> None:
    mock_console = MagicMock()
    places = [
        {"name": PLACE_NAME, "address": PLACE_ADDRESS},
        {"name": PLACE_NAME_TWO, "address": PLACE_ADDRESS_TWO},
    ]

    with (
        patch("apps.enrichment.utils.rich_utils.get_console", return_value=mock_console),
        patch("apps.enrichment.utils.rich_utils.print_panel"),
    ):
        display_places_rich(places, RICH_QUERY)

    assert any(call.args == () for call in mock_console.print.call_args_list)


def test_display_places_rich_renders_details() -> None:
    mock_console = MagicMock()
    places = [
        {
            "name": PLACE_NAME,
            "address": PLACE_ADDRESS,
            "rating": TEST_RATING,
            "user_rating_count": TEST_RATING_COUNT,
            "website": PLACE_WEBSITE,
            "phone_international": PHONE_NUMBER,
            "google_maps_uri": GOOGLE_MAPS_URI,
            "embed_urls": {
                "google_maps_embed": GOOGLE_MAPS_EMBED,
                "google_street_view_embed": GOOGLE_STREET_VIEW,
                "google_directions_url": GOOGLE_DIRECTIONS,
                "google_search_url": GOOGLE_SEARCH,
            },
            "location": {"latitude": TEST_LATITUDE, "longitude": TEST_LONGITUDE},
            "price_level": PRICE_LEVEL,
            "current_opening_hours": {"openNow": OPEN_NOW_STATUS},
            "editorial_summary": EDITORIAL_SUMMARY,
            "types": ["cafe"],
            "photos": [{"name": PHOTO_NAME}],
            "reviews": [{"text": REVIEW_TEXT}],
            "accessibility_options": {
                "wheelchairAccessibleEntrance": True,
                "wheelchairAccessibleParking": True,
            },
            "payment_options": {
                "acceptsCreditCards": True,
                "acceptsCashOnly": True,
                "acceptsNfc": True,
            },
        }
    ]

    with (
        patch("apps.enrichment.utils.rich_utils.get_console", return_value=mock_console),
        patch("apps.enrichment.utils.rich_utils.print_panel") as mock_print_panel,
    ):
        display_places_rich(places, RICH_QUERY)

    assert mock_print_panel.call_count >= 1
    assert mock_console.print.call_count >= 1


@pytest.mark.asyncio
async def test_async_main_handles_api_request_error(monkeypatch: pytest.MonkeyPatch) -> None:
    test_args = ["apps/experimental/google_places_extractor.py", QUERY]
    monkeypatch.setattr("sys.argv", test_args)

    mock_extractor = MagicMock()
    mock_extractor.search_places = AsyncMock(side_effect=APIRequestError(ERROR_MESSAGE))

    with (
        patch("apps.experimental.google_places_extractor.GooglePlacesExtractor", return_value=mock_extractor),
        patch("apps.enrichment.utils.rich_utils.print_error") as mock_print_error,
    ):
        with pytest.raises(SystemExit) as exc_info:
            await async_main()

    assert exc_info.value.code == 1
    mock_print_error.assert_called()


@pytest.mark.asyncio
async def test_async_main_handles_unexpected_error(monkeypatch: pytest.MonkeyPatch) -> None:
    test_args = ["apps/experimental/google_places_extractor.py", QUERY]
    monkeypatch.setattr("sys.argv", test_args)

    mock_extractor = MagicMock()
    mock_extractor.search_places = AsyncMock(side_effect=RuntimeError(ERROR_MESSAGE))

    with (
        patch("apps.experimental.google_places_extractor.GooglePlacesExtractor", return_value=mock_extractor),
        patch("apps.enrichment.utils.rich_utils.print_error") as mock_print_error,
    ):
        with pytest.raises(SystemExit) as exc_info:
            await async_main()

    assert exc_info.value.code == 1
    mock_print_error.assert_called()
