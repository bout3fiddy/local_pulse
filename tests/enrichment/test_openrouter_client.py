"""
Test Suite for OpenRouterClient Components.

Tests the refactored OpenRouterClient components:
- ResponseParser: Parses API responses (SRP)
- RequestBuilder: Builds HTTP requests (SRP)
- OpenRouterClient: Orchestrates API calls

Example Usage:
    uv run pytest tests/test_openrouter_client.py -v
"""

import json
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import requests

from local_pulse.integrations.openrouter.client import (
    OpenRouterAPIError,
    OpenRouterClient,
    OpenRouterConfigurationError,
    ParsedResponse,
    RequestBuilder,
    ResponseParser,
)

ASYNC_CONTENT = "Async response"
ASYNC_QUERY = "Async prompt"


class TestResponseParser:
    """Tests for ResponseParser class."""

    def test_parse_valid_response(self) -> None:
        """Valid API response should be parsed correctly."""
        parser = ResponseParser()
        response_data = {
            "id": "gen-abc123",
            "choices": [{"message": {"content": "Hello, world!"}}],
            "usage": {
                "prompt_tokens": 10,
                "completion_tokens": 5,
                "total_cost": 0.0001,
            },
        }

        result = parser.parse(response_data)

        assert result.content == "Hello, world!"
        assert result.input_tokens == 10
        assert result.output_tokens == 5
        assert result.actual_cost == 0.0001
        assert result.generation_id == "gen-abc123"

    def test_parse_strips_whitespace(self) -> None:
        """Content whitespace should be stripped."""
        parser = ResponseParser()
        response_data = {
            "choices": [{"message": {"content": "  trimmed  \n"}}],
            "usage": {},
        }

        result = parser.parse(response_data)

        assert result.content == "trimmed"

    def test_parse_empty_choices_raises(self) -> None:
        """Empty choices array should raise error."""
        parser = ResponseParser()
        response_data = {"choices": [], "usage": {}}

        with pytest.raises(OpenRouterAPIError, match="No choices found"):
            parser.parse(response_data)

    def test_parse_missing_choices_raises(self) -> None:
        """Missing choices key should raise error."""
        parser = ResponseParser()
        response_data = {"usage": {}}

        with pytest.raises(OpenRouterAPIError, match="Invalid response format"):
            parser.parse(response_data)

    def test_parse_raises_on_empty_content_by_default(self) -> None:
        """Empty content should fail explicitly unless allow_empty_content is enabled."""
        parser = ResponseParser()
        response_data = {
            "choices": [{"message": {"content": ""}}],
            "usage": {},
        }

        with pytest.raises(OpenRouterAPIError, match="Empty content received"):
            parser.parse(response_data)

    def test_parse_allows_empty_content_when_enabled(self) -> None:
        """Parser can optionally allow empty content for controlled callers."""
        parser = ResponseParser(allow_empty_content=True)
        response_data = {
            "choices": [{"message": {"content": ""}}],
            "usage": {},
        }

        result = parser.parse(response_data)

        assert result.content == ""

    def test_parse_handles_missing_usage(self) -> None:
        """Missing usage data should default to zeros."""
        parser = ResponseParser()
        response_data = {
            "choices": [{"message": {"content": "test"}}],
        }

        result = parser.parse(response_data)

        assert result.input_tokens == 0
        assert result.output_tokens == 0
        assert result.actual_cost == 0.0

    def test_parse_handles_missing_id(self) -> None:
        """Missing generation ID should default to 'unknown'."""
        parser = ResponseParser()
        response_data = {
            "choices": [{"message": {"content": "test"}}],
            "usage": {},
        }

        result = parser.parse(response_data)

        assert result.generation_id == "unknown"

    def test_parse_invalid_structure_raises(self) -> None:
        """Invalid response structure should raise error."""
        parser = ResponseParser()
        response_data = {"invalid": "structure"}

        with pytest.raises(OpenRouterAPIError, match="Invalid response format"):
            parser.parse(response_data)


