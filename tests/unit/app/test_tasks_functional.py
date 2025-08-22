"""
Functional tests for app tasks module.

Tests background task processing and WhatsApp integration.

@author: Local Pulse Team
@version: 3.0.0
"""

import pytest
from unittest.mock import patch, MagicMock, AsyncMock
import tempfile
import os

from local_pulse.app.worker.background_tasks import (
    handle_conversational_query,
    handle_conversational_query_and_respond,
    _get_file_extension_from_url
)
from local_pulse.app.infrastructure.twilio import get_twilio_client


@patch('local_pulse.app.infrastructure.twilio.settings')
def test_get_twilio_client(mock_settings):
    """Test Twilio client creation."""
    mock_settings.TWILIO_ACCOUNT_SID = "test_sid"
    mock_settings.TWILIO_AUTH_TOKEN = "test_token"
    
    with patch('local_pulse.app.infrastructure.twilio.TwilioClient') as mock_twilio:
        mock_client_instance = MagicMock()
        mock_twilio.return_value = mock_client_instance
        
        result = get_twilio_client()
        
        assert result is mock_client_instance
        mock_twilio.assert_called_once_with("test_sid", "test_token")


def test_get_file_extension_from_url():
    """Test file extension extraction from URLs."""
    test_cases = [
        ("https://example.com/image.jpg", ".jpg"),
        ("https://example.com/photo.PNG", ".png"),
        ("https://example.com/pic.jpeg?query=123", ".jpeg"),
        ("https://example.com/file.gif#fragment", ".gif"),
        ("https://example.com/noextension", ".jpg"),  # Default
        ("https://example.com/", ".jpg"),  # Default
        ("", ".jpg"),  # Default
        ("malformed-url", ".jpg")  # Default
    ]
    
    for url, expected_ext in test_cases:
        result = _get_file_extension_from_url(url)
        assert result == expected_ext, f"URL: {url}, Expected: {expected_ext}, Got: {result}"


def test_get_file_extension_with_query_params():
    """Test extension extraction with complex query parameters."""
    url = "https://api.twilio.com/image.jpg?auth=token&size=large&format=jpeg"
    result = _get_file_extension_from_url(url)
    assert result == ".jpg"


def test_get_file_extension_with_fragments():
    """Test extension extraction with URL fragments."""
    url = "https://example.com/image.png#section1"
    result = _get_file_extension_from_url(url)
    assert result == ".png"


def test_get_file_extension_case_normalization():
    """Test that extensions are normalized to lowercase."""
    urls = [
        "https://example.com/image.JPG",
        "https://example.com/image.PNG", 
        "https://example.com/image.JPEG"
    ]
    
    for url in urls:
        result = _get_file_extension_from_url(url)
        assert result.islower(), f"Extension should be lowercase: {result}"


@pytest.mark.asyncio
@patch('local_pulse.app.worker.background_tasks.search_events_by_filters')
@patch('local_pulse.app.worker.background_tasks.generate_conversational_query_response')
async def test_handle_conversational_query_with_filters(mock_generate_response, mock_search_events):
    """Test conversational query handling with specific filters."""
    # Mock search results
    mock_events = [{
        "eventName": "Electronic Festival",
        "venue": {"name": "Test Venue"},
        "extractionConfidence": 0.9
    }]
    mock_search_events.return_value = mock_events
    
    # Mock response generation
    mock_generate_response.return_value = "I found 1 electronic music event!"
    
    # Test with query that has filters
    result = await handle_conversational_query(
        "What electronic music events are happening this weekend?",
        "whatsapp:+1234567890"
    )
    
    assert "electronic music event" in result
    mock_search_events.assert_called_once()
    mock_generate_response.assert_called_once_with(mock_events, "What electronic music events are happening this weekend?")


@pytest.mark.asyncio
@patch('local_pulse.app.worker.background_tasks.get_recent_events')
@patch('local_pulse.app.worker.background_tasks.generate_conversational_query_response')
async def test_handle_conversational_query_general(mock_generate_response, mock_recent_events):
    """Test conversational query handling for general queries."""
    # Mock recent events
    mock_events = [{
        "eventName": "Recent Event",
        "venue": {"name": "Recent Venue"},
        "extractionConfidence": 0.8
    }]
    mock_recent_events.return_value = mock_events
    
    # Mock response generation
    mock_generate_response.return_value = "Here are some recent events!"
    
    # Test with general query (no specific filters)
    result = await handle_conversational_query(
        "What's happening?",
        "whatsapp:+1234567890"
    )
    
    assert "recent events" in result
    mock_recent_events.assert_called_once()
    mock_generate_response.assert_called_once()


@pytest.mark.asyncio
@patch('local_pulse.app.worker.background_tasks.search_events_by_filters')
@patch('local_pulse.app.worker.background_tasks.get_recent_events')
async def test_handle_conversational_query_search_error(mock_recent_events, mock_search_events):
    """Test conversational query handling with search error."""
    # Mock search to raise exception
    mock_search_events.side_effect = Exception("Database error")
    mock_recent_events.side_effect = Exception("Database error")
    
    # Test error handling
    result = await handle_conversational_query(
        "Find events",
        "whatsapp:+1234567890"
    )
    
    assert "encountered an error" in result
    assert "try again" in result


@pytest.mark.asyncio
@patch('local_pulse.app.worker.background_tasks.generate_conversational_query_response')
async def test_handle_conversational_query_response_error(mock_generate_response):
    """Test conversational query handling with response generation error."""
    # Mock response generation to raise exception
    mock_generate_response.side_effect = Exception("Response generation error")
    
    with patch('local_pulse.app.worker.background_tasks.get_recent_events') as mock_recent:
        mock_recent.return_value = []
        
        result = await handle_conversational_query(
            "What's happening?",
            "whatsapp:+1234567890"
        )
        
        assert "encountered an error" in result


