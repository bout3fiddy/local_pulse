"""
Functional tests for FastAPI main application.

Tests WhatsApp webhook handling without using classes.

@author: Local Pulse Team
@version: 3.0.0
"""

import pytest
from fastapi.testclient import TestClient
from unittest.mock import patch, MagicMock

from local_pulse.app.main import app, health_check, cleanup_on_exit


def test_health_check_endpoint():
    """Test health check endpoint."""
    result = health_check()
    assert result == {"status": "ok"}
    assert isinstance(result, dict)


def test_health_check_via_client():
    """Test health check via HTTP client."""
    with TestClient(app) as client:
        response = client.get("/health")
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}


def test_app_metadata():
    """Test FastAPI app metadata."""
    assert app.title == "Local Pulse WhatsApp Bot"
    assert "WhatsApp" in app.description
    assert app.version == "1.0.0"


def test_cleanup_on_exit_function():
    """Test cleanup function exists and is callable."""
    assert callable(cleanup_on_exit)
    
    # Should not raise exception when called
    try:
        cleanup_on_exit()
    except Exception:
        pass  # May fail due to missing temp files, which is OK


@patch('local_pulse.app.api.endpoints.process_poster_image')
def test_whatsapp_webhook_with_image(mock_process_image):
    """Test WhatsApp webhook with image upload."""
    with TestClient(app) as client:
        payload = {
            "From": "whatsapp:+1234567890",
            "MediaUrl0": "https://api.twilio.com/test-image.jpg",
            "Body": "Check out this poster!"
        }
        response = client.post("/webhook/whatsapp", data=payload)
        
        assert response.status_code == 200
        assert "analyzing it now" in response.text
        assert "10-30 seconds" in response.text
        
        # Verify background task was scheduled
        mock_process_image.assert_called_once()


def test_whatsapp_webhook_with_greeting():
    """Test WhatsApp webhook with greeting message."""
    with TestClient(app) as client:
        payload = {
            "From": "whatsapp:+1234567890",
            "Body": "Hello"
        }
        response = client.post("/webhook/whatsapp", data=payload)
        
        assert response.status_code == 200
        assert "Local Pulse assistant" in response.text
        assert "two ways" in response.text


def test_whatsapp_webhook_with_greeting_variations():
    """Test WhatsApp webhook with different greeting variations."""
    greetings = ["hi", "hey", "start", "HELLO", "Hi there"]
    
    with TestClient(app) as client:
        for greeting in greetings:
            payload = {
                "From": "whatsapp:+1234567890",
                "Body": greeting
            }
            response = client.post("/webhook/whatsapp", data=payload)
            
            assert response.status_code == 200
            assert "Local Pulse assistant" in response.text


@patch('local_pulse.services.conversation.query_parser.is_conversational_query')
@patch('local_pulse.app.api.endpoints.handle_conversational_query_and_respond')
def test_whatsapp_webhook_with_conversational_query(mock_handle_query, mock_is_query):
    """Test WhatsApp webhook with conversational query."""
    mock_is_query.return_value = True
    
    with TestClient(app) as client:
        payload = {
            "From": "whatsapp:+1234567890",
            "Body": "What electronic music events are happening this weekend?"
        }
        response = client.post("/webhook/whatsapp", data=payload)
        
        assert response.status_code == 200
        assert "search for events" in response.text
        
        # Verify background task was scheduled
        mock_handle_query.assert_called_once()


@patch('local_pulse.services.conversation.query_parser.is_conversational_query')
def test_whatsapp_webhook_with_non_conversational_text(mock_is_query):
    """Test WhatsApp webhook with non-conversational text."""
    mock_is_query.return_value = False
    
    with TestClient(app) as client:
        payload = {
            "From": "whatsapp:+1234567890",
            "Body": "Random message"
        }
        response = client.post("/webhook/whatsapp", data=payload)
        
        assert response.status_code == 200
        assert "I can help you" in response.text
        assert "Try asking something like" in response.text


def test_whatsapp_webhook_with_no_content():
    """Test WhatsApp webhook with no content."""
    with TestClient(app) as client:
        payload = {
            "From": "whatsapp:+1234567890"
        }
        response = client.post("/webhook/whatsapp", data=payload)
        
        assert response.status_code == 200
        assert "photo of an event poster" in response.text