class TestRequestBuilder:
    """Tests for RequestBuilder class."""

    def test_build_headers(self) -> None:
        """Headers should include authorization and content type."""
        builder = RequestBuilder(api_key="test-api-key")

        headers = builder.build_headers()

        assert headers["Authorization"] == "Bearer test-api-key"
        assert headers["Content-Type"] == "application/json"
        assert "HTTP-Referer" in headers
        assert "X-Title" in headers

    def test_build_payload_basic(self) -> None:
        """Basic payload should include required fields."""
        builder = RequestBuilder(api_key="test-key")

        payload = builder.build_payload(
            query="Test query",
            model="test-model",
            max_tokens=100,
            temperature=0.7,
        )

        assert payload["model"] == "test-model"
        assert payload["messages"] == [{"role": "user", "content": "Test query"}]
        assert payload["temperature"] == 0.7
        assert payload["max_tokens"] == 100
        assert payload["stream"] is False

    def test_build_payload_no_max_tokens(self) -> None:
        """max_tokens=None should omit the field."""
        builder = RequestBuilder(api_key="test-key")

        payload = builder.build_payload(
            query="Test",
            model="test-model",
            max_tokens=None,
            temperature=0.5,
        )

        assert "max_tokens" not in payload

    def test_build_payload_includes_usage(self) -> None:
        """Payload should request usage data."""
        builder = RequestBuilder(api_key="test-key")

        payload = builder.build_payload(
            query="Test",
            model="test-model",
            max_tokens=None,
            temperature=0.7,
        )

        assert payload["usage"] == {"include": True}


class TestParsedResponse:
    """Tests for ParsedResponse dataclass."""

    def test_dataclass_fields(self) -> None:
        """All fields should be accessible."""
        response = ParsedResponse(
            content="test content",
            input_tokens=100,
            output_tokens=50,
            actual_cost=0.001,
            generation_id="gen-123",
        )

        assert response.content == "test content"
        assert response.input_tokens == 100
        assert response.output_tokens == 50
        assert response.actual_cost == 0.001
        assert response.generation_id == "gen-123"


class TestOpenRouterClientInitialization:
    """Tests for OpenRouterClient initialization."""

    def test_init_with_explicit_params(self) -> None:
        """Explicit parameters should be used."""
        client = OpenRouterClient(
            api_key="explicit-key",
            model="explicit-model",
            timeout=60.0,
        )

        assert client.api_key == "explicit-key"
        assert client.model == "explicit-model"
        assert client.timeout == 60.0

    def test_init_missing_api_key_raises(self) -> None:
        """Missing API key should raise configuration error."""
        with patch.dict("os.environ", {}, clear=True):
            with pytest.raises(OpenRouterConfigurationError, match="API key is required"):
                OpenRouterClient(api_key=None, model="test-model")

    def test_init_missing_model_raises(self) -> None:
        """Empty model should raise configuration error."""
        with patch.dict("os.environ", {}, clear=True):
            with pytest.raises(OpenRouterConfigurationError, match="Model name is required"):
                OpenRouterClient(api_key="test-key", model="")

    def test_init_uses_env_defaults(self) -> None:
        """Environment variables should be used as defaults."""
        with patch.dict(
            "os.environ",
            {"OPENROUTER_API_KEY": "env-key", "TEXT_MODEL": "env-model"},
        ):
            client = OpenRouterClient()

            assert client.api_key == "env-key"
            assert client.model == "env-model"

    def test_init_uses_settings_default_model(self) -> None:
        """Defaults should come from shared settings when env is empty."""
        from local_pulse.shared.settings import DEFAULT_TEXT_MODEL

        with patch.dict("os.environ", {}, clear=True):
            client = OpenRouterClient(api_key="test-key")

        assert client.model == DEFAULT_TEXT_MODEL

    def test_init_explicit_overrides_env(self) -> None:
        """Explicit params should override environment variables."""
        with patch.dict(
            "os.environ",
            {"OPENROUTER_API_KEY": "env-key", "TEXT_MODEL": "env-model"},
        ):
            client = OpenRouterClient(api_key="explicit-key", model="explicit-model")

            assert client.api_key == "explicit-key"
            assert client.model == "explicit-model"


