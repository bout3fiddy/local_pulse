"""
Tests for conversational response generation functionality.

@author: Local Pulse Team
@version: 3.0.0
"""

import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from typing import Dict, Any, List

from local_pulse.services.conversational_responses import (
    generate_conversational_event_summary,
    generate_conversational_query_response,
    _extract_venue_name,
    _extract_date_text,
    _extract_time_text,
    _extract_price_text,
    _fallback_event_summary,
    _fallback_query_response,
    _generate_no_events_response
)


class TestConversationalResponses:
    """Test conversational response generation functions."""

    @pytest.fixture
    def sample_event(self) -> Dict[str, Any]:
        """Sample event data for testing."""
        return {
            "eventName": "ELEKTRON LONGING RESILIENCE",
            "artists": ["PLASTIC PERSOON", "BOTERBOTER", "WILDGROEI"],
            "venue": {
                "name": "VOGELFREI UTRECHT",
                "address": None,
                "locationDetails": None
            },
            "date": {
                "rawText": "31 okt + 01 nov",
                "startDate_iso_8601": "2025-10-31",
                "endDate_iso_8601": "2025-11-01"
            },
            "time": {
                "rawText": "20:00 - 01:00",
                "startTime_24h": "20:00",
                "endTime_24h": "01:00"
            },
            "price": {
                "rawText": "EARLY - €18",
                "priceDescription": None,
                "priceRange": [18.0, 18.0],
                "currency": "EUR",
                "isFree": False
            },
            "extractionConfidence": 0.85
        }

    @pytest.fixture
    def sample_events(self, sample_event) -> List[Dict[str, Any]]:
        """Sample list of events for testing."""
        return [sample_event]

    def test_extract_venue_name_with_dict(self):
        """Test venue name extraction from dictionary."""
        venue_data = {"name": "Test Venue", "address": "123 Main St"}
        result = _extract_venue_name(venue_data)
        assert result == "Test Venue"

    def test_extract_venue_name_with_string(self):
        """Test venue name extraction from string."""
        venue_data = "Test Venue String"
        result = _extract_venue_name(venue_data)
        assert result == "Test Venue String"

    def test_extract_venue_name_with_none(self):
        """Test venue name extraction with None."""
        result = _extract_venue_name(None)
        assert result == "Unknown Venue"

    def test_extract_date_text_with_raw_text(self):
        """Test date extraction with raw text."""
        date_data = {
            "rawText": "31 okt + 01 nov",
            "startDate_iso_8601": "2025-10-31"
        }
        result = _extract_date_text(date_data)
        assert result == "31 okt + 01 nov"

    def test_extract_date_text_with_iso_dates(self):
        """Test date extraction with ISO dates."""
        date_data = {
            "startDate_iso_8601": "2025-10-31",
            "endDate_iso_8601": "2025-11-01"
        }
        result = _extract_date_text(date_data)
        assert result == "2025-10-31 to 2025-11-01"

    def test_extract_date_text_single_date(self):
        """Test date extraction with single date."""
        date_data = {"startDate_iso_8601": "2025-10-31"}
        result = _extract_date_text(date_data)
        assert result == "2025-10-31"

    def test_extract_time_text_with_raw_text(self):
        """Test time extraction with raw text."""
        time_data = {
            "rawText": "20:00 - 01:00",
            "startTime_24h": "20:00"
        }
        result = _extract_time_text(time_data)
        assert result == "20:00 - 01:00"

    def test_extract_time_text_with_times(self):
        """Test time extraction with structured times."""
        time_data = {
            "startTime_24h": "20:00",
            "endTime_24h": "01:00"
        }
        result = _extract_time_text(time_data)
        assert result == "20:00 - 01:00"

    def test_extract_price_text_free_event(self):
        """Test price extraction for free events."""
        price_data = {"isFree": True, "rawText": "Free Entry"}
        result = _extract_price_text(price_data)
        assert result == "Free"

    def test_extract_price_text_with_raw_text(self):
        """Test price extraction with raw text."""
        price_data = {
            "rawText": "EARLY - €18",
            "isFree": False
        }
        result = _extract_price_text(price_data)
        assert result == "EARLY - €18"

    def test_extract_price_text_with_range(self):
        """Test price extraction with price range."""
        price_data = {
            "priceRange": [15.0, 25.0],
            "currency": "EUR",
            "isFree": False
        }
        result = _extract_price_text(price_data)
        assert result == "EUR15.0-25.0"

    def test_fallback_event_summary_single_event(self, sample_event):
        """Test fallback summary for single event."""
        result = _fallback_event_summary([sample_event])
        assert "Event registered" in result
        assert "ELEKTRON LONGING RESILIENCE" in result
        assert "VOGELFREI UTRECHT" in result

    def test_fallback_event_summary_multiple_events(self, sample_events):
        """Test fallback summary for multiple events."""
        events = sample_events * 2  # Duplicate to create multiple events
        result = _fallback_event_summary(events)
        assert "Events registered" in result
        assert "2 events" in result

    def test_fallback_query_response_single_event(self, sample_event):
        """Test fallback query response for single event."""
        result = _fallback_query_response([sample_event], "test query")
        assert "1 event" in result
        assert "ELEKTRON LONGING RESILIENCE" in result

    def test_fallback_query_response_multiple_events(self, sample_events):
        """Test fallback query response for multiple events."""
        events = sample_events * 3
        result = _fallback_query_response(events, "test query")
        assert "3 events" in result

    def test_generate_no_events_response(self):
        """Test no events response generation."""
        result = _generate_no_events_response("electronic music")
        assert "couldn't find any events" in result
        assert "electronic music" in result

    @patch('local_pulse.services.conversational_responses._call_openrouter_for_conversation')
    async def test_generate_conversational_event_summary_success(self, mock_openrouter, sample_events):
        """Test successful conversational event summary generation."""
        mock_openrouter.return_value = "✅ Great! I've registered your event: ELEKTRON LONGING RESILIENCE at VOGELFREI UTRECHT on 31 okt + 01 nov. This electronic music event looks amazing! 🎵"
        
        result = await generate_conversational_event_summary(sample_events, "poster_analysis")
        
        assert "registered your event" in result
        assert "ELEKTRON LONGING RESILIENCE" in result
        mock_openrouter.assert_called_once()

    @patch('local_pulse.services.conversational_responses._call_openrouter_for_conversation')
    async def test_generate_conversational_event_summary_empty_events(self, mock_openrouter):
        """Test conversational summary with empty events list."""
        result = await generate_conversational_event_summary([], "poster_analysis")
        
        assert "didn't find any clear event information" in result
        mock_openrouter.assert_not_called()

    @patch('local_pulse.services.conversational_responses._call_openrouter_for_conversation')
    async def test_generate_conversational_event_summary_api_failure(self, mock_openrouter, sample_events):
        """Test conversational summary when API fails."""
        mock_openrouter.side_effect = Exception("API Error")
        
        result = await generate_conversational_event_summary(sample_events, "poster_analysis")
        
        # Should fallback to structured format
        assert "Event registered" in result
        assert "ELEKTRON LONGING RESILIENCE" in result

    @patch('local_pulse.services.conversational_responses._call_openrouter_for_conversation')
    async def test_generate_conversational_query_response_success(self, mock_openrouter, sample_events):
        """Test successful conversational query response generation."""
        mock_openrouter.return_value = "I found 1 electronic music event for you! 🎵 ELEKTRON LONGING RESILIENCE is happening at VOGELFREI UTRECHT on 31 okt + 01 nov from 20:00-01:00. Early bird tickets are €18!"
        
        result = await generate_conversational_query_response(sample_events, "electronic music events")
        
        assert "electronic music event" in result
        assert "ELEKTRON LONGING RESILIENCE" in result
        mock_openrouter.assert_called_once()

    @patch('local_pulse.services.conversational_responses._call_openrouter_for_conversation')
    async def test_generate_conversational_query_response_empty_events(self, mock_openrouter):
        """Test conversational query response with empty events list."""
        result = await generate_conversational_query_response([], "test query")
        
        assert "couldn't find any events" in result
        assert "test query" in result
        mock_openrouter.assert_not_called()

    @patch('local_pulse.services.conversational_responses._call_openrouter_for_conversation')
    async def test_generate_conversational_query_response_api_failure(self, mock_openrouter, sample_events):
        """Test conversational query response when API fails."""
        mock_openrouter.side_effect = Exception("API Error")
        
        result = await generate_conversational_query_response(sample_events, "test query")
        
        # Should fallback to simple listing
        assert "found 1 event" in result or "results from your events database" in result


