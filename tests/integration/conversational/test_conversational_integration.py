"""
Integration tests for conversational features.

@author: Local Pulse Team
@version: 3.0.0
"""

import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from fastapi.testclient import TestClient
from fastapi import BackgroundTasks

from local_pulse.app.main import app
from local_pulse.app.worker.background_tasks import handle_conversational_query, handle_conversational_query_and_respond
from local_pulse.services.conversation.query_parser import QueryFilter


class TestConversationalIntegration:
    """Test integration of conversational features."""

    @pytest.fixture
    def client(self):
        """Test client for FastAPI app."""
        return TestClient(app)

    @pytest.fixture
    def sample_events(self):
        """Sample events for testing."""
        return [
            {
                "eventName": "Electronic Music Festival",
                "artists": ["DJ Test", "Producer Example"],
                "venue": {"name": "Test Venue", "address": "Amsterdam"},
                "date": {
                    "rawText": "This weekend",
                    "startDate_iso_8601": "2025-01-25",
                    "endDate_iso_8601": "2025-01-26"
                },
                "price": {
                    "rawText": "€25",
                    "priceRange": [25.0, 25.0],
                    "isFree": False
                },
                "fullExtractedText": "Electronic Music Festival with DJ Test",
                "extractionConfidence": 0.9
            }
        ]

    @patch('local_pulse.app.infrastructure.twilio.get_twilio_client')
    @patch('local_pulse.services.conversation.event_search.search_events_by_filters')
    @patch('local_pulse.services.conversation.responses.generate_conversational_query_response')
    async def test_handle_conversational_query_success(self, mock_generate_response, 
                                                      mock_search_events, mock_twilio, 
                                                      sample_events):
        """Test successful conversational query handling."""
        # Mock search results
        mock_search_events.return_value = sample_events
        
        # Mock conversational response generation
        mock_generate_response.return_value = "I found 1 electronic music event this weekend! 🎵"
        
        # Test the query handler
        result = await handle_conversational_query(
            "What electronic music events are happening this weekend?",
            "whatsapp:+1234567890"
        )
        
        assert "electronic music event" in result
        mock_search_events.assert_called_once()
        mock_generate_response.assert_called_once()

    @patch('local_pulse.app.infrastructure.twilio.get_twilio_client')
    @patch('local_pulse.services.conversation.event_search.get_recent_events')
    @patch('local_pulse.services.conversation.responses.generate_conversational_query_response')
    async def test_handle_conversational_query_general(self, mock_generate_response,
                                                      mock_recent_events, mock_twilio,
                                                      sample_events):
        """Test general conversational query handling."""
        # Mock recent events
        mock_recent_events.return_value = sample_events
        
        # Mock conversational response generation
        mock_generate_response.return_value = "Here are some recent events I found! 🎉"
        
        # Test general query
        result = await handle_conversational_query(
            "What's happening?",
            "whatsapp:+1234567890"
        )
        
        assert "recent events" in result
        mock_recent_events.assert_called_once()
        mock_generate_response.assert_called_once()

    @patch('local_pulse.app.infrastructure.twilio.get_twilio_client')
    @patch('local_pulse.services.conversation.event_search.search_events_by_filters')
    async def test_handle_conversational_query_error(self, mock_search_events, mock_twilio):
        """Test conversational query handling with error."""
        # Mock search to raise exception
        mock_search_events.side_effect = Exception("Database error")
        
        # Test error handling
        result = await handle_conversational_query(
            "Find events",
            "whatsapp:+1234567890"
        )
        
        assert "encountered an error" in result

    @patch('local_pulse.app.worker.background_tasks.handle_conversational_query')
    @patch('local_pulse.app.infrastructure.twilio.get_twilio_client')
    async def test_handle_conversational_query_and_respond_success(self, mock_twilio, mock_query_handler):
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

    @patch('local_pulse.app.worker.background_tasks.handle_conversational_query')
    @patch('local_pulse.app.infrastructure.twilio.get_twilio_client')
    async def test_handle_conversational_query_and_respond_error(self, mock_twilio, mock_query_handler):
        """Test conversational query and response with error."""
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

    @patch('local_pulse.services.query_parser.is_conversational_query')
    def test_whatsapp_webhook_conversational_query(self, mock_is_query, client):
        """Test WhatsApp webhook with conversational query."""
        mock_is_query.return_value = True
        
        response = client.post(
            "/webhook/whatsapp",
            data={
                "From": "whatsapp:+1234567890",
                "Body": "What events are happening this weekend?"
            }
        )
        
        assert response.status_code == 200
        assert "search for events" in response.text

    @patch('local_pulse.services.query_parser.is_conversational_query')
    def test_whatsapp_webhook_non_conversational_query(self, mock_is_query, client):
        """Test WhatsApp webhook with non-conversational message."""
        mock_is_query.return_value = False
        
        response = client.post(
            "/webhook/whatsapp",
            data={
                "From": "whatsapp:+1234567890",
                "Body": "Random message"
            }
        )
        
        assert response.status_code == 200
        assert "I can help you" in response.text

    def test_whatsapp_webhook_greeting(self, client):
        """Test WhatsApp webhook with greeting message."""
        response = client.post(
            "/webhook/whatsapp",
            data={
                "From": "whatsapp:+1234567890",
                "Body": "Hello"
            }
        )
        
        assert response.status_code == 200
        assert "Local Pulse assistant" in response.text
        assert "two ways" in response.text

    @patch('local_pulse.app.worker.background_tasks.process_poster_image')
    def test_whatsapp_webhook_image_processing(self, mock_process_image, client):
        """Test WhatsApp webhook with image processing."""
        response = client.post(
            "/webhook/whatsapp",
            data={
                "From": "whatsapp:+1234567890",
                "MediaUrl0": "https://example.com/image.jpg"
            }
        )
        
        assert response.status_code == 200
        assert "analyzing it now" in response.text

    def test_whatsapp_webhook_no_content(self, client):
        """Test WhatsApp webhook with no content."""
        response = client.post(
            "/webhook/whatsapp",
            data={
                "From": "whatsapp:+1234567890"
            }
        )
        
        assert response.status_code == 200
        assert "photo of an event poster" in response.text

    def test_whatsapp_webhook_error_handling(self, client):
        """Test WhatsApp webhook error handling."""
        # Test with missing required field
        response = client.post(
            "/webhook/whatsapp",
            data={
                "Body": "Test message"
                # Missing "From" field
            }
        )
        
        assert response.status_code == 422  # Validation error


