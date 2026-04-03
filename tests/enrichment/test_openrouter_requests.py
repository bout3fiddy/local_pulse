"""Tests for OpenRouter request error handling paths."""


from dataclasses import dataclass
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch
import json

import httpx
import pytest
import requests

from local_pulse.integrations.openrouter.client import OpenRouterAPIError, OpenRouterClient, ParsedResponse
from local_pulse.pipeline.metrics.cost_calculator_core import CostCalculationError
API_KEY = "openrouter-key"
MODEL_NAME = "openrouter-model"
QUERY = "Hello"
PROMPT = "Describe image"
BASE64_IMAGE = "image-data"
TEMPERATURE = 0.5
MAX_RETRIES = 1
RETRY_STATUS = 429
JSON_DOC = "doc"
JSON_POS = 0
VALID_PAYLOAD = {"choices": [{"message": {"content": "ok"}}], "usage": {}}
INPUT_TOKENS = 2
OUTPUT_TOKENS = 3
ACTUAL_COST_ZERO = 0.0
GENERATION_ID = "gen-1"
SIMILAR_RESPONSE = {"status": "ok"}


@dataclass
class DummyResponse:
    status_code: int
    text: str
    payload: dict[str, Any] | None = None
    json_exc: Exception | None = None

    def json(self) -> dict[str, Any]:
        if self.json_exc is not None:
            raise self.json_exc
        return self.payload or {}


class DummyAsyncClient:
    def __init__(self, responses: list[Any]) -> None:
        self._responses = responses
        self.post = AsyncMock(side_effect=self._responses)

    async def __aenter__(self) -> "DummyAsyncClient":
        return self

    async def __aexit__(
        self, exc_type: object | None, exc: BaseException | None, tb: object | None
    ) -> bool:
        return False


def _build_client() -> OpenRouterClient:
    return OpenRouterClient(
        api_key=API_KEY,
        model=MODEL_NAME,
        max_retries=MAX_RETRIES,
    )


@pytest.mark.asyncio
async def test_generate_text_async_returns_empty_for_blank_query() -> None:
    client = _build_client()

    result = await client.generate_text_async("   ")

    assert result == ""


def test_make_request_retries_on_retryable_status() -> None:
    client = _build_client()
    bad_response = DummyResponse(status_code=RETRY_STATUS, text="rate limit")
    good_response = DummyResponse(status_code=200, text="", payload=SIMILAR_RESPONSE)
    client._session.post = MagicMock(side_effect=[bad_response, good_response])
    client._sleep_with_backoff = MagicMock()

    result = client._make_request(QUERY, max_tokens=None, temperature=TEMPERATURE)

    assert result == SIMILAR_RESPONSE
    client._sleep_with_backoff.assert_called_once()


def test_make_request_retries_on_invalid_json() -> None:
    client = _build_client()
    json_error = json.JSONDecodeError("bad", JSON_DOC, JSON_POS)
    bad_response = DummyResponse(status_code=200, text="", json_exc=json_error)
    good_response = DummyResponse(status_code=200, text="", payload=SIMILAR_RESPONSE)
    client._session.post = MagicMock(side_effect=[bad_response, good_response])
    client._sleep_with_backoff = MagicMock()

    result = client._make_request(QUERY, max_tokens=None, temperature=TEMPERATURE)

    assert result == SIMILAR_RESPONSE
    client._sleep_with_backoff.assert_called_once_with(0, "invalid_json")


def test_make_request_retries_on_timeout() -> None:
    client = _build_client()
    good_response = DummyResponse(status_code=200, text="", payload=SIMILAR_RESPONSE)
    client._session.post = MagicMock(
        side_effect=[requests.exceptions.Timeout("timeout"), good_response]
    )
    client._sleep_with_backoff = MagicMock()

    result = client._make_request(QUERY, max_tokens=None, temperature=TEMPERATURE)

    assert result == SIMILAR_RESPONSE
    client._sleep_with_backoff.assert_called_once_with(0, "timeout")


def test_make_request_raises_on_request_exception() -> None:
    client = OpenRouterClient(
        api_key=API_KEY,
        model=MODEL_NAME,
        max_retries=0,
    )
    client._session.post = MagicMock(side_effect=requests.exceptions.RequestException("boom"))

    with pytest.raises(OpenRouterAPIError, match="request failed"):
        client._make_request(QUERY, max_tokens=None, temperature=TEMPERATURE)


def test_make_multimodal_request_retries_on_status() -> None:
    client = _build_client()
    bad_response = DummyResponse(status_code=RETRY_STATUS, text="retry")
    good_response = DummyResponse(status_code=200, text="", payload=SIMILAR_RESPONSE)
    client._session.post = MagicMock(side_effect=[bad_response, good_response])
    client._sleep_with_backoff = MagicMock()

    result = client._make_multimodal_request(PROMPT, BASE64_IMAGE, None, TEMPERATURE)

    assert result == SIMILAR_RESPONSE
    client._sleep_with_backoff.assert_called_once()


def test_make_multimodal_request_retries_on_invalid_json() -> None:
    client = _build_client()
    json_error = json.JSONDecodeError("bad", JSON_DOC, JSON_POS)
    bad_response = DummyResponse(status_code=200, text="", json_exc=json_error)
    good_response = DummyResponse(status_code=200, text="", payload=SIMILAR_RESPONSE)
    client._session.post = MagicMock(side_effect=[bad_response, good_response])
    client._sleep_with_backoff = MagicMock()

    result = client._make_multimodal_request(PROMPT, BASE64_IMAGE, None, TEMPERATURE)

    assert result == SIMILAR_RESPONSE
    client._sleep_with_backoff.assert_called_once_with(0, "invalid_json")


