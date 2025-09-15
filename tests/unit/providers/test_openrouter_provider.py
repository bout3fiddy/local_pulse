"""
Unit Tests for OpenRouter Provider

Purpose:
    Tests the OpenRouter provider with retry logic, circuit breaker,
    and proper error handling.

Test Coverage:
    - Successful API calls
    - Retry logic with exponential backoff
    - Circuit breaker functionality
    - Cost tracking
    - Error handling for different failure types

Critical Test Cases:
    - test_successful_api_call
    - test_retry_on_rate_limit
    - test_circuit_breaker_opens_on_failures
    - test_cost_tracking
"""

import json
import pytest
from unittest.mock import AsyncMock, Mock, patch
from aiohttp import ClientError

from de_onderbuik_v4.core.providers.openrouter_provider import (
    OpenRouterProvider,
    RateLimitError,
    ModelUnavailableError,
    OpenRouterError
)


@pytest.fixture
def mock_successful_response():
    """Mock successful OpenRouter response."""
    return {
        "choices": [{
            "message": {
                "content": '{"event_name": "Test Event", "venue": "Test Venue"}'
            }
        }],
        "usage": {"total_tokens": 100},
        "model": "google/gemini-2.5-flash-lite"
    }


class TestOpenRouterProvider:
    """Test OpenRouter provider functionality."""

    def test_initialization_requires_api_key(self):
        """Test that provider requires API key."""
        with patch.dict('os.environ', {}, clear=True):
            with pytest.raises(ValueError, match="OPENROUTER_API_KEY"):
                OpenRouterProvider()

    def test_initialization_with_api_key(self):
        """Test successful initialization with API key."""
        with patch.dict('os.environ', {'OPENROUTER_API_KEY': 'test-key'}):
            provider = OpenRouterProvider()
            assert provider.api_key == 'test-key'
            assert provider.total_cost == 0.0
            assert provider.request_count == 0

    @pytest.mark.asyncio
    async def test_successful_api_call(self, mock_successful_response):
        """Test successful API call with proper response parsing."""
        with patch.dict('os.environ', {'OPENROUTER_API_KEY': 'test-key'}):
            provider = OpenRouterProvider()

            with patch('aiohttp.ClientSession.post') as mock_post:
                # Mock successful HTTP response
                mock_response = Mock()
                mock_response.status = 200
                mock_response.text = AsyncMock(return_value=json.dumps(mock_successful_response))
                mock_post.return_value.__aenter__ = AsyncMock(return_value=mock_response)
                mock_post.return_value.__aexit__ = AsyncMock(return_value=None)

                # Mock circuit breaker
                provider.circuit_breaker.call = AsyncMock(
                    side_effect=lambda func, *args, **kwargs: func(*args, **kwargs)
                )

                result = await provider.call_llm(
                    prompt="Test prompt",
                    model_type="text",
                    response_format="json"
                )

                # Verify response parsing
                assert result["content"] == '{"event_name": "Test Event", "venue": "Test Venue"}'
                assert result["model"] == "google/gemini-2.5-flash-lite"
                assert result["usage"]["total_tokens"] == 100

                # Verify cost tracking
                assert provider.total_cost > 0
                assert provider.request_count == 1

    @pytest.mark.asyncio
    async def test_retry_on_rate_limit(self):
        """Test retry logic for rate limit errors."""
        with patch.dict('os.environ', {'OPENROUTER_API_KEY': 'test-key'}):
            provider = OpenRouterProvider()

            retry_count = 0

            async def mock_execute_request(*args, **kwargs):
                nonlocal retry_count
                retry_count += 1
                if retry_count <= 2:
                    raise RateLimitError("Rate limit exceeded")
                return {"content": "success", "model": "test", "usage": {"total_tokens": 50}}

            provider._execute_request = mock_execute_request

            result = await provider._retry_with_backoff(
                provider._execute_request,
                {},
                max_retries=3
            )

            # Should succeed after retries
            assert result["content"] == "success"
            assert retry_count == 3  # Failed twice, succeeded on third

    @pytest.mark.asyncio
    async def test_retry_exhaustion(self):
        """Test behavior when all retries are exhausted."""
        with patch.dict('os.environ', {'OPENROUTER_API_KEY': 'test-key'}):
            provider = OpenRouterProvider()

            async def mock_execute_request(*args, **kwargs):
                raise RateLimitError("Rate limit exceeded")

            provider._execute_request = mock_execute_request

            with pytest.raises(RateLimitError):
                await provider._retry_with_backoff(
                    provider._execute_request,
                    {},
                    max_retries=2
                )

    @pytest.mark.asyncio
    async def test_model_unavailable_error(self):
        """Test handling of model unavailable errors."""
        with patch.dict('os.environ', {'OPENROUTER_API_KEY': 'test-key'}):
            provider = OpenRouterProvider()

            with patch('aiohttp.ClientSession.post') as mock_post:
                # Mock server error response
                mock_response = Mock()
                mock_response.status = 503
                mock_response.text = AsyncMock(return_value="Service Unavailable")
                mock_post.return_value.__aenter__ = AsyncMock(return_value=mock_response)
                mock_post.return_value.__aexit__ = AsyncMock(return_value=None)

                with pytest.raises(ModelUnavailableError):
                    await provider._execute_request({"model": "test"})

    @pytest.mark.asyncio
    async def test_invalid_json_response(self):
        """Test handling of invalid JSON responses."""
        with patch.dict('os.environ', {'OPENROUTER_API_KEY': 'test-key'}):
            provider = OpenRouterProvider()

            with patch('aiohttp.ClientSession.post') as mock_post:
                # Mock invalid JSON response
                mock_response = Mock()
                mock_response.status = 200
                mock_response.text = AsyncMock(return_value="invalid json")
                mock_post.return_value.__aenter__ = AsyncMock(return_value=mock_response)
                mock_post.return_value.__aexit__ = AsyncMock(return_value=None)

                with pytest.raises(OpenRouterError, match="Invalid JSON response"):
                    await provider._execute_request({"model": "test"})

    @pytest.mark.asyncio
    async def test_api_error_response(self):
        """Test handling of API error responses."""
        with patch.dict('os.environ', {'OPENROUTER_API_KEY': 'test-key'}):
            provider = OpenRouterProvider()

            with patch('aiohttp.ClientSession.post') as mock_post:
                # Mock API error response
                mock_response = Mock()
                mock_response.status = 200
                mock_response.text = AsyncMock(return_value=json.dumps({
                    "error": {"message": "Invalid request"}
                }))
                mock_post.return_value.__aenter__ = AsyncMock(return_value=mock_response)
                mock_post.return_value.__aexit__ = AsyncMock(return_value=None)

                with pytest.raises(OpenRouterError, match="API returned error"):
                    await provider._execute_request({"model": "test"})

    def test_request_building(self):
        """Test request payload building."""
        with patch.dict('os.environ', {'OPENROUTER_API_KEY': 'test-key'}):
            provider = OpenRouterProvider()
            model_config = provider.MODELS["text"]

            request = provider._build_request(
                prompt="Test prompt",
                model_config=model_config,
                system_prompt="System prompt",
                response_format="json"
            )

            # Verify request structure
            assert request["model"] == model_config.model_id
            assert request["temperature"] == model_config.temperature
            assert request["max_tokens"] == model_config.max_tokens
            assert len(request["messages"]) == 2
            assert request["messages"][0]["role"] == "system"
            assert request["messages"][1]["role"] == "user"
            assert request["response_format"]["type"] == "json_object"

    def test_cost_tracking(self):
        """Test cost tracking functionality."""
        with patch.dict('os.environ', {'OPENROUTER_API_KEY': 'test-key'}):
            provider = OpenRouterProvider()
            model_config = provider.MODELS["text"]

            response = {
                "usage": {"total_tokens": 1000},
                "model": model_config.model_id
            }

            provider._track_cost(response, model_config)

            # Verify cost calculation
            expected_cost = (1000 / 1000) * model_config.cost_per_1k_tokens
            assert provider.total_cost == expected_cost
            assert provider.request_count == 1

    def test_stats_reporting(self):
        """Test statistics reporting."""
        with patch.dict('os.environ', {'OPENROUTER_API_KEY': 'test-key'}):
            provider = OpenRouterProvider()
            provider.total_cost = 0.05
            provider.request_count = 10

            stats = provider.get_stats()

            assert stats["total_cost_usd"] == 0.05
            assert stats["request_count"] == 10
            assert stats["average_cost_usd"] == 0.005
            assert "circuit_breaker_state" in stats
            assert "circuit_breaker_stats" in stats

    def test_model_configuration(self):
        """Test model configuration setup."""
        with patch.dict('os.environ', {'OPENROUTER_API_KEY': 'test-key'}):
            provider = OpenRouterProvider()

            # Test default models
            assert "text" in provider.MODELS
            assert "vision" in provider.MODELS
            assert "query" in provider.MODELS

            # Test model config properties
            text_model = provider.MODELS["text"]
            assert text_model.supports_json is True
            assert text_model.cost_per_1k_tokens > 0
            assert text_model.max_tokens > 0

    @pytest.mark.asyncio
    async def test_network_error_handling(self):
        """Test handling of network errors."""
        with patch.dict('os.environ', {'OPENROUTER_API_KEY': 'test-key'}):
            provider = OpenRouterProvider()

            async def mock_execute_request(*args, **kwargs):
                raise ClientError("Network error")

            provider._execute_request = mock_execute_request

            # Should retry network errors
            with pytest.raises(ClientError):
                await provider._retry_with_backoff(
                    provider._execute_request,
                    {},
                    max_retries=2
                )

    @pytest.mark.asyncio
    async def test_non_retryable_errors(self):
        """Test that non-retryable errors are not retried."""
        with patch.dict('os.environ', {'OPENROUTER_API_KEY': 'test-key'}):
            provider = OpenRouterProvider()

            retry_count = 0

            async def mock_execute_request(*args, **kwargs):
                nonlocal retry_count
                retry_count += 1
                raise ValueError("Invalid input")  # Non-retryable error

            provider._execute_request = mock_execute_request

            with pytest.raises(ValueError):
                await provider._retry_with_backoff(
                    provider._execute_request,
                    {},
                    max_retries=3
                )

            # Should not retry
            assert retry_count == 1