class TestConversationalWorkflow:
    """Test complete conversational workflow scenarios."""

    @pytest.fixture
    def mock_firestore_data(self):
        """Mock Firestore data for testing."""
        return {
            "analysis_success": True,
            "events": [
                {
                    "eventName": "Weekend Electronic Festival",
                    "artists": ["DJ Weekend", "Electronic Artist"],
                    "venue": {"name": "Club Amsterdam", "address": "Amsterdam, NL"},
                    "date": {
                        "startDate_iso_8601": "2025-01-25",
                        "endDate_iso_8601": "2025-01-25"
                    },
                    "price": {"priceRange": [20.0, 20.0], "isFree": False},
                    "fullExtractedText": "Weekend Electronic Festival Amsterdam",
                    "extractionConfidence": 0.85
                }
            ],
            "timestamp": "2025-01-19T12:00:00",
            "sender_id": "test_user"
        }

    @patch('local_pulse.services.event_search.get_firestore_client')
    @patch('local_pulse.services.conversational_responses._call_openrouter_for_conversation')
    async def test_weekend_events_workflow(self, mock_openrouter, mock_firestore, mock_firestore_data):
        """Test complete workflow for weekend events query."""
        # Mock Firestore
        mock_client = MagicMock()
        mock_firestore.return_value = mock_client
        
        mock_collection = MagicMock()
        mock_client.collection.return_value = mock_collection
        
        mock_query = MagicMock()
        mock_collection.where.return_value = mock_query
        mock_query.where.return_value = mock_query
        mock_query.limit.return_value = mock_query
        
        mock_doc = MagicMock()
        mock_doc.id = "test_doc"
        mock_doc.to_dict.return_value = mock_firestore_data
        mock_query.stream.return_value = [mock_doc]
        
        # Mock OpenRouter response
        mock_openrouter.return_value = "I found an amazing electronic festival this weekend! 🎵 Weekend Electronic Festival is happening at Club Amsterdam on Saturday. Tickets are €20 and it features DJ Weekend and Electronic Artist. Perfect for electronic music lovers!"
        
        # Test the complete workflow
        result = await handle_conversational_query(
            "What electronic music events are happening this weekend?",
            "whatsapp:+1234567890"
        )
        
        assert "electronic festival" in result.lower()
        assert "weekend" in result.lower()
        assert "amsterdam" in result.lower()

    @patch('local_pulse.services.event_search.get_firestore_client')
    @patch('local_pulse.services.conversational_responses._call_openrouter_for_conversation')
    async def test_free_events_workflow(self, mock_openrouter, mock_firestore):
        """Test complete workflow for free events query."""
        # Mock Firestore with free event
        mock_client = MagicMock()
        mock_firestore.return_value = mock_client
        
        mock_collection = MagicMock()
        mock_client.collection.return_value = mock_collection
        
        mock_query = MagicMock()
        mock_collection.where.return_value = mock_query
        mock_query.where.return_value = mock_query
        mock_query.limit.return_value = mock_query
        
        mock_doc = MagicMock()
        mock_doc.id = "free_event_doc"
        mock_doc.to_dict.return_value = {
            "analysis_success": True,
            "events": [
                {
                    "eventName": "Free Jazz Concert",
                    "artists": ["Jazz Trio"],
                    "venue": {"name": "Central Park", "address": "NYC"},
                    "date": {"startDate_iso_8601": "2025-01-20"},
                    "price": {"isFree": True, "priceRange": [0.0, 0.0]},
                    "fullExtractedText": "Free Jazz Concert in Central Park",
                    "extractionConfidence": 0.9
                }
            ]
        }
        mock_query.stream.return_value = [mock_doc]
        
        # Mock OpenRouter response
        mock_openrouter.return_value = "Great news! I found a free jazz concert for you! 🎷 Jazz Trio is performing at Central Park - completely free entry! Perfect for jazz lovers on a budget."
        
        # Test free events query
        result = await handle_conversational_query(
            "free jazz concerts",
            "whatsapp:+1234567890"
        )
        
        assert "free" in result.lower()
        assert "jazz" in result.lower()

    @patch('local_pulse.services.event_search.get_firestore_client')
    async def test_no_events_found_workflow(self, mock_firestore):
        """Test workflow when no events are found."""
        # Mock Firestore with no results
        mock_client = MagicMock()
        mock_firestore.return_value = mock_client
        
        mock_collection = MagicMock()
        mock_client.collection.return_value = mock_collection
        
        mock_query = MagicMock()
        mock_collection.where.return_value = mock_query
        mock_query.where.return_value = mock_query
        mock_query.limit.return_value = mock_query
        mock_query.stream.return_value = []  # No documents
        
        # Test no results scenario
        result = await handle_conversational_query(
            "classical music concerts in Mars",
            "whatsapp:+1234567890"
        )
        
        assert "couldn't find any events" in result.lower()


if __name__ == "__main__":
    pytest.main([__file__])
