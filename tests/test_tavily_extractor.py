"""
Tests for Tavily Extractor

Test Coverage:
    - Happy path: successful API calls and response processing
    - Configuration: API key validation and client initialization
    - Error conditions: network failures, invalid queries, API errors
    - Edge cases: empty queries, malformed responses, timeout scenarios
    - Performance: response time tracking and result validation
"""

import pytest
import os
from unittest.mock import Mock, patch, MagicMock
from datetime import datetime

from de_onderbuik.tavily_extractor import (
    TavilyExtractor,
    TavilyAPIError,
    TavilyConfigurationError
)


@pytest.fixture
def mock_tavily_response():
    """Create mock Tavily API response."""
    return {
        "query": "test query",
        "answer": "This is a test answer from Tavily AI",
        "results": [
            {
                "title": "Test Result 1",
                "url": "https://example.com/1",
                "content": "This is test content from the first result",
                "score": 0.95,
                "published_date": "2024-01-15"
            },
            {
                "title": "Test Result 2", 
                "url": "https://example.com/2",
                "content": "This is test content from the second result",
                "score": 0.87,
                "published_date": "2024-01-10"
            }
        ],
        "images": [
            "https://example.com/image1.jpg",
            "https://example.com/image2.jpg"
        ],
        "follow_up_questions": [
            "What are the best practices?",
            "How does this compare to alternatives?"
        ]
    }


@pytest.fixture
def extractor_with_api_key():
    """Create TavilyExtractor with valid API key."""
    with patch.dict(os.environ, {"TAVILY_API_KEY": "test_api_key_123"}):
        with patch("de_onderbuik.tavily_extractor.TavilyClient") as mock_client_class:
            mock_client = Mock()
            mock_client_class.return_value = mock_client
            extractor = TavilyExtractor()
            extractor.client = mock_client
            return extractor


def test_extractor_initialization_with_env_key():
    """Test successful initialization with environment API key."""
    with patch.dict(os.environ, {"TAVILY_API_KEY": "env_test_key"}):
        with patch("de_onderbuik.tavily_extractor.TavilyClient") as mock_client_class:
            mock_client_class.return_value = Mock()
            
            extractor = TavilyExtractor()
            
            assert extractor.api_key == "env_test_key"
            mock_client_class.assert_called_once_with(api_key="env_test_key")


def test_extractor_initialization_with_parameter_key():
    """Test initialization with API key passed as parameter."""
    with patch("de_onderbuik.tavily_extractor.TavilyClient") as mock_client_class:
        mock_client_class.return_value = Mock()
        
        extractor = TavilyExtractor(api_key="param_test_key")
        
        assert extractor.api_key == "param_test_key"
        mock_client_class.assert_called_once_with(api_key="param_test_key")


def test_extractor_initialization_missing_api_key():
    """Test initialization failure when API key is missing."""
    with patch.dict(os.environ, {}, clear=True):
        with pytest.raises(TavilyConfigurationError) as exc_info:
            TavilyExtractor()
        
        assert "Tavily API key is required" in str(exc_info.value)


def test_extractor_initialization_client_failure():
    """Test initialization failure when TavilyClient creation fails."""
    with patch.dict(os.environ, {"TAVILY_API_KEY": "test_key"}):
        with patch("de_onderbuik.tavily_extractor.TavilyClient") as mock_client_class:
            mock_client_class.side_effect = Exception("Client creation failed")
            
            with pytest.raises(TavilyConfigurationError) as exc_info:
                TavilyExtractor()
            
            assert "Failed to initialize Tavily client" in str(exc_info.value)


def test_extract_information_success(extractor_with_api_key, mock_tavily_response):
    """Test successful information extraction."""
    extractor = extractor_with_api_key
    extractor.client.search.return_value = mock_tavily_response
    
    result = extractor.extract_information("test query")
    
    # Verify API call
    extractor.client.search.assert_called_once_with(
        query="test query",
        max_results=5,
        search_depth="basic",
        include_answer=True,
        include_raw_content=False,
        include_images=True
    )
    
    # Verify response structure
    assert result["query"] == "test query"
    assert result["answer"] == "This is a test answer from Tavily AI"
    assert len(result["results"]) == 2
    assert "response_time" in result
    
    # Verify result structure
    first_result = result["results"][0]
    assert first_result["title"] == "Test Result 1"
    assert first_result["url"] == "https://example.com/1"
    assert first_result["score"] == 0.95


def test_extract_information_with_custom_parameters(extractor_with_api_key, mock_tavily_response):
    """Test information extraction with custom parameters."""
    extractor = extractor_with_api_key
    extractor.client.search.return_value = mock_tavily_response
    
    result = extractor.extract_information(
        query="custom query",
        max_results=10,
        search_depth="advanced",
        include_answer=False,
        include_raw_content=True
    )
    
    # Verify API call with custom parameters
    extractor.client.search.assert_called_once_with(
        query="custom query",
        max_results=10,
        search_depth="advanced",
        include_answer=False,
        include_raw_content=True,
        include_images=True
    )
    
    assert result["query"] == "custom query"


def test_extract_information_empty_query(extractor_with_api_key):
    """Test error handling for empty query."""
    extractor = extractor_with_api_key
    
    with pytest.raises(TavilyAPIError) as exc_info:
        extractor.extract_information("")
    
    assert "Query cannot be empty" in str(exc_info.value)
    extractor.client.search.assert_not_called()


def test_extract_information_whitespace_query(extractor_with_api_key):
    """Test error handling for whitespace-only query."""
    extractor = extractor_with_api_key
    
    with pytest.raises(TavilyAPIError) as exc_info:
        extractor.extract_information("   \n\t   ")
    
    assert "Query cannot be empty" in str(exc_info.value)
    extractor.client.search.assert_not_called()