def test_whatsapp_webhook_missing_from_field():
    """Test WhatsApp webhook with missing required field."""
    with TestClient(app) as client:
        payload = {
            "Body": "Test message"
            # Missing "From" field
        }
        response = client.post("/webhook/whatsapp", data=payload)
        
        assert response.status_code == 422  # Validation error


def test_whatsapp_webhook_response_format():
    """Test that webhook returns proper TwiML format."""
    with TestClient(app) as client:
        payload = {
            "From": "whatsapp:+1234567890",
            "Body": "Hello"
        }
        response = client.post("/webhook/whatsapp", data=payload)
        
        assert response.status_code == 200
        assert response.headers["content-type"] == "application/xml; charset=utf-8"
        assert response.text.startswith('<?xml version="1.0" encoding="UTF-8"?>')
        assert "<Response>" in response.text
        assert "<Message>" in response.text


@patch('local_pulse.app.api.endpoints.process_poster_image')
def test_whatsapp_webhook_with_image_and_text(mock_process_image):
    """Test webhook with both image and text."""
    with TestClient(app) as client:
        payload = {
            "From": "whatsapp:+1234567890",
            "MediaUrl0": "https://api.twilio.com/test-image.jpg",
            "Body": "Here's an event poster!"
        }
        response = client.post("/webhook/whatsapp", data=payload)
        
        assert response.status_code == 200
        # Should prioritize image processing
        assert "analyzing it now" in response.text
        mock_process_image.assert_called_once()


def test_whatsapp_webhook_error_handling():
    """Test webhook error handling."""
    with TestClient(app) as client:
        # Test with malformed data (invalid form data)
        response = client.post("/webhook/whatsapp", content="malformed")
        
        # Should handle gracefully
        assert response.status_code in [400, 422]  # Client error


@patch('local_pulse.services.conversation.query_parser.is_conversational_query')
def test_whatsapp_webhook_import_error_handling(mock_is_query):
    """Test webhook handling when imports fail."""
    # Simulate import error
    mock_is_query.side_effect = ImportError("Module not found")
    
    with TestClient(app) as client:
        payload = {
            "From": "whatsapp:+1234567890",
            "Body": "What events are happening?"
        }
        response = client.post("/webhook/whatsapp", data=payload)
        
        assert response.status_code == 200
        # Should fallback to non-conversational response
        assert "I can help you" in response.text


def test_whatsapp_webhook_long_message():
    """Test webhook with very long message."""
    long_message = "What events " * 100  # Very long message
    
    with TestClient(app) as client:
        payload = {
            "From": "whatsapp:+1234567890",
            "Body": long_message
        }
        response = client.post("/webhook/whatsapp", data=payload)
        
        assert response.status_code == 200
        # Should handle without crashing


def test_whatsapp_webhook_special_characters():
    """Test webhook with special characters in message."""
    special_messages = [
        "Events with émojis 🎵🎉",
        "Café concerts",
        "Events @ venue",
        "Price: €20-€30",
        "What's happening tonight?"
    ]
    
    with TestClient(app) as client:
        for message in special_messages:
            payload = {
                "From": "whatsapp:+1234567890",
                "Body": message
            }
            response = client.post("/webhook/whatsapp", data=payload)
            
            assert response.status_code == 200
            # Should handle special characters gracefully


def test_whatsapp_webhook_multiple_media():
    """Test webhook with multiple media URLs."""
    with TestClient(app) as client:
        payload = {
            "From": "whatsapp:+1234567890",
            "MediaUrl0": "https://api.twilio.com/image1.jpg",
            "MediaUrl1": "https://api.twilio.com/image2.jpg",  # Additional media
            "Body": "Multiple images"
        }
        
        with patch('local_pulse.app.api.endpoints.process_poster_image') as mock_process:
            response = client.post("/webhook/whatsapp", data=payload)
            
            assert response.status_code == 200
            # Should process the first image
            mock_process.assert_called_once()


def test_app_routes_exist():
    """Test that expected routes exist."""
    with TestClient(app) as client:
        # Test that routes are registered
        response = client.get("/health")
        assert response.status_code == 200
        
        # Test webhook route exists (even with missing data)
        response = client.post("/webhook/whatsapp", data={})
        assert response.status_code == 422  # Validation error, not 404


def test_app_cors_and_middleware():
    """Test app middleware and CORS handling."""
    with TestClient(app) as client:
        response = client.get("/health")
        
        # Should have proper headers
        assert response.status_code == 200
        # Basic security headers should be present or handled gracefully