class TestOpenRouterClientGenerateText:
    """Tests for OpenRouterClient.generate_text method."""

    @pytest.fixture
    def client(self) -> OpenRouterClient:
        """Create client with test credentials."""
        return OpenRouterClient(
            api_key="test-key",
            model="test-model",
            max_retries=0,
            retry_backoff_base_seconds=0,
        )

    def test_generate_text_success(self, client: OpenRouterClient) -> None:
        """Successful API call should return content."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "id": "gen-123",
            "choices": [{"message": {"content": "Generated text"}}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_cost": 0.0001},
        }

        with patch.object(client._session, "post", return_value=mock_response):
            with patch.object(client, "_track_cost"):
                result = client.generate_text("Test prompt")

        assert result == "Generated text"

    def test_generate_text_empty_query(self, client: OpenRouterClient) -> None:
        """Empty query should return empty string."""
        result = client.generate_text("")

        assert result == ""

    def test_generate_text_whitespace_query(self, client: OpenRouterClient) -> None:
        """Whitespace-only query should return empty string."""
        result = client.generate_text("   ")

        assert result == ""

    def test_generate_text_api_error(self, client: OpenRouterClient) -> None:
        """API error should raise OpenRouterAPIError."""
        mock_response = MagicMock()
        mock_response.status_code = 500
        mock_response.text = "Internal Server Error"

        with patch.object(client._session, "post", return_value=mock_response):
            with pytest.raises(OpenRouterAPIError, match="API request failed"):
                client.generate_text("Test prompt")

    def test_generate_text_timeout(self, client: OpenRouterClient) -> None:
        """Timeout should raise OpenRouterAPIError."""
        with patch.object(client._session, "post", side_effect=requests.exceptions.Timeout()):
            with pytest.raises(OpenRouterAPIError, match="timeout"):
                client.generate_text("Test prompt")

    def test_generate_text_connection_error(self, client: OpenRouterClient) -> None:
        """Connection error should raise OpenRouterAPIError."""
        with patch.object(
            client._session,
            "post",
            side_effect=requests.exceptions.ConnectionError("Connection refused"),
        ):
            with pytest.raises(OpenRouterAPIError, match="API request failed"):
                client.generate_text("Test prompt")

    def test_generate_text_json_decode_error(self, client: OpenRouterClient) -> None:
        """Invalid JSON response should raise OpenRouterAPIError."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.side_effect = json.JSONDecodeError("Invalid", "", 0)

        with patch.object(client._session, "post", return_value=mock_response):
            with pytest.raises(OpenRouterAPIError, match="Invalid JSON response"):
                client.generate_text("Test prompt")

    def test_generate_text_passes_parameters(self, client: OpenRouterClient) -> None:
        """Parameters should be passed to request builder."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "choices": [{"message": {"content": "test"}}],
            "usage": {},
        }

        with patch.object(client._session, "post", return_value=mock_response) as mock_post:
            with patch.object(client, "_track_cost"):
                client.generate_text(
                    "Test prompt",
                    max_tokens=500,
                    temperature=0.5,
                )

        call_kwargs = mock_post.call_args
        payload = call_kwargs.kwargs["json"]
        assert payload["max_tokens"] == 500
        assert payload["temperature"] == 0.5

    def test_generate_text_retries_on_server_error(self) -> None:
        """Retryable HTTP errors should trigger a retry and succeed if next attempt works."""
        client = OpenRouterClient(
            api_key="test-key",
            model="test-model",
            max_retries=1,
            retry_backoff_base_seconds=0,
        )
        mock_response_fail = MagicMock()
        mock_response_fail.status_code = 500
        mock_response_fail.text = "Internal Server Error"
        mock_response_ok = MagicMock()
        mock_response_ok.status_code = 200
        mock_response_ok.json.return_value = {
            "choices": [{"message": {"content": "Recovered"}}],
            "usage": {},
        }

        with patch.object(
            client._session, "post", side_effect=[mock_response_fail, mock_response_ok]
        ) as mock_post:
            with patch.object(client, "_track_cost"):
                result = client.generate_text("Test prompt")

        assert result == "Recovered"
        assert mock_post.call_count == 2


class TestOpenRouterClientCostTracking:
    """Tests for cost tracking integration."""

    @pytest.fixture
    def client(self) -> OpenRouterClient:
        """Create client with mocked cost tracker."""
        mock_tracker = MagicMock()
        mock_tracker.calculate_openrouter_cost.return_value = 0.001
        return OpenRouterClient(
            api_key="test-key",
            model="test-model",
            cost_tracker=mock_tracker,
            max_retries=0,
            retry_backoff_base_seconds=0,
        )

    def test_cost_tracker_called_on_success(self, client: OpenRouterClient) -> None:
        """Cost tracker should be called on successful generation."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "id": "gen-123",
            "choices": [{"message": {"content": "test"}}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_cost": 0.0001},
        }

        with patch.object(client._session, "post", return_value=mock_response):
            client.generate_text("Test prompt", poster_id="poster-123")

        client._cost_tracker.track_api_call.assert_called_once()
        call_kwargs = client._cost_tracker.track_api_call.call_args.kwargs
        assert call_kwargs["poster_id"] == "poster-123"
        assert call_kwargs["success"] is True

    def test_uses_actual_cost_from_api(self, client: OpenRouterClient) -> None:
        """Actual cost from API response should be used when available."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "choices": [{"message": {"content": "test"}}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_cost": 0.005},
        }

        with patch.object(client._session, "post", return_value=mock_response):
            client.generate_text("Test prompt")

        call_kwargs = client._cost_tracker.track_api_call.call_args.kwargs
        assert call_kwargs["cost"] == 0.005


class TestRequestBuilderMultimodal:
    """Tests for RequestBuilder multimodal methods."""

    def test_build_multimodal_payload_basic(self) -> None:
        """Multimodal payload should include image and text content."""
        builder = RequestBuilder(api_key="test-key")

        payload = builder.build_multimodal_payload(
            prompt="Describe this image",
            base64_image="dGVzdGltYWdl",
            model="test-model",
            max_tokens=100,
            temperature=0.7,
        )

        assert payload["model"] == "test-model"
        assert payload["temperature"] == 0.7
        assert payload["max_tokens"] == 100
        assert payload["stream"] is False

        # Check message structure
        messages = payload["messages"]
        assert len(messages) == 1
        content = messages[0]["content"]
        assert len(content) == 2
        assert content[0]["type"] == "text"
        assert content[0]["text"] == "Describe this image"
        assert content[1]["type"] == "image_url"
        assert "base64,dGVzdGltYWdl" in content[1]["image_url"]["url"]

    def test_build_multimodal_payload_no_max_tokens(self) -> None:
        """max_tokens=None should omit the field."""
        builder = RequestBuilder(api_key="test-key")

        payload = builder.build_multimodal_payload(
            prompt="Test",
            base64_image="dGVzdA==",
            model="test-model",
            max_tokens=None,
            temperature=0.5,
        )

        assert "max_tokens" not in payload


class TestOpenRouterClientMultimodal:
    """Tests for OpenRouterClient.generate_multimodal method."""

    @pytest.fixture
    def client(self) -> OpenRouterClient:
        """Create client with mocked cost tracker."""
        mock_tracker = MagicMock()
        mock_tracker.calculate_openrouter_cost.return_value = 0.001
        return OpenRouterClient(
            api_key="test-key",
            model="test-model",
            cost_tracker=mock_tracker,
            max_retries=0,
            retry_backoff_base_seconds=0,
        )

    def test_generate_multimodal_success(self, client: OpenRouterClient) -> None:
        """Successful multimodal API call should return content."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "id": "gen-123",
            "choices": [{"message": {"content": "Image shows a cat"}}],
            "usage": {"prompt_tokens": 100, "completion_tokens": 10, "total_cost": 0.001},
        }

        with patch.object(client._session, "post", return_value=mock_response):
            result = client.generate_multimodal(
                prompt="Describe this image",
                base64_image="dGVzdGltYWdl",
            )

        assert result == "Image shows a cat"

    def test_generate_multimodal_empty_prompt(self, client: OpenRouterClient) -> None:
        """Empty prompt should return empty string."""
        result = client.generate_multimodal(prompt="", base64_image="dGVzdA==")
        assert result == ""

    def test_generate_multimodal_empty_image_raises(self, client: OpenRouterClient) -> None:
        """Empty base64_image should raise error."""
        from local_pulse.integrations.openrouter.client import OpenRouterAPIError

        with pytest.raises(OpenRouterAPIError, match="base64_image is required"):
            client.generate_multimodal(prompt="Describe", base64_image="")

    def test_generate_multimodal_api_error(self, client: OpenRouterClient) -> None:
        """API error should raise OpenRouterAPIError."""
        mock_response = MagicMock()
        mock_response.status_code = 500
        mock_response.text = "Internal Server Error"

        with patch.object(client._session, "post", return_value=mock_response):
            with pytest.raises(OpenRouterAPIError, match="Multimodal API request failed"):
                client.generate_multimodal(
                    prompt="Describe",
                    base64_image="dGVzdA==",
                )

    def test_generate_multimodal_timeout(self, client: OpenRouterClient) -> None:
        """Timeout should raise OpenRouterAPIError."""
        with patch.object(client._session, "post", side_effect=requests.exceptions.Timeout()):
            with pytest.raises(OpenRouterAPIError, match="timeout"):
                client.generate_multimodal(
                    prompt="Describe",
                    base64_image="dGVzdA==",
                )

    def test_generate_multimodal_tracks_cost_with_image(self, client: OpenRouterClient) -> None:
        """Cost tracking should include image count."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "id": "gen-123",
            "choices": [{"message": {"content": "test"}}],
            "usage": {"prompt_tokens": 100, "completion_tokens": 10, "total_cost": 0.002},
        }

        with patch.object(client._session, "post", return_value=mock_response):
            client.generate_multimodal(
                prompt="Describe",
                base64_image="dGVzdA==",
                poster_id="poster-123",
            )

        client._cost_tracker.track_api_call.assert_called_once()
        call_kwargs = client._cost_tracker.track_api_call.call_args.kwargs
        assert call_kwargs["metadata"]["images"] == 1
        assert call_kwargs["metadata"]["operation"] == "multimodal_vision"
        assert call_kwargs["poster_id"] == "poster-123"

    def test_generate_multimodal_passes_parameters(self, client: OpenRouterClient) -> None:
        """Parameters should be passed to request builder."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "choices": [{"message": {"content": "test"}}],
            "usage": {},
        }

        with patch.object(client._session, "post", return_value=mock_response) as mock_post:
            client.generate_multimodal(
                prompt="Describe this",
                base64_image="dGVzdGltYWdl",
                max_tokens=500,
                temperature=0.3,
            )

        call_kwargs = mock_post.call_args
        payload = call_kwargs.kwargs["json"]
        assert payload["max_tokens"] == 500
        assert payload["temperature"] == 0.3
        # Verify multimodal content structure
        content = payload["messages"][0]["content"]
        assert content[0]["text"] == "Describe this"
        assert "dGVzdGltYWdl" in content[1]["image_url"]["url"]


