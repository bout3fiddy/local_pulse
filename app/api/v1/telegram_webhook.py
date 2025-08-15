"""
Telegram Webhook API Endpoint

This module provides the secure webhook endpoint for receiving updates from
Telegram servers. It validates incoming requests and processes them through
the bot application.
"""

import logging
from typing import Any, Dict

from fastapi import APIRouter, HTTPException, Request, Response, Path
from telegram import Update

from ...core.config import get_settings
from ...bots.telegram_bot import get_bot_application

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/webhook/{secret_token}")
async def telegram_webhook(
    secret_token: str = Path(..., description="Secret token for webhook security"),
    request: Request = None
) -> Response:
    """
    Secure webhook endpoint for Telegram bot updates.
    
    This endpoint receives POST requests from Telegram servers containing user
    interactions (messages, commands, etc.). It validates the secret token for
    security and processes valid updates through the bot application.
    
    Args:
        secret_token: Secret token from URL path for security validation
        request: FastAPI request object containing the update data
        
    Returns:
        Empty 200 response to acknowledge receipt to Telegram
        
    Raises:
        HTTPException: 403 if secret token is invalid
        HTTPException: 400 if request processing fails
        HTTPException: 500 if bot is not configured
        
    Security:
        The secret_token must exactly match TELEGRAM_SECRET_TOKEN from configuration.
        This prevents unauthorized access to the webhook endpoint.
    """
    try:
        settings = get_settings()
        
        # Validate secret token for security
        if not settings.telegram_secret_token:
            logger.error("Telegram secret token not configured")
            raise HTTPException(
                status_code=500, 
                detail="Telegram bot not properly configured"
            )
        
        if secret_token != settings.telegram_secret_token:
            logger.warning(f"Invalid secret token received: {secret_token[:8]}...")
            raise HTTPException(
                status_code=403, 
                detail="Invalid secret token"
            )
        
        # Get bot application
        application = get_bot_application()
        if not application:
            logger.error("Bot application not available")
            raise HTTPException(
                status_code=500, 
                detail="Bot service unavailable"
            )
        
        # Parse the request body as JSON
        try:
            update_data: Dict[str, Any] = await request.json()
            logger.debug(f"Received update: {update_data.get('update_id', 'unknown')}")
            
        except Exception as e:
            logger.error(f"Failed to parse request JSON: {e}")
            raise HTTPException(
                status_code=400, 
                detail="Invalid JSON in request body"
            )
        
        # Create Update object from the JSON data
        try:
            update = Update.de_json(update_data, application.bot)
            if not update:
                logger.warning("Failed to create Update object from JSON")
                raise HTTPException(
                    status_code=400, 
                    detail="Invalid update format"
                )
            
        except Exception as e:
            logger.error(f"Failed to create Update object: {e}")
            raise HTTPException(
                status_code=400, 
                detail="Invalid update data"
            )
        
        # Process the update through the bot application
        try:
            await application.process_update(update)
            logger.debug(f"Successfully processed update {update.update_id}")
            
        except Exception as e:
            logger.error(f"Error processing update {update.update_id}: {e}")
            # Don't raise an exception here - we still want to return 200 to Telegram
            # The error has been logged and the user will receive an error message
        
        # Return empty 200 response to acknowledge receipt
        return Response(status_code=200)
        
    except HTTPException:
        # Re-raise HTTP exceptions (they have the correct status codes)
        raise
        
    except Exception as e:
        logger.error(f"Unexpected error in webhook endpoint: {e}")
        raise HTTPException(
            status_code=500, 
            detail="Internal server error"
        )


@router.get("/webhook/status")
async def webhook_status() -> Dict[str, Any]:
    """
    Get the status of the Telegram webhook configuration.
    
    This endpoint provides information about the current webhook setup,
    useful for debugging and monitoring.
    
    Returns:
        Dictionary containing webhook status information
    """
    try:
        settings = get_settings()
        application = get_bot_application()
        
        # Check configuration status
        config_status = {
            "bot_token_configured": bool(settings.telegram_bot_token),
            "secret_token_configured": bool(settings.telegram_secret_token),
            "webhook_url_configured": bool(settings.base_webhook_url),
            "fully_configured": settings.telegram_bot_enabled
        }
        
        # Check application status
        app_status = {
            "application_available": application is not None,
            "bot_ready": False
        }
        
        if application:
            try:
                # Try to get bot info to verify it's working
                bot_info = await application.bot.get_me()
                app_status["bot_ready"] = True
                app_status["bot_username"] = bot_info.username
                app_status["bot_name"] = bot_info.first_name
            except Exception as e:
                logger.warning(f"Bot not ready: {e}")
                app_status["bot_error"] = str(e)
        
        # Get webhook info if possible
        webhook_info = {}
        if application and settings.telegram_bot_enabled:
            try:
                webhook = await application.bot.get_webhook_info()
                webhook_info = {
                    "webhook_url": webhook.url,
                    "has_custom_certificate": webhook.has_custom_certificate,
                    "pending_update_count": webhook.pending_update_count,
                    "last_error_date": webhook.last_error_date.isoformat() if webhook.last_error_date else None,
                    "last_error_message": webhook.last_error_message,
                    "max_connections": webhook.max_connections,
                    "allowed_updates": webhook.allowed_updates
                }
            except Exception as e:
                logger.warning(f"Failed to get webhook info: {e}")
                webhook_info["error"] = str(e)
        
        return {
            "status": "ok",
            "configuration": config_status,
            "application": app_status,
            "webhook": webhook_info
        }
        
    except Exception as e:
        logger.error(f"Error getting webhook status: {e}")
        return {
            "status": "error",
            "error": str(e)
        }


@router.post("/webhook/test")
async def test_webhook() -> Dict[str, Any]:
    """
    Test endpoint to verify webhook functionality.
    
    This endpoint can be used to test that the webhook processing pipeline
    is working correctly without sending actual Telegram updates.
    
    Returns:
        Test result information
    """
    try:
        settings = get_settings()
        
        if not settings.telegram_bot_enabled:
            return {
                "status": "disabled",
                "message": "Telegram bot not fully configured"
            }
        
        application = get_bot_application()
        if not application:
            return {
                "status": "error",
                "message": "Bot application not available"
            }
        
        # Try to get bot info as a connectivity test
        try:
            bot_info = await application.bot.get_me()
            return {
                "status": "ok",
                "message": "Webhook test successful",
                "bot_info": {
                    "username": bot_info.username,
                    "name": bot_info.first_name,
                    "id": bot_info.id
                }
            }
        except Exception as e:
            return {
                "status": "error",
                "message": f"Bot connectivity test failed: {e}"
            }
        
    except Exception as e:
        logger.error(f"Error in webhook test: {e}")
        return {
            "status": "error",
            "message": str(e)
        }