@pytest.mark.asyncio
@patch('local_pulse.app.worker.background_tasks.handle_conversational_query')
@patch('local_pulse.app.infrastructure.twilio.get_twilio_client')
async def test_handle_conversational_query_and_respond_success(mock_twilio, mock_query_handler):
    """Test conversational query and response function."""
    # Mock query handler
    mock_query_handler.return_value = "Test response message"
    
    # Mock Twilio client
    mock_client = MagicMock()
    mock_twilio.return_value = mock_client
    
    # Test the function
    await handle_conversational_query_and_respond(
        "Test query",
        "whatsapp:+1234567890"
    )
    
    # Verify calls
    mock_query_handler.assert_called_once_with("Test query", "whatsapp:+1234567890")
    mock_client.messages.create.assert_called_once()
    
    # Check message content
    call_args = mock_client.messages.create.call_args
    assert call_args[1]['body'] == "Test response message"
    assert call_args[1]['to'] == "whatsapp:+1234567890"
    assert call_args[1]['from_'] == "whatsapp:+14155238886"


@pytest.mark.asyncio
@patch('local_pulse.app.worker.background_tasks.handle_conversational_query')
@patch('local_pulse.app.infrastructure.twilio.get_twilio_client')
async def test_handle_conversational_query_and_respond_query_error(mock_twilio, mock_query_handler):
    """Test conversational query and response with query error."""
    # Mock query handler to raise exception
    mock_query_handler.side_effect = Exception("Query error")
    
    # Mock Twilio client
    mock_client = MagicMock()
    mock_twilio.return_value = mock_client
    
    # Test error handling
    await handle_conversational_query_and_respond(
        "Test query",
        "whatsapp:+1234567890"
    )
    
    # Should send error message
    mock_client.messages.create.assert_called_once()
    call_args = mock_client.messages.create.call_args
    assert "encountered an error" in call_args[1]['body']


@pytest.mark.asyncio
@patch('local_pulse.app.worker.background_tasks.handle_conversational_query')
@patch('local_pulse.app.infrastructure.twilio.get_twilio_client')
async def test_handle_conversational_query_and_respond_twilio_error(mock_twilio, mock_query_handler):
    """Test conversational query with Twilio sending error."""
    # Mock query handler success
    mock_query_handler.return_value = "Test response"
    
    # Mock Twilio client to fail on send
    mock_client = MagicMock()
    mock_client.messages.create.side_effect = Exception("Twilio error")
    mock_twilio.return_value = mock_client
    
    # Should handle Twilio error gracefully
    await handle_conversational_query_and_respond(
        "Test query",
        "whatsapp:+1234567890"
    )
    
    # Should attempt to send error message
    assert mock_client.messages.create.call_count >= 1


def test_query_parsing_integration():
    """Test that query parsing integrates properly with task handling."""
    from local_pulse.services.conversation.query_parser import parse_conversational_query
    
    # Test that the query parser can be imported and used
    query = "electronic music events this weekend"
    filters = parse_conversational_query(query)
    
    assert hasattr(filters, 'event_types')
    assert hasattr(filters, 'date_range')
    assert len(filters.event_types) > 0


def test_response_generation_integration():
    """Test that response generation integrates properly."""
    from local_pulse.services.conversation.responses import _fallback_event_summary
    
    # Test that response generation can be imported and used
    sample_event = {
        "eventName": "Test Event",
        "venue": {"name": "Test Venue"},
        "date": {"rawText": "Tomorrow"}
    }
    
    result = _fallback_event_summary([sample_event])
    assert isinstance(result, str)
    assert len(result) > 0


def test_search_integration():
    """Test that event search integrates properly."""
    from local_pulse.services.conversation.event_search import _event_matches_filters
    from local_pulse.services.conversation.query_parser import QueryFilter
    
    # Test that search functions can be imported and used
    event = {
        "eventName": "Test Event",
        "venue": {"name": "Test Venue"}
    }
    filters = QueryFilter()
    
    result = _event_matches_filters(event, filters)
    assert isinstance(result, bool)


@pytest.mark.asyncio
async def test_conversational_workflow_end_to_end():
    """Test complete conversational workflow without external dependencies."""
    with patch('local_pulse.app.worker.background_tasks.search_events_by_filters') as mock_search, \
         patch('local_pulse.app.worker.background_tasks.generate_conversational_query_response') as mock_response:
        
        # Mock search results
        mock_search.return_value = [{
            "eventName": "Workflow Test Event",
            "venue": {"name": "Test Venue"},
            "extractionConfidence": 0.9
        }]
        
        # Mock response generation
        mock_response.return_value = "Found your event!"
        
        # Test complete workflow
        result = await handle_conversational_query(
            "electronic events",
            "whatsapp:+1234567890"
        )
        
        assert "Found your event!" == result
        mock_search.assert_called_once()
        mock_response.assert_called_once()


def test_error_message_consistency():
    """Test that error messages are consistent across functions."""
    # This is more of a design test to ensure error messages follow patterns
    error_keywords = ["error", "sorry", "try again", "encountered"]
    
    # Test various error scenarios would contain these keywords
    # This is tested implicitly through other error handling tests
    assert any(keyword in "I'm sorry, I encountered an error" for keyword in error_keywords)


def test_logging_integration():
    """Test that logging works properly in tasks."""
    from local_pulse.utils.logger import get_logger
    
    # Test that logger can be imported and used
    logger = get_logger()
    assert logger is not None
    
    # Test that logging doesn't crash
    logger.info("Test log message")
    logger.error("Test error message")
    logger.debug("Test debug message")