class TestOpenRouterClientBackoff:
    """Tests for exponential backoff with jitter calculation."""

    def test_backoff_jitter_is_proportional_to_backoff(self) -> None:
        """Jitter should be proportional to backoff, not capped at a fixed value.

        This test verifies the fix for a bug where jitter was incorrectly capped
        at JITTER_MAX_FRACTION (0.25s) regardless of backoff duration. The correct
        behavior is jitter = backoff * JITTER_MAX_FRACTION (25% of backoff).
        """
        from local_pulse.integrations.openrouter.client import JITTER_MAX_FRACTION

        client = OpenRouterClient(
            api_key="test-key",
            model="test-model",
            retry_backoff_base_seconds=1.0,
            retry_backoff_max_seconds=16.0,
        )

        # Test attempt 3: backoff = min(1.0 * 2^3, 16.0) = 8.0 seconds
        # With the fix: jitter should be up to 8.0 * 0.25 = 2.0 seconds
        # Bug behavior: jitter was capped at min(0.25, 8.0) = 0.25 seconds
        samples = [client._compute_backoff_seconds(3) for _ in range(100)]

        base_backoff = 8.0  # 1.0 * 2^3
        max_jitter = base_backoff * JITTER_MAX_FRACTION  # 2.0 seconds

        # All samples should be between base_backoff and base_backoff + max_jitter
        for sample in samples:
            assert base_backoff <= sample <= base_backoff + max_jitter

        # At least one sample should exceed base_backoff + 0.25 (old buggy cap)
        # This verifies jitter can be larger than the previous fixed cap
        assert any(s > base_backoff + 0.25 for s in samples)

    def test_backoff_zero_attempt_has_proportional_jitter(self) -> None:
        """Even small backoffs should have proportional jitter."""
        from local_pulse.integrations.openrouter.client import JITTER_MAX_FRACTION

        client = OpenRouterClient(
            api_key="test-key",
            model="test-model",
            retry_backoff_base_seconds=0.5,
            retry_backoff_max_seconds=4.0,
        )

        # Attempt 0: backoff = 0.5 seconds, jitter up to 0.125 seconds
        samples = [client._compute_backoff_seconds(0) for _ in range(50)]

        base_backoff = 0.5
        max_jitter = base_backoff * JITTER_MAX_FRACTION  # 0.125 seconds

        for sample in samples:
            assert base_backoff <= sample <= base_backoff + max_jitter

    def test_backoff_zero_base_returns_zero(self) -> None:
        """Zero base backoff should return zero (no jitter added)."""
        client = OpenRouterClient(
            api_key="test-key",
            model="test-model",
            retry_backoff_base_seconds=0.0,
            retry_backoff_max_seconds=4.0,
        )

        result = client._compute_backoff_seconds(0)
        assert result == 0.0

    def test_backoff_respects_max_seconds(self) -> None:
        """Backoff should not exceed max_seconds plus proportional jitter."""
        from local_pulse.integrations.openrouter.client import JITTER_MAX_FRACTION

        client = OpenRouterClient(
            api_key="test-key",
            model="test-model",
            retry_backoff_base_seconds=1.0,
            retry_backoff_max_seconds=4.0,
        )

        # Attempt 10: exponential would be 1024s, but capped at 4s
        samples = [client._compute_backoff_seconds(10) for _ in range(50)]

        max_backoff = 4.0
        max_jitter = max_backoff * JITTER_MAX_FRACTION  # 1.0 second

        for sample in samples:
            assert max_backoff <= sample <= max_backoff + max_jitter


class TestOpenRouterClientGenerateTextAsync:
    """Tests for OpenRouterClient.generate_text_async method."""

    @pytest.fixture
    def client(self) -> OpenRouterClient:
        return OpenRouterClient(
            api_key="test-key",
            model="test-model",
            max_retries=0,
            retry_backoff_base_seconds=0,
        )

    @pytest.mark.asyncio
    async def test_generate_text_async_empty_query(self, client: OpenRouterClient) -> None:
        result = await client.generate_text_async("")

        assert result == ""

    @pytest.mark.asyncio
    async def test_generate_text_async_success(self, client: OpenRouterClient) -> None:
        response_data = {
            "choices": [{"message": {"content": ASYNC_CONTENT}}],
            "usage": {},
        }

        with (
            patch.object(client, "_make_request_async", new=AsyncMock(return_value=response_data)),
            patch.object(client, "_track_cost"),
        ):
            result = await client.generate_text_async(ASYNC_QUERY)

        assert result == ASYNC_CONTENT