def test_make_multimodal_request_retries_on_timeout() -> None:
    client = _build_client()
    good_response = DummyResponse(status_code=200, text="", payload=SIMILAR_RESPONSE)
    client._session.post = MagicMock(
        side_effect=[requests.exceptions.Timeout("timeout"), good_response]
    )
    client._sleep_with_backoff = MagicMock()

    result = client._make_multimodal_request(PROMPT, BASE64_IMAGE, None, TEMPERATURE)

    assert result == SIMILAR_RESPONSE
    client._sleep_with_backoff.assert_called_once_with(0, "timeout")


def test_make_multimodal_request_raises_on_request_exception() -> None:
    client = OpenRouterClient(api_key=API_KEY, model=MODEL_NAME, max_retries=0)
    client._session.post = MagicMock(side_effect=requests.exceptions.RequestException("boom"))

    with pytest.raises(OpenRouterAPIError, match="request failed"):
        client._make_multimodal_request(PROMPT, BASE64_IMAGE, None, TEMPERATURE)


@pytest.mark.asyncio
async def test_make_request_async_retries_on_status() -> None:
    client = _build_client()
    bad_response = DummyResponse(status_code=RETRY_STATUS, text="retry")
    good_response = DummyResponse(status_code=200, text="", payload=SIMILAR_RESPONSE)
    client._sleep_with_backoff_async = AsyncMock()

    async_client = DummyAsyncClient([bad_response, good_response])
    with patch("local_pulse.integrations.openrouter.client.httpx.AsyncClient", return_value=async_client):
        result = await client._make_request_async(QUERY, max_tokens=None, temperature=TEMPERATURE)

    assert result == SIMILAR_RESPONSE
    client._sleep_with_backoff_async.assert_awaited_once()


@pytest.mark.asyncio
async def test_make_request_async_retries_on_invalid_json() -> None:
    client = _build_client()
    bad_response = DummyResponse(status_code=200, text="", json_exc=ValueError("bad"))
    good_response = DummyResponse(status_code=200, text="", payload=SIMILAR_RESPONSE)
    client._sleep_with_backoff_async = AsyncMock()

    async_client = DummyAsyncClient([bad_response, good_response])
    with patch("local_pulse.integrations.openrouter.client.httpx.AsyncClient", return_value=async_client):
        result = await client._make_request_async(QUERY, max_tokens=None, temperature=TEMPERATURE)

    assert result == SIMILAR_RESPONSE
    client._sleep_with_backoff_async.assert_awaited_once_with(0, "invalid_json")


@pytest.mark.asyncio
async def test_make_request_async_retries_on_timeout() -> None:
    client = _build_client()
    good_response = DummyResponse(status_code=200, text="", payload=SIMILAR_RESPONSE)
    client._sleep_with_backoff_async = AsyncMock()

    async_client = DummyAsyncClient([httpx.TimeoutException("timeout"), good_response])
    with patch("local_pulse.integrations.openrouter.client.httpx.AsyncClient", return_value=async_client):
        result = await client._make_request_async(QUERY, max_tokens=None, temperature=TEMPERATURE)

    assert result == SIMILAR_RESPONSE
    client._sleep_with_backoff_async.assert_awaited_once_with(0, "timeout")


@pytest.mark.asyncio
async def test_make_request_async_raises_on_request_error() -> None:
    client = OpenRouterClient(api_key=API_KEY, model=MODEL_NAME, max_retries=0)
    async_client = DummyAsyncClient([httpx.RequestError("boom")])

    with patch("local_pulse.integrations.openrouter.client.httpx.AsyncClient", return_value=async_client):
        with pytest.raises(OpenRouterAPIError, match="request failed"):
            await client._make_request_async(QUERY, max_tokens=None, temperature=TEMPERATURE)


def test_track_cost_raises_on_cost_calculation_error() -> None:
    client = _build_client()
    client.cost_tracker = MagicMock()
    client.cost_tracker.calculate_openrouter_cost.side_effect = CostCalculationError("cost")

    parsed = ParsedResponse(
        content="text",
        input_tokens=INPUT_TOKENS,
        output_tokens=OUTPUT_TOKENS,
        actual_cost=ACTUAL_COST_ZERO,
        generation_id=GENERATION_ID,
    )

    with pytest.raises(CostCalculationError):
        client._track_cost_common(
            parsed, None, TEMPERATURE, None, None, None,
            operation="generate_text", images=0,
        )


def test_track_multimodal_cost_raises_on_cost_calculation_error() -> None:
    client = _build_client()
    client.cost_tracker = MagicMock()
    client.cost_tracker.calculate_openrouter_cost.side_effect = CostCalculationError("cost")

    parsed = ParsedResponse(
        content="text",
        input_tokens=INPUT_TOKENS,
        output_tokens=OUTPUT_TOKENS,
        actual_cost=ACTUAL_COST_ZERO,
        generation_id=GENERATION_ID,
    )

    with pytest.raises(CostCalculationError):
        client._track_cost_common(
            parsed, None, TEMPERATURE, None, None, None,
            operation="multimodal_vision", images=1,
        )
