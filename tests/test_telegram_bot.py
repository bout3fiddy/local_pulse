"""
Tests for Telegram Bot Service

Purpose:
    Comprehensive tests for webhook handling, image forwarding,
    and message sending functionality.
"""

import io
import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from apps.telegram_bot.config import Config
from apps.telegram_bot.main import app
from apps.telegram_bot.webhook import TelegramWebhookHandler


@pytest.fixture
def test_config():
    """
    Create test configuration.
    
    @return: Test configuration instance
    @rtype: Config
    """
    from apps.telegram_bot.config import Config
    
    with patch.dict('os.environ', {
        'TELEGRAM_BOT_TOKEN': 'test_token_123',
        'INGESTION_API_URL': 'https://test-ingestion.example.com',
        'WEBHOOK_URL': 'https://test-webhook.example.com/webhook'
    }):
        return Config()


@pytest.fixture
def client():
    """
    Create test client.
    
    @return: FastAPI test client
    @rtype: TestClient
    """
    with patch.dict('os.environ', {
        'TELEGRAM_BOT_TOKEN': 'test_token_123',
        'INGESTION_API_URL': 'https://test-ingestion.example.com',
        'WEBHOOK_URL': 'https://test-webhook.example.com/webhook'
    }):
        return TestClient(app)


@pytest.fixture
def webhook_handler(test_config):
    """
    Create webhook handler instance.
    
    @param test_config: Test configuration
    @type test_config: Config
    
    @return: Webhook handler instance
    @rtype: TelegramWebhookHandler
    """
    with patch('apps.telegram_bot.webhook.get_config', return_value=test_config):
        return TelegramWebhookHandler()


class TestConfig:
    """Tests for configuration loading and validation."""
    
    def test_config_loads_required_vars(self, test_config):
        """
        Test that required configuration variables are loaded.
        
        @param test_config: Test configuration
        @type test_config: Config
        """
        assert test_config.TELEGRAM_BOT_TOKEN == 'test_token_123'
        assert test_config.INGESTION_API_URL == 'https://test-ingestion.example.com'
        assert test_config.WEBHOOK_URL == 'https://test-webhook.example.com/webhook'
    
    def test_config_validates_successfully(self, test_config):
        """
        Test that valid configuration passes validation.
        
        @param test_config: Test configuration
        @type test_config: Config
        """
        # Should not raise
        test_config.validate()
    
    def test_config_fails_without_token(self):
        """Test that configuration fails without bot token."""
        with patch.dict('os.environ', {
            'INGESTION_API_URL': 'https://test.example.com'
        }, clear=True):
            with pytest.raises(ValueError, match="TELEGRAM_BOT_TOKEN"):
                Config()
    
    def test_config_fails_without_ingestion_url(self):
        """Test that configuration fails without ingestion URL."""
        with patch.dict('os.environ', {
            'TELEGRAM_BOT_TOKEN': 'test_token'
        }, clear=True):
            with pytest.raises(ValueError, match="INGESTION_API_URL"):
                Config()
    
    def test_telegram_api_base_url(self, test_config):
        """
        Test Telegram API base URL construction.
        
        @param test_config: Test configuration
        @type test_config: Config
        """
        expected = "https://api.telegram.org/bottest_token_123"
        assert test_config.telegram_api_base_url == expected


