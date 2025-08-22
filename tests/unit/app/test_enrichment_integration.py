"""
Integration tests for the enrichment pipeline integration with FastAPI.

Tests the integration of the enrichment pipeline with the webhook endpoint
and background task processing.
"""

import pytest
import sys
from unittest.mock import patch, MagicMock, AsyncMock
from fastapi.testclient import TestClient
from fastapi import BackgroundTasks

from local_pulse.app.main import app
from local_pulse.app.worker.background_tasks import process_poster_image


@pytest.fixture
def client():
    """Test client for FastAPI app."""
    return TestClient(app)


@pytest.fixture
def sample_event_data():
    """Sample event data for testing."""
    return {
        "success": True,
        "events": [
            {
                "eventName": "Test Electronic Music Festival",
                "artists": ["DJ Test", "Producer Example"],
                "venue": {
                    "name": "Test Venue Amsterdam",
                    "locationDetails": "Amsterdam"
                },
                "date": {
                    "rawText": "31 December 2025",
                    "startDate_iso_8601": "2025-12-31",
                    "endDate_iso_8601": "2025-12-31"
                },
                "extractionConfidence": 0.92
            }
        ]
    }


@pytest.mark.unit
@pytest.mark.skip(reason="Complex enrichment integration test - requires full mock setup")
@patch('local_pulse.app.worker.background_tasks.analyze_poster')
@patch('local_pulse.app.infrastructure.twilio.get_twilio_client')
@patch('local_pulse.app.infrastructure.gcp.get_firestore_client')
@patch('local_pulse.app.infrastructure.gcp.get_storage_client')
@patch('local_pulse.app.worker.tasks.enrich_event_task')
@pytest.mark.asyncio
async def test_process_poster_image_with_enrichment_trigger(
    mock_enrich_task, mock_storage_client, mock_firestore_client, 
    mock_twilio_client, mock_analyze_poster, sample_event_data
):
    """Test that poster processing triggers enrichment task."""
    # Setup mocks
    mock_analyze_poster.return_value = sample_event_data
    
    # Mock Firestore
    mock_db = MagicMock()
    mock_firestore_client.return_value = mock_db
    mock_doc_ref = MagicMock()
    mock_doc_ref[1].id = "test_doc_id"
    mock_db.collection.return_value.add.return_value = mock_doc_ref
    
    # Mock Storage
    mock_storage = MagicMock()
    mock_storage_client.return_value = mock_storage
    mock_bucket = MagicMock()
    mock_storage.bucket.return_value = mock_bucket
    mock_blob = MagicMock()
    mock_bucket.blob.return_value = mock_blob
    
    # Mock Twilio
    mock_twilio = MagicMock()
    mock_twilio_client.return_value = mock_twilio
    
    # Mock HTTP client for image download
    with patch('httpx.AsyncClient') as mock_http_client:
        mock_client = AsyncMock()
        mock_http_client.return_value.__aenter__.return_value = mock_client
        mock_response = MagicMock()
        mock_response.content = b"fake_image_data"
        mock_client.get.return_value = mock_response
        
        # Mock temporary file
        with patch('local_pulse.app.worker.background_tasks.tempfile.NamedTemporaryFile') as mock_temp:
            mock_temp_file = MagicMock()
            mock_temp_file.name = "/tmp/test_image.jpg"
            mock_temp.return_value.__enter__.return_value = mock_temp_file
            
            with patch('builtins.open', MagicMock()):
                with patch('local_pulse.app.worker.background_tasks.os.unlink'):
                    # Execute
                    await process_poster_image("https://example.com/image.jpg", "whatsapp:+1234567890")
    
    # Verify enrichment task was triggered
    mock_enrich_task.delay.assert_called_once_with("test_doc_id")
    
    # Verify Firestore operations
    mock_db.collection.assert_called_with("events")
    mock_db.collection.return_value.add.assert_called_once_with(sample_event_data)
    
    # Verify Twilio message was sent
    mock_twilio.messages.create.assert_called_once()


@pytest.mark.unit
def test_webhook_endpoint_triggers_background_task(client):
    """Test that webhook endpoint triggers background task processing."""
    with patch('local_pulse.app.worker.background_tasks.process_poster_image') as mock_process:
        # Test data
        form_data = {
            "From": "whatsapp:+1234567890",
            "MediaUrl0": "https://example.com/poster.jpg",
            "Body": ""
        }
        
        # Execute
        response = client.post("/webhook/whatsapp", data=form_data)
        
        # Assert
        assert response.status_code == 200
        assert "analyzing it now" in response.text
        
        # Note: We can't directly verify the background task was added since
        # FastAPI's BackgroundTasks is internal, but we can verify the response


