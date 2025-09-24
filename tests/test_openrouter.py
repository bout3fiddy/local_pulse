"""
Tests for OpenRouter API utility - Comprehensive test coverage

Purpose:
    Comprehensive test suite for the OpenRouter API client utility covering
    configuration, API communication, error handling, and response parsing.
    Tests both successful operations and various failure scenarios.

Test Coverage:
    - Configuration validation and error handling
    - API request construction and headers
    - Response parsing and content extraction
    - Network error handling and timeouts
    - Edge cases and malformed responses
    - Environment variable integration
    - Convenience function testing

Navigation Guide:
    1. Configuration tests: test_client_initialization_*
    2. API communication tests: test_generate_text_*
    3. Error handling tests: test_*_error scenarios
    4. Edge case tests: test_edge_cases_*
    5. Integration tests: test_convenience_function

Design Decisions:
    - Uses pytest fixtures for clean test setup
    - Mock external API calls to avoid dependencies
    - Test both sync code paths
    - Comprehensive error scenario coverage
    - Environment variable mocking for isolation
"""

import pytest
import os
from unittest.mock import patch, MagicMock
import requests

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from de_onderbuik.openrouter import (
    OpenRouterClient,
    OpenRouterError,
    OpenRouterConfigurationError,
    OpenRouterAPIError,
    generate_text
)


class TestOpenRouterClientInitialization:
    """Test client initialization and configuration validation."""
    
    def test_client_initialization_with_parameters(self):
        """Test successful client initialization with explicit parameters."""
        client = OpenRouterClient(
            api_key="test-api-key",
            model="test-model",
            timeout=15.0
        )
        
        assert client.api_key == "test-api-key"
        assert client.model == "test-model"
        assert client.timeout == 15.0
    
    @patch.dict(os.environ, {
        "OPENROUTER_API_KEY": "env-api-key",
        "MULTIMODAL_MODEL": "env-model"
    })
    def test_client_initialization_with_environment_variables(self):
        """Test client initialization using environment variables."""
        client = OpenRouterClient()
        
        assert client.api_key == "env-api-key"
        assert client.model == "env-model"
        assert client.timeout == 30.0  # Default timeout
    
    @patch.dict(os.environ, {}, clear=True)
    def test_client_initialization_missing_api_key(self):
        """Test client initialization fails without API key."""
        with pytest.raises(OpenRouterConfigurationError) as exc_info:
            OpenRouterClient(model="test-model")
        
        assert "OpenRouter API key is required" in str(exc_info.value)
    
    @patch.dict(os.environ, {}, clear=True)
    def test_client_initialization_missing_model(self):
        """Test client initialization fails without model name."""
        with pytest.raises(OpenRouterConfigurationError) as exc_info:
            OpenRouterClient(api_key="test-api-key")
        
        assert "Model name is required" in str(exc_info.value)
    
    @patch.dict(os.environ, {}, clear=True)
    def test_client_initialization_no_environment_variables(self):
        """Test client initialization fails without environment variables."""
        with pytest.raises(OpenRouterConfigurationError):
            OpenRouterClient()


class TestOpenRouterClientAPIRequests:
    """Test API request construction and execution."""
    
    @pytest.fixture
    def client(self):
        """Create test client instance."""
        return OpenRouterClient(
            api_key="test-api-key",
            model="test-model"
        )
    
    def test_build_request_headers(self, client):
        """Test request headers are built correctly."""
        headers = client._build_request_headers()
        
        expected_headers = {
            "Authorization": "Bearer test-api-key",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://github.com/local-pulse/local-pulse",
            "X-Title": "Local Pulse Event Analysis"
        }
        
        assert headers == expected_headers
    
    def test_build_request_payload(self, client):
        """Test request payload is built correctly."""
        payload = client._build_request_payload(
            query="Test query",
            max_tokens=1000,
            temperature=0.5
        )
        
        expected_payload = {
            "model": "test-model",
            "messages": [
                {
                    "role": "user",
                    "content": "Test query"
                }
            ],
            "max_tokens": 1000,
            "temperature": 0.5,
            "stream": False
        }
        
        assert payload == expected_payload
    
    def test_parse_response_success(self, client):
        """Test successful response parsing."""
        response_data = {
            "choices": [
                {
                    "message": {
                        "content": "Generated response text"
                    }
                }
            ]
        }
        
        result = client._parse_response(response_data)
        assert result == "Generated response text"
    
    def test_parse_response_with_whitespace(self, client):
        """Test response parsing strips whitespace."""
        response_data = {
            "choices": [
                {
                    "message": {
                        "content": "  \n  Generated response text  \n  "
                    }
                }
            ]
        }
        
        result = client._parse_response(response_data)
        assert result == "Generated response text"
    
    def test_parse_response_empty_content(self, client):
        """Test response parsing with empty content."""
        response_data = {
            "choices": [
                {
                    "message": {
                        "content": ""
                    }
                }
            ]
        }
        
        result = client._parse_response(response_data)
        assert result == ""
    
    def test_parse_response_no_choices(self, client):
        """Test response parsing fails with no choices."""
        response_data = {"choices": []}
        
        with pytest.raises(OpenRouterAPIError) as exc_info:
            client._parse_response(response_data)
        
        assert "No choices found in API response" in str(exc_info.value)
    
    def test_parse_response_malformed_structure(self, client):
        """Test response parsing fails with malformed response."""
        response_data = {"invalid": "structure"}
        
        with pytest.raises(OpenRouterAPIError) as exc_info:
            client._parse_response(response_data)
        
        assert "No choices found in API response" in str(exc_info.value)


