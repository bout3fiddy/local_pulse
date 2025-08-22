"""
End-to-end tests for conversational features.

@author: Local Pulse Team
@version: 3.0.0
"""

import pytest
from unittest.mock import AsyncMock, patch, MagicMock

from local_pulse.services.conversation.query_parser import parse_conversational_query, is_conversational_query
from local_pulse.services.conversation.responses import generate_conversational_event_summary
from local_pulse.app.worker.background_tasks import handle_conversational_query


class TestEndToEndConversational:
    """Test end-to-end conversational functionality."""

    @pytest.fixture
    def sample_event(self):
        """Sample event for testing."""
        return {
            "eventName": "Electronic Music Night",
            "artists": ["DJ Test", "Electronic Artist"],
            "venue": {"name": "Club Amsterdam", "address": "Amsterdam, NL"},
            "date": {
                "rawText": "This Saturday",
                "startDate_iso_8601": "2025-01-25",
                "endDate_iso_8601": "2025-01-25"
            },
            "time": {
                "rawText": "22:00 - 04:00",
                "startTime_24h": "22:00",
                "endTime_24h": "04:00"
            },
            "price": {
                "rawText": "€25",
                "priceRange": [25.0, 25.0],
                "currency": "EUR",
                "isFree": False
            },
            "fullExtractedText": "Electronic Music Night at Club Amsterdam",
            "extractionConfidence": 0.9
        }

    def test_query_parsing_integration(self):
        """Test query parsing with various inputs."""
        test_cases = [
            ("What electronic music events are happening this weekend?", True, ['electronic'], True),
            ("Free events in Amsterdam", True, [], True),
            ("Hello there", False, [], False),
            ("Shows at Paradiso tonight", True, [], True),
            ("Random text message", False, [], False),
        ]
        
        for query, should_be_conversational, expected_event_types, should_have_filters in test_cases:
            is_conv = is_conversational_query(query)
            assert is_conv == should_be_conversational, f"Query: '{query}' - Expected conversational: {should_be_conversational}, got: {is_conv}"
            
            if should_be_conversational:
                filters = parse_conversational_query(query)
                if expected_event_types:
                    assert any(et in filters.event_types for et in expected_event_types), f"Expected event types {expected_event_types} in {filters.event_types}"

    @patch('local_pulse.services.conversational_responses._call_openrouter_for_conversation')
    async def test_conversational_response_generation(self, mock_openrouter, sample_event):
        """Test conversational response generation."""
        mock_openrouter.return_value = "Great! I found an electronic music event for you! 🎵 Electronic Music Night is happening at Club Amsterdam this Saturday from 22:00-04:00. Tickets are €25 and feature DJ Test and Electronic Artist. Perfect for electronic music lovers!"
        
        response = await generate_conversational_event_summary([sample_event], "poster_analysis")
        
        assert "electronic music event" in response.lower()
        assert "club amsterdam" in response.lower()
        assert "saturday" in response.lower()
        mock_openrouter.assert_called_once()

    @patch('local_pulse.services.event_search.search_events_by_filters')
    @patch('local_pulse.services.conversational_responses.generate_conversational_query_response')
    async def test_full_conversational_workflow(self, mock_generate_response, mock_search, sample_event):
        """Test the complete conversational workflow."""
        # Mock search results
        mock_search.return_value = [sample_event]
        
        # Mock response generation
        mock_generate_response.return_value = "I found 1 electronic music event this weekend! 🎵 Electronic Music Night at Club Amsterdam on Saturday from 22:00-04:00. Tickets are €25."
        
        # Test the complete workflow
        result = await handle_conversational_query(
            "What electronic music events are happening this weekend?",
            "whatsapp:+1234567890"
        )
        
        assert "electronic music event" in result.lower()
        assert "club amsterdam" in result.lower()
        mock_search.assert_called_once()
        mock_generate_response.assert_called_once()

    def test_query_filter_combinations(self):
        """Test various query filter combinations."""
        test_queries = [
            "Free electronic music events this weekend in Amsterdam",
            "Rock concerts under €30 at Paradiso",
            "Jazz performances tomorrow",
            "What's happening at Melkweg tonight?",
            "Expensive shows next week"
        ]
        
        for query in test_queries:
            assert is_conversational_query(query), f"Query should be conversational: {query}"
            filters = parse_conversational_query(query)
            assert isinstance(filters.venues, list)
            assert isinstance(filters.event_types, list)
            assert isinstance(filters.keywords, list)

    @patch('local_pulse.services.conversational_responses._call_openrouter_for_conversation')
    async def test_fallback_behavior(self, mock_openrouter):
        """Test fallback behavior when AI generation fails."""
        # Mock OpenRouter to fail
        mock_openrouter.side_effect = Exception("API Error")
        
        sample_event = {
            "eventName": "Test Event",
            "venue": {"name": "Test Venue"},
            "date": {"rawText": "Tomorrow"},
            "extractionConfidence": 0.8
        }
        
        # Should fallback to structured response
        response = await generate_conversational_event_summary([sample_event], "poster_analysis")
        
        assert "event registered" in response.lower()
        assert "test event" in response.lower()

    def test_edge_cases(self):
        """Test edge cases in query parsing."""
        edge_cases = [
            "",  # Empty string
            "   ",  # Whitespace only
            "a",  # Single character
            "What?",  # Single word question
            "Events events events",  # Repeated words
        ]
        
        for query in edge_cases:
            # Should not crash
            is_conv = is_conversational_query(query)
            filters = parse_conversational_query(query)
            assert isinstance(is_conv, bool)
            assert hasattr(filters, 'venues')

    def test_multilingual_detection(self):
        """Test detection with different languages (basic)."""
        queries = [
            "What events tonight?",  # English
            "gratis evenementen",  # Dutch for "free events"
            "musique électronique",  # French
        ]
        
        for query in queries:
            # Basic test - should handle gracefully
            is_conv = is_conversational_query(query)
            filters = parse_conversational_query(query)
            # Should not crash and return valid objects
            assert isinstance(is_conv, bool)
            assert hasattr(filters, 'venues')


class TestConversationalErrorHandling:
    """Test error handling in conversational features."""

    @patch('local_pulse.services.event_search.get_firestore_client')
    async def test_database_error_handling(self, mock_firestore):
        """Test handling of database errors."""
        mock_firestore.side_effect = Exception("Database connection failed")
        
        # Should not crash and return graceful error message
        result = await handle_conversational_query(
            "Find events",
            "whatsapp:+1234567890"
        )
        
        assert "couldn't find" in result.lower() or "error" in result.lower() or "sorry" in result.lower()

    @patch('local_pulse.services.conversational_responses._call_openrouter_for_conversation')
    async def test_ai_api_error_handling(self, mock_openrouter):
        """Test handling of AI API errors."""
        mock_openrouter.side_effect = Exception("OpenRouter API failed")
        
        sample_event = {
            "eventName": "Test Event",
            "venue": {"name": "Test Venue"},
            "extractionConfidence": 0.8
        }
        
        # Should fallback gracefully
        response = await generate_conversational_event_summary([sample_event])
        
        assert len(response) > 0  # Should return some response
        assert "test event" in response.lower()


if __name__ == "__main__":
    pytest.main([__file__])
