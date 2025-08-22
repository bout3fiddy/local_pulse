"""
Unit tests for Twilio media download authentication.

Tests the fix for 401 Unauthorized errors when downloading WhatsApp media.
"""

import pytest
from unittest.mock import patch, MagicMock, AsyncMock

from local_pulse.app.worker.background_tasks import process_poster_image


@pytest.mark.unit
@patch('local_pulse.app.worker.background_tasks.analyze_poster')
@patch('local_pulse.app.infrastructure.twilio.get_twilio_client')
@patch('local_pulse.app.infrastructure.gcp.get_firestore_client')
@patch('local_pulse.app.infrastructure.gcp.get_storage_client')
@patch('httpx.AsyncClient')
@pytest.mark.asyncio
async def test_twilio_media_download_with_auth(
    mock_http_client_class, mock_storage_client, mock_firestore_client, 
    mock_twilio_client, mock_analyze_poster
):
    """Test that Twilio media download uses proper authentication."""
    
    # Setup mocks
    mock_analyze_poster.return_value = {
        "success": True,
        "events": [{"eventName": "Test Event"}]
    }
    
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
    
    # Mock HTTP client for media download
    mock_http_client = AsyncMock()
    mock_http_client_class.return_value.__aenter__.return_value = mock_http_client
    
    # Mock successful authenticated response
    mock_response = MagicMock()
    mock_response.content = b"fake_image_data"
    mock_http_client.get.return_value = mock_response
    
    # Mock temporary file
    with patch('local_pulse.app.worker.background_tasks.tempfile.NamedTemporaryFile') as mock_temp:
        mock_temp_file = MagicMock()
        mock_temp_file.name = "/tmp/test_image.jpg"
        mock_temp.return_value.__enter__.return_value = mock_temp_file
        
        with patch('builtins.open', MagicMock()):
            with patch('local_pulse.app.worker.background_tasks.os.unlink'):
                # Execute
                await process_poster_image("https://api.twilio.com/test/media/url", "whatsapp:+1234567890")
    
    # Verify authentication was used
    mock_http_client.get.assert_called_once()
    call_args = mock_http_client.get.call_args
    
    # Check that auth parameter was passed
    assert 'auth' in call_args[1], "Auth parameter should be passed to HTTP request"
    
    # Verify auth tuple contains Twilio credentials
    auth_tuple = call_args[1]['auth']
    assert len(auth_tuple) == 2, "Auth should be a tuple of (username, password)"
    
    # Check that auth contains actual Twilio credentials (not test values)
    from local_pulse.app.core.config import settings
    assert auth_tuple[0] == settings.TWILIO_ACCOUNT_SID, "First auth element should be Twilio SID"
    assert auth_tuple[1] == settings.TWILIO_AUTH_TOKEN, "Second auth element should be Twilio token"


@pytest.mark.unit
@patch('local_pulse.app.infrastructure.twilio.get_twilio_client')
@patch('httpx.AsyncClient')
@pytest.mark.asyncio
async def test_twilio_media_download_401_error_handling(mock_http_client_class, mock_twilio_client):
    """Test handling of 401 errors in media download."""
    
    # Mock Twilio client
    mock_twilio = MagicMock()
    mock_twilio_client.return_value = mock_twilio
    
    # Mock HTTP client that raises 401
    mock_http_client = AsyncMock()
    mock_http_client_class.return_value.__aenter__.return_value = mock_http_client
    
    # Mock 401 response
    from httpx import HTTPStatusError
    mock_response = MagicMock()
    mock_response.status_code = 401
    mock_response.text = "Unauthorized"
    
    mock_http_client.get.side_effect = HTTPStatusError(
        "401 Unauthorized", 
        request=MagicMock(), 
        response=mock_response
    )
    
    # Execute
    await process_poster_image("https://api.twilio.com/test/media/url", "whatsapp:+1234567890")
    
    # Verify error message was sent to user
    mock_twilio.messages.create.assert_called()
    call_args = mock_twilio.messages.create.call_args[1]
    assert "error" in call_args['body'].lower(), "Error message should be sent to user"


@pytest.mark.unit
def test_twilio_auth_configuration():
    """Test that Twilio authentication is properly configured."""
    from local_pulse.app.core.config import settings
    
    # Verify Twilio credentials are available
    assert hasattr(settings, 'TWILIO_ACCOUNT_SID'), "TWILIO_ACCOUNT_SID should be configured"
    assert hasattr(settings, 'TWILIO_AUTH_TOKEN'), "TWILIO_AUTH_TOKEN should be configured"
    
    # Verify they're not empty (using test values)
    assert settings.TWILIO_ACCOUNT_SID != "", "TWILIO_ACCOUNT_SID should not be empty"
    assert settings.TWILIO_AUTH_TOKEN != "", "TWILIO_AUTH_TOKEN should not be empty"