class TestOpenRouterClientTextGeneration:
    """Test text generation functionality."""
    
    @pytest.fixture
    def client(self):
        """Create test client instance."""
        return OpenRouterClient(
            api_key="test-api-key",
            model="test-model"
        )
    
    @patch('requests.Session.post')
    def test_generate_text_success(self, mock_post, client):
        """Test successful text generation."""
        # Mock successful response
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "choices": [
                {
                    "message": {
                        "content": "Generated response"
                    }
                }
            ]
        }
        mock_post.return_value = mock_response
        
        result = client.generate_text("Test query")
        assert result == "Generated response"
    
    def test_generate_text_empty_query(self, client):
        """Test text generation with empty query."""
        result = client.generate_text("")
        assert result == ""
        
        result = client.generate_text("   ")
        assert result == ""
    
    @patch('requests.Session.post')
    def test_generate_text_api_error(self, mock_post, client):
        """Test text generation with API error response."""
        # Mock error response
        mock_response = MagicMock()
        mock_response.status_code = 400
        mock_response.text = "Bad request"
        mock_post.return_value = mock_response
        
        with pytest.raises(OpenRouterAPIError) as exc_info:
            client.generate_text("Test query")
        
        assert "API request failed with status 400" in str(exc_info.value)
    
    @patch('requests.Session.post')
    def test_generate_text_timeout_error(self, mock_post, client):
        """Test text generation with timeout error."""
        # Mock timeout
        mock_post.side_effect = requests.exceptions.Timeout("Request timeout")
        
        with pytest.raises(OpenRouterAPIError) as exc_info:
            client.generate_text("Test query")
        
        assert "API request timeout" in str(exc_info.value)
    
    @patch('requests.Session.post')
    def test_generate_text_client_error(self, mock_post, client):
        """Test text generation with client error."""
        # Mock client error
        mock_post.side_effect = requests.exceptions.RequestException("Connection failed")
        
        with pytest.raises(OpenRouterAPIError) as exc_info:
            client.generate_text("Test query")
        
        assert "API request failed" in str(exc_info.value)
    
    @patch('requests.Session.post')
    def test_generate_text_unexpected_error(self, mock_post, client):
        """Test text generation with unexpected error."""
        # Mock unexpected error
        mock_post.side_effect = Exception("Unexpected error")
        
        with pytest.raises(OpenRouterAPIError) as exc_info:
            client.generate_text("Test query")
        
        assert "Unexpected error generating text" in str(exc_info.value)


class TestConvenienceFunction:
    """Test convenience function for simple usage."""
    
    @patch.dict(os.environ, {
        "OPENROUTER_API_KEY": "test-api-key",
        "MULTIMODAL_MODEL": "test-model"
    })
    @patch('requests.Session.post')
    def test_convenience_function_success(self, mock_post):
        """Test convenience function works correctly."""
        # Mock successful response
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "choices": [
                {
                    "message": {
                        "content": "Convenience function response"
                    }
                }
            ]
        }
        mock_post.return_value = mock_response
        
        result = generate_text("Test query")
        assert result == "Convenience function response"
    
    @patch.dict(os.environ, {
        "OPENROUTER_API_KEY": "test-api-key",
        "MULTIMODAL_MODEL": "default-model"
    })
    @patch('requests.Session.post')
    def test_convenience_function_with_model_override(self, mock_post):
        """Test convenience function with model override."""
        # Mock successful response
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "choices": [
                {
                    "message": {
                        "content": "Override model response"
                    }
                }
            ]
        }
        mock_post.return_value = mock_response
        
        result = generate_text("Test query", model="override-model")
        assert result == "Override model response"


class TestEdgeCases:
    """Test edge cases and boundary conditions."""
    
    @pytest.fixture
    def client(self):
        """Create test client instance."""
        return OpenRouterClient(
            api_key="test-api-key",
            model="test-model"
        )
    
    def test_very_long_query(self, client):
        """Test handling of very long input queries."""
        long_query = "A" * 10000  # Very long query
        
        # Should not raise exception during validation
        headers = client._build_request_headers()
        payload = client._build_request_payload(long_query, 100, 0.5)
        
        assert payload["messages"][0]["content"] == long_query
    
    def test_extreme_parameters(self, client):
        """Test handling of extreme parameter values."""
        payload = client._build_request_payload(
            query="Test",
            max_tokens=1,  # Minimum
            temperature=0.0  # Minimum
        )
        
        assert payload["max_tokens"] == 1
        assert payload["temperature"] == 0.0
        
        payload = client._build_request_payload(
            query="Test",
            max_tokens=100000,  # Very high
            temperature=1.0  # Maximum
        )
        
        assert payload["max_tokens"] == 100000
        assert payload["temperature"] == 1.0
    
    def test_unicode_content(self, client):
        """Test handling of unicode content in queries and responses."""
        unicode_query = "Hello 世界 🌍 café naïve résumé"
        
        payload = client._build_request_payload(unicode_query, 100, 0.5)
        assert payload["messages"][0]["content"] == unicode_query
        
        # Test unicode in response
        response_data = {
            "choices": [
                {
                    "message": {
                        "content": "Response with unicode: 世界 🌍 café"
                    }
                }
            ]
        }
        
        result = client._parse_response(response_data)
        assert result == "Response with unicode: 世界 🌍 café"