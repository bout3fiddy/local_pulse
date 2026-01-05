"""Additional tests for Google Places extractor edge cases."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import httpx
import pytest

# Ensure package initialization avoids circular import during experimental module load.
import apps.enrichment.extractors  # noqa: F401
from apps.experimental.google_places_extractor import APIRequestError, GooglePlacesExtractor
from apps.shared.constants import GOOGLE_PLACES_API_MAX_RESULTS, HTTP_OK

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
