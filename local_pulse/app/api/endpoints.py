"""
FastAPI endpoints for Local Pulse WhatsApp integration.

This module contains the web API endpoints that handle HTTP requests
and translate them to core service calls.
"""

import logging
from fastapi import BackgroundTasks, Form, Response
from twilio.twiml.messaging_response import MessagingResponse

from ..worker.background_tasks import process_poster_image, handle_conversational_query_and_respond

logger = logging.getLogger(__name__)


def health_check():
    """
    Health check endpoint for monitoring service availability.
    
    Returns:
        dict: Status response indicating service health
    """
    return {"status": "ok"}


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
            background_tasks.add_task(process_poster_image, MediaUrl0, From)
            
        elif Body:
            # Text message received
            body_lower = Body.lower().strip()
            
            # Check for greeting or help request
            if body_lower in ['hello', 'hi', 'hey', 'help', 'start', 'info']:
                response.message(
                    "👋 Hi! I'm the Local Pulse Event Bot!\n\n"
                    "I can help you discover events in Amsterdam:\n\n"
                    "📸 *Send me a poster* - I'll analyze any event poster\n"
                    "💬 *Ask about events* - Try questions like:\n"
                    "   • 'What's happening tonight?'\n"
                    "   • 'Jazz concerts this weekend'\n"
                    "   • 'Free events near me'\n"
                    "   • 'Shows at Paradiso'\n\n"
                    "Just send me a poster or ask a question to get started! 🎉"
                )
            else:
                # Check if it's a conversational query about events
                try:
                    from ...agent.tools.conversation import is_conversational_query_sync
                    is_query = is_conversational_query_sync(Body)
                except ImportError:
                    # Fallback if import fails
                    is_query = False
                
                if is_query:
                    # Handle conversational query in background
                    response.message("Let me search for events that match your query... 🔍")
                    background_tasks.add_task(handle_conversational_query_and_respond, Body, From)
                else:
                    response.message(
                        "I can help you with event information! 🎉\n\n"
                        "📸 Send me a photo of an event poster to analyze\n"
                        "💬 Ask me about events (e.g., 'What shows are happening this weekend?')\n\n"
                        "Try asking something like:\n"
                        "• 'Free events in Amsterdam'\n"
                        "• 'Electronic music this weekend'\n"
                        "• 'Concerts at Paradiso'"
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
    return Response(content=str(response), media_type="application/xml; charset=utf-8")