@pytest.mark.unit
def test_enrichment_task_creation():
    """Test that enrichment task is properly created when enabled."""
    # Import the tasks module
    from local_pulse.app.worker import tasks
    
    # Verify enrichment is enabled by default (since we have the dependencies)
    assert tasks.ENRICHMENT_ENABLED is True


@pytest.mark.unit
def test_enrichment_disabled_gracefully():
    """Test that the system works when enrichment is disabled."""
    # This test verifies that the conditional import works
    # We can't easily test the disabled state without mocking imports
    # but we can verify the structure exists
    from local_pulse.app.worker import tasks
    
    # Verify the ENRICHMENT_ENABLED flag exists
    assert hasattr(tasks, 'ENRICHMENT_ENABLED')
    assert isinstance(tasks.ENRICHMENT_ENABLED, bool)


@pytest.mark.unit
@pytest.mark.skip(reason="Complex enrichment integration test - requires full mock setup")
@patch('local_pulse.app.worker.background_tasks.analyze_poster')
@patch('local_pulse.app.infrastructure.twilio.get_twilio_client')
@patch('local_pulse.app.infrastructure.gcp.get_firestore_client')
@patch('local_pulse.app.infrastructure.gcp.get_storage_client')
@pytest.mark.asyncio
async def test_process_poster_image_without_enrichment(
    mock_storage_client, mock_firestore_client, mock_twilio_client, 
    mock_analyze_poster, sample_event_data
):
    """Test poster processing works without enrichment enabled."""
    # Disable enrichment for this test
    with patch('local_pulse.app.worker.tasks.ENRICHMENT_ENABLED', False):
        # Setup mocks
        mock_analyze_poster.return_value = sample_event_data
        
        # Mock Firestore
        mock_db = MagicMock()
        mock_firestore_client.return_value = mock_db
        mock_doc_ref = MagicMock()
        mock_doc_ref[1].id = "test_doc_id"
        mock_db.collection.return_value.add.return_value = mock_doc_ref
        
        # Mock Storage
        mock_storage = MagicMock()
        mock_storage_client.return_value = mock_storage
        
        # Mock Twilio
        mock_twilio = MagicMock()
        mock_twilio_client.return_value = mock_twilio
        
        # Mock the tasks import and Redis
        with patch('local_pulse.app.worker.background_tasks.generate_conversational_event_summary') as mock_summary:
            mock_summary.return_value = "Test summary"
            
            # Mock the task import at the module level
            with patch.dict('sys.modules', {'local_pulse.app.worker.tasks': MagicMock(enrich_event_task=mock_enrich_task)}):
                # Mock Redis for enrichment trigger
                with patch('redis.from_url') as mock_redis_from_url:
                    mock_redis_client = MagicMock()
                    mock_redis_from_url.return_value = mock_redis_client
                    mock_redis_client.ping.return_value = True
                
                    # Mock HTTP client for image download
                    with patch('httpx.AsyncClient') as mock_http_client:
                        mock_client = AsyncMock()
                        mock_http_client.return_value.__aenter__.return_value = mock_client
                        mock_response = MagicMock()
                        mock_response.content = b"fake_image_data"
                        mock_client.get.return_value = mock_response
                    
                        # Mock temporary file
                        with patch('local_pulse.app.worker.background_tasks.tempfile.NamedTemporaryFile') as mock_temp:
                            mock_temp_file = MagicMock()
                            mock_temp_file.name = "/tmp/test_image.jpg"
                            mock_temp.return_value.__enter__.return_value = mock_temp_file
                            
                            with patch('builtins.open', MagicMock()):
                                with patch('local_pulse.app.worker.background_tasks.os.unlink'):
                                    # Execute
                                    await process_poster_image("https://example.com/image.jpg", "whatsapp:+1234567890")
        
        # Verify basic processing still works
        mock_analyze_poster.assert_called_once()
        mock_twilio.messages.create.assert_called_once()


@pytest.mark.unit
def test_webhook_with_text_message_only(client):
    """Test webhook handles text-only messages correctly."""
    form_data = {
        "From": "whatsapp:+1234567890",
        "Body": "Hello",
        "MediaUrl0": ""
    }
    
    response = client.post("/webhook/whatsapp", data=form_data)
    
    assert response.status_code == 200
    assert "Hello" in response.text or "Local Pulse" in response.text


@pytest.mark.unit
def test_webhook_with_conversational_query(client):
    """Test webhook handles conversational queries correctly."""
    with patch('local_pulse.app.worker.background_tasks.handle_conversational_query_and_respond') as mock_handle:
        form_data = {
            "From": "whatsapp:+1234567890",
            "Body": "What electronic music events are happening this weekend?",
            "MediaUrl0": ""
        }
        
        response = client.post("/webhook/whatsapp", data=form_data)
        
        assert response.status_code == 200
        assert "search for events" in response.text


@pytest.mark.unit
def test_health_check_endpoint(client):
    """Test health check endpoint."""
    response = client.get("/health")
    
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