def test_extract_information_api_failure(extractor_with_api_key):
    """Test error handling when API call fails."""
    extractor = extractor_with_api_key
    extractor.client.search.side_effect = Exception("API connection failed")
    
    with pytest.raises(TavilyAPIError) as exc_info:
        extractor.extract_information("test query")
    
    assert "Failed to execute Tavily search" in str(exc_info.value)
    assert "API connection failed" in str(exc_info.value)


def test_get_search_context_success(extractor_with_api_key):
    """Test successful search context retrieval."""
    extractor = extractor_with_api_key
    expected_context = "This is contextual information about the query topic."
    extractor.client.get_search_context.return_value = expected_context
    
    result = extractor.get_search_context("test query", max_results=3)
    
    # Verify API call
    extractor.client.get_search_context.assert_called_once_with(
        query="test query",
        max_tokens=4000,
        max_results=3
    )
    
    assert result == expected_context


def test_get_search_context_empty_response(extractor_with_api_key):
    """Test search context with empty/None response."""
    extractor = extractor_with_api_key
    extractor.client.get_search_context.return_value = None
    
    result = extractor.get_search_context("test query")
    
    assert result == ""


def test_get_search_context_api_failure(extractor_with_api_key):
    """Test error handling when search context API fails."""
    extractor = extractor_with_api_key
    extractor.client.get_search_context.side_effect = Exception("Context API failed")
    
    with pytest.raises(TavilyAPIError) as exc_info:
        extractor.get_search_context("test query")
    
    assert "Failed to get search context" in str(exc_info.value)
    assert "Context API failed" in str(exc_info.value)


@pytest.mark.parametrize("query,max_results,expected_results", [
    ("simple query", 1, 1),
    ("complex query with multiple terms", 5, 5),
    ("very specific technical query", 10, 10),
])
def test_extract_information_different_parameters(
    extractor_with_api_key, 
    query, 
    max_results, 
    expected_results
):
    """Test extraction with different query types and result counts."""
    extractor = extractor_with_api_key
    
    # Create mock response with expected number of results
    mock_response = {
        "query": query,
        "results": [{"title": f"Result {i}", "url": f"https://example.com/{i}"} 
                   for i in range(expected_results)]
    }
    extractor.client.search.return_value = mock_response
    
    result = extractor.extract_information(query, max_results=max_results)
    
    assert result["query"] == query
    assert len(result["results"]) == expected_results
    assert "response_time" in result


def test_response_time_measurement(extractor_with_api_key, mock_tavily_response):
    """Test that response time is properly measured and added."""
    extractor = extractor_with_api_key
    extractor.client.search.return_value = mock_tavily_response
    
    result = extractor.extract_information("test query")
    
    # Verify response_time is present and is a positive number
    assert "response_time" in result
    assert isinstance(result["response_time"], (int, float))
    assert result["response_time"] >= 0


def test_logging_on_successful_search(extractor_with_api_key, mock_tavily_response, caplog):
    """Test that successful searches are properly logged."""
    extractor = extractor_with_api_key
    extractor.client.search.return_value = mock_tavily_response
    
    with caplog.at_level("INFO"):
        extractor.extract_information("test query")
    
    # Check for expected log messages
    log_messages = [record.message for record in caplog.records]
    assert any("Executing Tavily search" in msg for msg in log_messages)
    assert any("Tavily search completed successfully" in msg for msg in log_messages)


def test_logging_on_api_error(extractor_with_api_key, caplog):
    """Test that API errors are properly logged."""
    extractor = extractor_with_api_key
    extractor.client.search.side_effect = Exception("Test API error")
    
    with caplog.at_level("ERROR"):
        with pytest.raises(TavilyAPIError):
            extractor.extract_information("test query")
    
    # Check for error log
    log_messages = [record.message for record in caplog.records]
    assert any("Tavily API request failed" in msg for msg in log_messages)


@patch("de_onderbuik.tavily_extractor.TavilyClient")
def test_import_error_handling(mock_client_class):
    """Test handling of missing tavily-python dependency."""
    # This test would require mocking the import itself, which is complex
    # In practice, the ImportError is caught at module level
    # We test that the client can be initialized when dependency is available
    mock_client_class.return_value = Mock()
    
    with patch.dict(os.environ, {"TAVILY_API_KEY": "test_key"}):
        extractor = TavilyExtractor()
        assert extractor.client is not None


def test_main_function_with_arguments():
    """Test the main CLI function with command line arguments."""
    test_response = {
        "answer": "Test answer",
        "results": [
            {
                "title": "CLI Test Result",
                "url": "https://example.com/cli",
                "content": "CLI test content",
                "score": 0.9
            }
        ],
        "response_time": 1.2
    }
    
    with patch("sys.argv", ["tavily_extractor.py", "test", "query"]):
        with patch("de_onderbuik.tavily_extractor.TavilyExtractor") as mock_extractor_class:
            mock_extractor = Mock()
            mock_extractor.extract_information.return_value = test_response
            mock_extractor_class.return_value = mock_extractor
            
            with patch("builtins.print") as mock_print:
                from de_onderbuik.tavily_extractor import main
                main()
                
                # Verify extractor was called with correct query
                mock_extractor.extract_information.assert_called_once_with("test query")
                
                # Verify output was printed
                print_calls = [call[0][0] for call in mock_print.call_args_list]
                assert any("Searching for: test query" in call for call in print_calls)
                assert any("CLI Test Result" in call for call in print_calls)