class TestOpenRouterIntegration:
    """Test OpenRouter API integration."""

    @patch('aiohttp.ClientSession.post')
    async def test_call_openrouter_success(self, mock_post):
        """Test successful OpenRouter API call."""
        from local_pulse.services.conversational_responses import _call_openrouter_for_conversation
        
        # Mock successful response
        mock_response = AsyncMock()
        mock_response.status = 200
        mock_response.json.return_value = {
            'choices': [{'message': {'content': 'Test response'}}]
        }
        mock_post.return_value.__aenter__.return_value = mock_response
        
        with patch.dict('os.environ', {'OPENROUTER_API_KEY': 'test-key'}):
            result = await _call_openrouter_for_conversation("test prompt")
            
        assert result == "Test response"
        mock_post.assert_called_once()

    @patch('aiohttp.ClientSession.post')
    async def test_call_openrouter_api_error(self, mock_post):
        """Test OpenRouter API error handling."""
        from local_pulse.services.conversational_responses import _call_openrouter_for_conversation
        
        # Mock error response
        mock_response = AsyncMock()
        mock_response.status = 400
        mock_response.text.return_value = "Bad Request"
        mock_post.return_value.__aenter__.return_value = mock_response
        
        with patch.dict('os.environ', {'OPENROUTER_API_KEY': 'test-key'}):
            with pytest.raises(Exception, match="OpenRouter API error"):
                await _call_openrouter_for_conversation("test prompt")

    async def test_call_openrouter_missing_api_key(self):
        """Test OpenRouter call with missing API key."""
        from local_pulse.services.conversational_responses import _call_openrouter_for_conversation
        
        with patch.dict('os.environ', {}, clear=True):
            with pytest.raises(ValueError, match="OPENROUTER_API_KEY environment variable not set"):
                await _call_openrouter_for_conversation("test prompt")


if __name__ == "__main__":
    pytest.main([__file__])
