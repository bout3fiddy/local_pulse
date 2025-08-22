"""
Twilio services integration for Local Pulse WhatsApp functionality.

This module provides functionality for interacting with Twilio services,
including WhatsApp message sending and media handling.
"""

import logging
from twilio.rest import Client as TwilioClient
from ..core.config import settings

logger = logging.getLogger(__name__)


def get_twilio_client() -> TwilioClient:
    """
    Get configured Twilio client.
        
    Returns:
        TwilioClient: Configured Twilio client instance
    """
    return TwilioClient(
        settings.TWILIO_ACCOUNT_SID,
        settings.TWILIO_AUTH_TOKEN
    )


def send_whatsapp_message(message: str, to: str, from_number: str = "whatsapp:+14155238886") -> str:
    """
    Send a WhatsApp message via Twilio.
    
    Args:
        message: Message content to send
        to: Recipient WhatsApp number (e.g., "whatsapp:+1234567890")
        from_number: Sender WhatsApp number (defaults to sandbox number)
        
    Returns:
        str: Message SID from Twilio
        
    Raises:
        Exception: If message sending fails
    """
    try:
        client = get_twilio_client()
        
        message_obj = client.messages.create(
            body=message,
            to=to,
            from_=from_number
        )
        
        logger.info(f"✅ WhatsApp message sent to {to}, SID: {message_obj.sid}")
        return message_obj.sid
        
    except Exception as e:
        logger.error(f"❌ Failed to send WhatsApp message to {to}: {e}")
        raise
