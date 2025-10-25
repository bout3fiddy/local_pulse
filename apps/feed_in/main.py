"""
Feed In Service - Telegram Implementation

Purpose:
    FastAPI service that receives Telegram webhook updates,
    filters images, and forwards them to the ingestion API.
"""

import logging
import os
from typing import Dict, Any

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse

from apps.feed_in.config import get_config
from apps.feed_in.webhook import TelegramWebhookHandler

# Delay configuration until needed to support testing
logger = logging.getLogger(__name__)

# Create FastAPI app
app = FastAPI(
    title="Local Pulse Telegram Bot",
    description="Webhook service for receiving images from Telegram bot",
    version="1.0.0"
)

# Initialize webhook handler (lazily)
_webhook_handler = None


def get_webhook_handler() -> TelegramWebhookHandler:
    """
    Get or create webhook handler instance.
    
    @return: Webhook handler
    @rtype: TelegramWebhookHandler
    """
    global _webhook_handler
    if _webhook_handler is None:
        _webhook_handler = TelegramWebhookHandler()
    return _webhook_handler


@app.on_event("startup")
async def startup():
    """
    Initialize service on startup.
    
    Automatically sets webhook URL if WEBHOOK_URL is provided or
    can be detected from Cloud Run environment.
    """
    # Initialize configuration and logging
    config = get_config()
    logging.basicConfig(
        level=getattr(logging, config.LOG_LEVEL),
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    logger.info("🚀 Starting Feed In Service (Telegram implementation)")
    
    # Validate configuration
    try:
        config.validate()
        logger.info("✅ Configuration validated")
    except ValueError as e:
        logger.error(f"❌ Configuration error: {e}")
        raise
    
    # Auto-detect webhook URL from Cloud Run
    webhook_url = config.WEBHOOK_URL
    
    if not webhook_url:
        # Try to construct from Cloud Run service URL
        service_url = os.getenv("K_SERVICE")
        if service_url:
            # In Cloud Run, construct URL from service name and region
            project_id = "localpulse-469114"
            region = "europe-west1"
            service_name = os.getenv("K_SERVICE")
            webhook_url = f"https://{service_name}-940133235587.{region}.run.app/webhook"
            logger.info(f"🔍 Auto-detected webhook URL: {webhook_url}")
    
    # Set webhook if URL is available
    handler = get_webhook_handler()
    if webhook_url:
        success = handler.set_webhook(webhook_url)
        if success:
            logger.info(f"✅ Webhook configured: {webhook_url}")
        else:
            logger.warning(f"⚠️  Failed to set webhook, will retry on next deployment")
    else:
        logger.warning(
            "⚠️  No webhook URL configured. "
            "Set WEBHOOK_URL environment variable to enable webhook."
        )
    
    # Log webhook info
    webhook_info = handler.get_webhook_info()
    if webhook_info:
        logger.info(f"📊 Current webhook: {webhook_info.get('url', 'none')}")
        logger.info(f"📊 Pending updates: {webhook_info.get('pending_update_count', 0)}")


@app.post("/webhook")
async def webhook(request: Request):
    """
    Telegram webhook endpoint.
    
    Receives updates from Telegram, filters for images,
    and forwards them to the ingestion API.
    
    @param request: FastAPI request object
    @type request: Request
    
    @return: Empty 200 OK response (Telegram requirement)
    @rtype: Response
    """
    try:
        # Get update data
        update = await request.json()
        
        # Log sanitized update info
        update_id = update.get("update_id")
        message = update.get("message", {})
        chat_id = message.get("chat", {}).get("id")
        has_photo = bool(message.get("photo"))
        
        logger.info(
            f"📨 Webhook update: "
            f"update_id={update_id}, "
            f"chat_id={chat_id}, "
            f"has_photo={has_photo}"
        )
        
        # Handle update asynchronously
        handler = get_webhook_handler()
        await handler.handle_update(update)
        
        # Always return 200 OK to Telegram (prevents retries)
        return Response(status_code=200)
        
    except Exception as e:
        logger.error(f"Error processing webhook: {e}", exc_info=True)
        # Still return 200 OK to prevent Telegram retries
        return Response(status_code=200)


@app.get("/health")
async def health():
    """
    Health check endpoint.
    
    @return: Health status
    @rtype: Dict[str, Any]
    """
    return JSONResponse(
        status_code=200,
        content={
            "status": "healthy",
            "service": "feed-in",
            "implementation": "telegram",
            "version": "1.0.0"
        }
    )


@app.get("/")
async def root():
    """
    Root endpoint with service information.
    
    @return: Service info
    @rtype: Dict[str, Any]
    """
    handler = get_webhook_handler()
    webhook_info = handler.get_webhook_info()
    
    return {
        "service": "Local Pulse Feed In Service",
        "implementation": "Telegram Bot",
        "version": "1.0.0",
        "status": "running",
        "webhook": {
            "url": webhook_info.get("url") if webhook_info else None,
            "configured": bool(webhook_info and webhook_info.get("url"))
        },
        "endpoints": {
            "webhook": "POST /webhook",
            "health": "GET /health"
        }
    }


if __name__ == "__main__":
    import uvicorn
    cfg = get_config()
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=cfg.PORT,
        log_level=cfg.LOG_LEVEL.lower()
    )