class TestWebhookEndpoint:
    """Tests for the webhook endpoint."""
    
    @pytest.mark.asyncio
    async def test_webhook_accepts_photo_message(self, client):
        """
        Test that webhook accepts messages with photos.
        
        @param client: FastAPI test client
        @type client: TestClient
        """
        update = {
            "update_id": 123456,
            "message": {
                "message_id": 1,
                "chat": {"id": 789},
                "photo": [
                    {"file_id": "test_file_id", "width": 1280, "height": 720}
                ]
            }
        }
        
        with patch('apps.telegram_bot.main.get_webhook_handler') as mock_get_handler:
            mock_handler = MagicMock()
            mock_handler.handle_update = AsyncMock(return_value=True)
            mock_get_handler.return_value = mock_handler
            
            response = client.post("/webhook", json=update)
            
            assert response.status_code == 200
            mock_handler.handle_update.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_webhook_ignores_text_message(self, client):
        """
        Test that webhook ignores messages without photos.
        
        @param client: FastAPI test client
        @type client: TestClient
        """
        update = {
            "update_id": 123457,
            "message": {
                "message_id": 2,
                "chat": {"id": 789},
                "text": "Hello bot!"
            }
        }
        
        with patch('apps.telegram_bot.main.get_webhook_handler') as mock_get_handler:
            mock_handler = MagicMock()
            mock_handler.handle_update = AsyncMock(return_value=False)
            mock_get_handler.return_value = mock_handler
            
            response = client.post("/webhook", json=update)
            
            assert response.status_code == 200
            mock_handler.handle_update.assert_called_once()
    
    def test_webhook_returns_200_on_error(self, client):
        """
        Test that webhook returns 200 even on errors.
        
        This prevents Telegram from retrying failed updates.
        
        @param client: FastAPI test client
        @type client: TestClient
        """
        with patch('apps.telegram_bot.main.get_webhook_handler') as mock_get_handler:
            mock_handler = MagicMock()
            mock_handler.handle_update = AsyncMock(side_effect=Exception("Test error"))
            mock_get_handler.return_value = mock_handler
            
            response = client.post("/webhook", json={"update_id": 1})
            
            # Should still return 200 OK
            assert response.status_code == 200


