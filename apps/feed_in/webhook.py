"""
Feed In Webhook Handler - Telegram Implementation

Purpose:
    Handle incoming Telegram webhook updates, filter images,
    download and forward to ingestion API, send confirmations.
"""

import io
import logging
import tempfile
from typing import Dict, Any, Optional

import requests

from apps.feed_in.config import get_config

logger = logging.getLogger(__name__)


class TelegramWebhookHandler:
    """
    Handler for Telegram webhook updates.
    
    @ivar config: Configuration instance
    @type config: Config
    
    @ivar session: HTTP session for API calls
    @type session: requests.Session
    """
    
    def __init__(self):
        """Initialize webhook handler."""
        self.config = get_config()
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'LocalPulse-TelegramBot/1.0'
        })
    
    async def handle_update(self, update: Dict[str, Any]) -> bool:
        """
        Handle incoming Telegram update.
        
        @param update: Telegram update object
        @type update: Dict[str, Any]
        
        @return: True if processed successfully, False otherwise
        @rtype: bool
        """
        try:
            # Extract message
            message = update.get("message")
            if not message:
                logger.debug("Update has no message field, ignoring")
                return False
            
            # Check if message contains photo
            photos = message.get("photo")
            if not photos:
                logger.debug("Message has no photo, ignoring")
                return False
            
            # Get chat ID for sending confirmation
            chat_id = message.get("chat", {}).get("id")
            if not chat_id:
                logger.warning("Message has no chat ID")
                return False
            
            logger.info(f"📸 Received photo from chat_id={chat_id}")
            
            # Get largest photo (last in array)
            largest_photo = photos[-1]
            file_id = largest_photo.get("file_id")
            
            if not file_id:
                logger.error("Photo has no file_id")
                return False
            
            # Download image from Telegram
            image_data = self._download_telegram_file(file_id)
            if not image_data:
                logger.error(f"Failed to download file_id={file_id}")
                self._send_error_message(chat_id)
                return False
            
            # Forward to ingestion API
            success = self._forward_to_ingestion(image_data, chat_id)
            
            if success:
                self._send_confirmation(chat_id)
                logger.info(f"✅ Successfully processed image from chat_id={chat_id}")
            else:
                self._send_error_message(chat_id)
                logger.error(f"❌ Failed to process image from chat_id={chat_id}")
            
            return success
            
        except Exception as e:
            logger.error(f"Error handling update: {e}", exc_info=True)
            # Never crash on webhook errors - Telegram expects 200 OK
            return False
    
    def _download_telegram_file(self, file_id: str) -> Optional[bytes]:
        """
        Download file from Telegram servers.
        
        @param file_id: Telegram file ID
        @type file_id: str
        
        @return: File data as bytes, or None if failed
        @rtype: Optional[bytes]
        """
        try:
            # Get file path
            response = self.session.get(
                f"{self.config.telegram_api_base_url}/getFile",
                params={"file_id": file_id},
                timeout=10
            )
            response.raise_for_status()
            
            result = response.json()
            if not result.get("ok"):
                logger.error(f"getFile failed: {result}")
                return None
            
            file_path = result.get("result", {}).get("file_path")
            if not file_path:
                logger.error("No file_path in getFile response")
                return None
            
            # Download file
            file_url = f"https://api.telegram.org/file/bot{self.config.TELEGRAM_BOT_TOKEN}/{file_path}"
            response = self.session.get(file_url, timeout=30)
            response.raise_for_status()
            
            logger.info(f"📥 Downloaded {len(response.content)} bytes from Telegram")
            return response.content
            
        except requests.exceptions.RequestException as e:
            logger.error(f"Failed to download Telegram file: {e}", exc_info=True)
            return None
        except Exception as e:
            logger.error(f"Unexpected error downloading file: {e}", exc_info=True)
            return None
    
    def _forward_to_ingestion(self, image_data: bytes, chat_id: int) -> bool:
        """
        Forward image to ingestion API.
        
        @param image_data: Image file data
        @type image_data: bytes
        
        @param chat_id: Telegram chat ID (for logging)
        @type chat_id: int
        
        @return: True if successful, False otherwise
        @rtype: bool
        """
        try:
            # Prepare multipart form data
            files = {
                'file': ('image.jpg', io.BytesIO(image_data), 'image/jpeg')
            }
            
            # Send to ingestion API (use /upload for full pipeline with vision)
            ingestion_url = f"{self.config.INGESTION_API_URL}/api/v1/upload"
            logger.info(f"🚀 Forwarding to ingestion API: {ingestion_url}")
            
            response = self.session.post(
                ingestion_url,
                files=files,
                timeout=60  # Allow time for ML processing
            )
            
            if response.status_code == 200:
                result = response.json()
                logger.info(
                    f"✅ Ingestion API response: "
                    f"accepted={result.get('accepted')}, "
                    f"is_event_poster={result.get('is_event_poster')}"
                )
                return True
            else:
                logger.error(
                    f"❌ Ingestion API error: "
                    f"status={response.status_code}, "
                    f"response={response.text}"
                )
                return False
                
        except requests.exceptions.Timeout:
            logger.error("Ingestion API request timed out", exc_info=True)
            return False
        except requests.exceptions.RequestException as e:
            logger.error(f"Failed to forward to ingestion API: {e}", exc_info=True)
            return False
        except Exception as e:
            logger.error(f"Unexpected error forwarding to ingestion: {e}", exc_info=True)
            return False
    
    def _send_confirmation(self, chat_id: int) -> None:
        """
        Send confirmation message to user.
        
        @param chat_id: Telegram chat ID
        @type chat_id: int
        """
        try:
            message = (
                "✅ Image received! Processing will take about a minute. "
                "Check back soon."
            )
            
            response = self.session.post(
                f"{self.config.telegram_api_base_url}/sendMessage",
                json={
                    "chat_id": chat_id,
                    "text": message
                },
                timeout=10
            )
            
            if response.status_code == 200:
                logger.info(f"📤 Sent confirmation to chat_id={chat_id}")
            else:
                logger.warning(
                    f"Failed to send confirmation: "
                    f"status={response.status_code}, "
                    f"response={response.text}"
                )
                
        except Exception as e:
            # Don't fail the whole operation if confirmation fails
            logger.warning(f"Failed to send confirmation message: {e}")
    
    def _send_error_message(self, chat_id: int) -> None:
        """
        Send error message to user.
        
        @param chat_id: Telegram chat ID
        @type chat_id: int
        """
        try:
            message = (
                "❌ Sorry, there was an error processing your image. "
                "Please try again later."
            )
            
            response = self.session.post(
                f"{self.config.telegram_api_base_url}/sendMessage",
                json={
                    "chat_id": chat_id,
                    "text": message
                },
                timeout=10
            )
            
            if response.status_code == 200:
                logger.info(f"📤 Sent error message to chat_id={chat_id}")
            else:
                logger.warning(
                    f"Failed to send error message: "
                    f"status={response.status_code}"
                )
                
        except Exception as e:
            logger.warning(f"Failed to send error message: {e}")
    
    def set_webhook(self, webhook_url: str) -> bool:
        """
        Set Telegram webhook URL.
        
        @param webhook_url: Public webhook URL
        @type webhook_url: str
        
        @return: True if successful, False otherwise
        @rtype: bool
        """
        try:
            logger.info(f"🔗 Setting webhook URL: {webhook_url}")
            
            response = self.session.post(
                f"{self.config.telegram_api_base_url}/setWebhook",
                json={
                    "url": webhook_url,
                    "allowed_updates": ["message"],  # Only receive messages
                    "drop_pending_updates": True  # Ignore old updates
                },
                timeout=10
            )
            
            result = response.json()
            
            if result.get("ok"):
                logger.info(f"✅ Webhook set successfully: {result.get('description')}")
                return True
            else:
                logger.error(f"❌ Failed to set webhook: {result}")
                return False
                
        except Exception as e:
            logger.error(f"Error setting webhook: {e}", exc_info=True)
            return False
    
    def get_webhook_info(self) -> Optional[Dict[str, Any]]:
        """
        Get current webhook information.
        
        @return: Webhook info or None if failed
        @rtype: Optional[Dict[str, Any]]
        """
        try:
            response = self.session.get(
                f"{self.config.telegram_api_base_url}/getWebhookInfo",
                timeout=10
            )
            
            result = response.json()
            
            if result.get("ok"):
                return result.get("result")
            else:
                logger.error(f"Failed to get webhook info: {result}")
                return None
                
        except Exception as e:
            logger.error(f"Error getting webhook info: {e}", exc_info=True)
            return None

