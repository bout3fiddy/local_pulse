"""Tests for Google Places autocomplete extractor."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pytest

from local_pulse.integrations.google_places.autocomplete import (
    APIRequestError,
    AutocompleteResponsePayload,
    GooglePlacesAutocompleteExtractor,
)
from local_pulse.shared.constants import GOOGLE_PLACES_DEFAULT_TIMEOUT_SECONDS

API_KEY = "autocomplete-key"
API_URL = "https://places.test/autocomplete"
QUERY = "Coffee shop"
FIELD_MASK = "suggestions.placePrediction.placeId"
PLACE_ID = "place-1"
MAIN_TEXT = "Cafe"
SECONDARY_TEXT = "Main Street"
TEXT_FALLBACK = "Fallback"
MAX_RESULTS = 1


@dataclass
class DummyResponse:
    payload: dict[str, Any]

    def json(self) -> dict[str, Any]:
        return self.payload

    def raise_for_status(self) -> None:
        return None


class DummyClient:
    def __init__(self, response: DummyResponse) -> None:
        self._response = response

    async def post(
        self, _url: str, *, headers: dict[str, str], json: dict[str, Any]
    ) -> DummyResponse:
        return self._response


class DummyAsyncClient:
    def __init__(self, client: DummyClient) -> None:
        self._client = client

    async def __aenter__(self) -> DummyClient:
        return self._client

    async def __aexit__(
        self, exc_type: object | None, exc: BaseException | None, tb: object | None
    ) -> bool:
        return False


def test_init_requires_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "local_pulse.integrations.google_places.autocomplete.settings.google_places_api_key",
        None,
    )

    with pytest.raises(APIRequestError, match="API key"):
        GooglePlacesAutocompleteExtractor(api_key=None, api_url=API_URL)


def test_init_requires_api_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "local_pulse.integrations.google_places.autocomplete.settings.google_places_autocomplete_api_url",
        None,
    )

    with pytest.raises(APIRequestError, match="API URL"):
        GooglePlacesAutocompleteExtractor(api_key=API_KEY, api_url=None)


def test_build_headers_and_payload() -> None:
    extractor = GooglePlacesAutocompleteExtractor(
        api_key=API_KEY,
        api_url=API_URL,
        timeout=GOOGLE_PLACES_DEFAULT_TIMEOUT_SECONDS,
    )

    headers = extractor._build_headers(FIELD_MASK)
    payload = extractor._build_payload(QUERY)

    assert headers["X-Goog-Api-Key"] == API_KEY
    assert headers["X-Goog-FieldMask"] == FIELD_MASK
    assert payload["input"] == QUERY


def test_parse_predictions_handles_structured_and_text_fallback() -> None:
    extractor = GooglePlacesAutocompleteExtractor(api_key=API_KEY, api_url=API_URL)

    payload = AutocompleteResponsePayload.model_validate(
        {
            "suggestions": [
                {"placePrediction": {"placeId": PLACE_ID, "structuredFormat": {}}},
                {
                    "placePrediction": {
                        "placeId": PLACE_ID,
                        "structuredFormat": {
                            "mainText": {"text": MAIN_TEXT},
                            "secondaryText": {"text": SECONDARY_TEXT},
                        },
                    }
                },
                {
                    "placePrediction": {
                        "placeId": PLACE_ID,
                        "text": {"text": TEXT_FALLBACK},
                    }
                },
            ]
        }
    )

    results = extractor._parse_predictions(payload)

    assert results[0]["place_id"] == PLACE_ID
    assert results[0]["provider"] == "google_places"
    assert results[1]["address"] == SECONDARY_TEXT
    assert results[2]["name"] == TEXT_FALLBACK


@pytest.mark.asyncio
async def test_autocomplete_returns_empty_for_blank_query() -> None:
    extractor = GooglePlacesAutocompleteExtractor(api_key=API_KEY, api_url=API_URL)

    result = await extractor.autocomplete(query="  ")

    assert result == []


@pytest.mark.asyncio
async def test_autocomplete_success_limits_results(monkeypatch: pytest.MonkeyPatch) -> None:
    extractor = GooglePlacesAutocompleteExtractor(api_key=API_KEY, api_url=API_URL)
    response = DummyResponse(
        payload={
            "suggestions": [
                {
                    "placePrediction": {
                        "placeId": PLACE_ID,
                        "structuredFormat": {
                            "mainText": {"text": MAIN_TEXT},
                            "secondaryText": {"text": SECONDARY_TEXT},
                        },
                    }
                }
            ]
        }
    )

    monkeypatch.setattr(
        "local_pulse.integrations.google_places.autocomplete.async_http_client",
        lambda timeout: DummyAsyncClient(DummyClient(response)),
    )

    results = await extractor.autocomplete(query=QUERY, max_results=MAX_RESULTS)

    assert len(results) == MAX_RESULTS
    assert results[0]["address"] == SECONDARY_TEXT


@pytest.mark.asyncio
async def test_autocomplete_validation_error_raises_api_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    extractor = GooglePlacesAutocompleteExtractor(api_key=API_KEY, api_url=API_URL)
    response = DummyResponse(payload={"suggestions": "bad"})

    monkeypatch.setattr(
        "local_pulse.integrations.google_places.autocomplete.async_http_client",
        lambda timeout: DummyAsyncClient(DummyClient(response)),
    )

    with pytest.raises(APIRequestError, match="schema"):
        await extractor.autocomplete(query=QUERY)


@pytest.mark.asyncio
async def test_autocomplete_raises_api_error_on_exception(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    extractor = GooglePlacesAutocompleteExtractor(api_key=API_KEY, api_url=API_URL)

    def _raise(*, timeout: float | None = None) -> None:
        _ = timeout
        raise RuntimeError("boom")

    monkeypatch.setattr(
        "local_pulse.integrations.google_places.autocomplete.async_http_client",
        _raise,
    )

    with pytest.raises(APIRequestError, match="failed unexpectedly"):
        await extractor.autocomplete(query=QUERY)