class TestWebhookHandler:
    """Tests for webhook handler logic."""
    
    @pytest.mark.asyncio
    async def test_handle_update_with_photo(self, webhook_handler):
        """
        Test handling update with photo.
        
        @param webhook_handler: Webhook handler instance
        @type webhook_handler: TelegramWebhookHandler
        """
        update = {
            "update_id": 123456,
            "message": {
                "chat": {"id": 789},
                "photo": [
                    {"file_id": "test_file_id"}
                ]
            }
        }
        
        # Mock the helper methods
        with patch.object(webhook_handler, '_download_telegram_file') as mock_download, \
             patch.object(webhook_handler, '_forward_to_ingestion') as mock_forward, \
             patch.object(webhook_handler, '_send_confirmation') as mock_confirm:
            
            mock_download.return_value = b'fake_image_data'
            mock_forward.return_value = True
            
            result = await webhook_handler.handle_update(update)
            
            assert result is True
            mock_download.assert_called_once_with("test_file_id")
            mock_forward.assert_called_once()
            mock_confirm.assert_called_once_with(789)
    
    @pytest.mark.asyncio
    async def test_handle_update_without_photo(self, webhook_handler):
        """
        Test handling update without photo.
        
        @param webhook_handler: Webhook handler instance
        @type webhook_handler: TelegramWebhookHandler
        """
        update = {
            "update_id": 123457,
            "message": {
                "chat": {"id": 789},
                "text": "Hello!"
            }
        }
        
        result = await webhook_handler.handle_update(update)
        
        # Should return False (not processed)
        assert result is False
    
    @pytest.mark.asyncio
    async def test_handle_update_download_failure(self, webhook_handler):
        """
        Test handling when file download fails.
        
        @param webhook_handler: Webhook handler instance
        @type webhook_handler: TelegramWebhookHandler
        """
        update = {
            "update_id": 123458,
            "message": {
                "chat": {"id": 789},
                "photo": [{"file_id": "test_file_id"}]
            }
        }
        
        with patch.object(webhook_handler, '_download_telegram_file') as mock_download, \
             patch.object(webhook_handler, '_send_error_message') as mock_error:
            
            mock_download.return_value = None  # Download failed
            
            result = await webhook_handler.handle_update(update)
            
            assert result is False
            mock_error.assert_called_once_with(789)
    
    def test_download_telegram_file_success(self, webhook_handler):
        """
        Test successful file download from Telegram.
        
        @param webhook_handler: Webhook handler instance
        @type webhook_handler: TelegramWebhookHandler
        """
        mock_response_getfile = MagicMock()
        mock_response_getfile.status_code = 200
        mock_response_getfile.json.return_value = {
            "ok": True,
            "result": {"file_path": "photos/file.jpg"}
        }
        
        mock_response_download = MagicMock()
        mock_response_download.status_code = 200
        mock_response_download.content = b'fake_image_data'
        
        with patch.object(webhook_handler.session, 'get') as mock_get:
            mock_get.side_effect = [mock_response_getfile, mock_response_download]
            
            result = webhook_handler._download_telegram_file("test_file_id")
            
            assert result == b'fake_image_data'
            assert mock_get.call_count == 2
    
    def test_forward_to_ingestion_success(self, webhook_handler):
        """
        Test successful forwarding to ingestion API.
        
        @param webhook_handler: Webhook handler instance
        @type webhook_handler: TelegramWebhookHandler
        """
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "accepted": True,
            "is_event_poster": True
        }
        
        with patch.object(webhook_handler.session, 'post', return_value=mock_response):
            result = webhook_handler._forward_to_ingestion(b'fake_image_data', 789)
            
            assert result is True
    
    def test_forward_to_ingestion_failure(self, webhook_handler):
        """
        Test handling of ingestion API failure.
        
        @param webhook_handler: Webhook handler instance
        @type webhook_handler: TelegramWebhookHandler
        """
        mock_response = MagicMock()
        mock_response.status_code = 500
        mock_response.text = "Internal Server Error"
        
        with patch.object(webhook_handler.session, 'post', return_value=mock_response):
            result = webhook_handler._forward_to_ingestion(b'fake_image_data', 789)
            
            assert result is False
    
    def test_send_confirmation(self, webhook_handler):
        """
        Test sending confirmation message.
        
        @param webhook_handler: Webhook handler instance
        @type webhook_handler: TelegramWebhookHandler
        """
        mock_response = MagicMock()
        mock_response.status_code = 200
        
        with patch.object(webhook_handler.session, 'post', return_value=mock_response):
            # Should not raise
            webhook_handler._send_confirmation(789)
    
    def test_set_webhook_success(self, webhook_handler):
        """
        Test successful webhook setup.
        
        @param webhook_handler: Webhook handler instance
        @type webhook_handler: TelegramWebhookHandler
        """
        mock_response = MagicMock()
        mock_response.json.return_value = {
            "ok": True,
            "description": "Webhook was set"
        }
        
        with patch.object(webhook_handler.session, 'post', return_value=mock_response):
            result = webhook_handler.set_webhook("https://example.com/webhook")
            
            assert result is True


class TestHealthEndpoint:
    """Tests for health check endpoint."""
    
    def test_health_endpoint(self, client):
        """
        Test health check endpoint.
        
        @param client: FastAPI test client
        @type client: TestClient
        """
        response = client.get("/health")
        
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert data["service"] == "telegram-bot"
        assert data["version"] == "1.0.0"


class TestRootEndpoint:
    """Tests for root endpoint."""
    
    def test_root_endpoint(self, client):
        """
        Test root endpoint returns service info.
        
        @param client: FastAPI test client
        @type client: TestClient
        """
        with patch('apps.telegram_bot.main.get_webhook_handler') as mock_get_handler:
            mock_handler = MagicMock()
            mock_handler.get_webhook_info.return_value = {"url": "https://example.com/webhook"}
            mock_get_handler.return_value = mock_handler
            
            response = client.get("/")
            
            assert response.status_code == 200
            data = response.json()
            assert data["service"] == "Local Pulse Telegram Bot"
            assert data["version"] == "1.0.0"
            assert "webhook" in data
            assert "endpoints" in data

