"""
Main FastAPI application for Local Pulse WhatsApp integration.

This module provides the web server endpoints for receiving WhatsApp messages
and processing event poster images.
"""

import logging
import atexit
from fastapi import FastAPI, Form, Response, BackgroundTasks, HTTPException
from twilio.twiml.messaging_response import MessagingResponse

from . import tasks
from .railway_config import setup_railway_environment, cleanup_railway_temp_files

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Setup Railway environment and store temp file reference for cleanup
_railway_gcp_auth_file = setup_railway_environment()

# Register cleanup function for graceful shutdown
def cleanup_on_exit():
    """Clean up Railway temporary files on application exit."""
    cleanup_railway_temp_files(_railway_gcp_auth_file)

atexit.register(cleanup_on_exit)

app = FastAPI(
    title="Local Pulse WhatsApp Bot",
    description="Receives event posters from WhatsApp and extracts event data.",
    version="1.0.0"
)


@app.get("/health", status_code=200)
def health_check():
    """
    Health check endpoint for monitoring service availability.
    
    Returns:
        dict: Status response indicating service health
    """
    return {"status": "ok"}


@app.post("/webhook/whatsapp")
def whatsapp_webhook(
    background_tasks: BackgroundTasks,
    From: str = Form(...),
    MediaUrl0: str = Form(None),
    Body: str = Form(None)
):
    """
    Handle incoming WhatsApp messages from Twilio.
    
    Acknowledges receipt and triggers background processing for images.
    For text messages, provides instructions.
    
    Args:
        background_tasks: FastAPI background tasks handler
        From: Sender's WhatsApp number (e.g., "whatsapp:+1234567890")
        MediaUrl0: URL of the first media attachment (if any)
        Body: Text content of the message (if any)
        
    Returns:
        Response: TwiML response for Twilio
    """
    logger.info(f"📱 Received WhatsApp message from {From}")
    
    response = MessagingResponse()
    
    try:
        if MediaUrl0:
            # Image received - start processing
            logger.info(f"🖼️ Image received from {From}: {MediaUrl0}")
            response.message(
                "Thanks for the poster! 🎉 I'm analyzing it now and will send the results shortly. "
                "This usually takes 10-30 seconds."
            )
            
            # Add background task for processing
            background_tasks.add_task(tasks.process_poster_image, MediaUrl0, From)
            
        elif Body:
            # Text message received - provide instructions
            logger.info(f"💬 Text message from {From}: {Body[:50]}...")
            
            if any(greeting in Body.lower() for greeting in ['hello', 'hi', 'hey', 'start']):
                response.message(
                    "Hello! 👋 I'm your Local Pulse assistant.\n\n"
                    "Send me a photo of an event poster and I'll extract all the event details for you!\n\n"
                    "I can find:\n"
                    "🎵 Event names & artists\n"
                    "📍 Venues & locations\n" 
                    "📅 Dates & times\n"
                    "💰 Ticket prices\n"
                    "📞 Contact information\n\n"
                    "Just snap a photo and send it my way!"
                )
            else:
                response.message(
                    "Please send me a photo of an event poster to analyze. "
                    "I can extract event details like venue, date, time, and ticket information!"
                )
        else:
            # No media or text
            response.message(
                "Please send me a photo of an event poster to analyze, "
                "or say 'hello' for instructions!"
            )
            
    except Exception as e:
        logger.error(f"❌ Error processing webhook from {From}: {e}")
        response.message(
            "Sorry, I encountered an error. Please try again or contact support if the problem persists."
        )
    
    # Return TwiML response
    return Response(content=str(response), media_type="application/xml")
