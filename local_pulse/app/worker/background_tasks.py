"""
Background task processing using the new agent architecture.

This module replaces the legacy conversational query handling with
the new MCP + LangGraph agent architecture.
"""

import logging
import tempfile
import os
import asyncio
from typing import Dict, Any, Optional
from urllib.parse import urlparse, unquote
import httpx

from ..core.config import settings
from ..infrastructure.gcp import get_firestore_client, get_storage_client
from ..infrastructure.twilio import send_whatsapp_message
from ...utils.logger import get_logger
from ... import analyze_poster
from ...agent.graphs import event_discovery_graph
from ...agent.schemas import EventDiscoveryInput

logger = logging.getLogger(__name__)


def _get_file_extension_from_url(url: str) -> str:
    """
    Extract file extension from URL, with fallback to .jpg.
    
    Args:
        url: URL to extract extension from
        
    Returns:
        str: File extension (including the dot), defaults to .jpg
    """
    try:
        # Parse URL and get path
        parsed_url = urlparse(url)
        path = unquote(parsed_url.path)  # Decode URL encoding
        
        # Extract extension from filename
        if '.' in path:
            extension = os.path.splitext(path)[1].lower()
            # Validate it's a reasonable image extension
            if extension in ['.jpg', '.jpeg', '.png', '.gif', '.bmp', '.webp']:
                return extension
    
    except Exception:
        pass
    
    # Default fallback
    return '.jpg'


async def process_poster_image(media_url: str, sender: str):
    """
    Process an event poster image from WhatsApp using agent architecture.
    
    Downloads the image, analyzes it, stores the results, and sends a summary.
    
    Args:
        media_url: URL of the poster image from Twilio
        sender: WhatsApp number of the sender
    """
    logger = get_logger()
    logger.info(f"🎨 Processing poster from {sender}")
    
    temp_file_path = None
    
    try:
        # Download image from Twilio
        logger.info(f"📥 Downloading image from Twilio...")
        async with httpx.AsyncClient() as client:
            response = await client.get(media_url)
            response.raise_for_status()
            image_content = response.content
        
        # Save to temporary file
        extension = _get_file_extension_from_url(media_url)
        with tempfile.NamedTemporaryFile(delete=False, suffix=extension) as temp_file:
            temp_file.write(image_content)
            temp_file_path = temp_file.name
            logger.info(f"💾 Saved to temporary file: {temp_file_path}")
        
        # Use agent to analyze the poster
        logger.info("🤖 Using agent to analyze poster...")
        
        # Create input for the agent
        input_state = {
            "input": "Analyze this event poster and extract all event information",
            "messages": [],
            "intermediate_steps": [],
            "output": None,
            "error": None,
            "metadata": {"image_path": temp_file_path},
            "events_found": [],
            "query_filters": {},
            "needs_enrichment": False
        }
        
        # Use the event discovery agent to process the poster
        result = await event_discovery_graph.ainvoke(input_state)
        
        if result.get("output"):
            # Send the agent's response
            send_whatsapp_message(result["output"], sender)
            logger.info(f"✅ Sent analysis results to {sender}")
        else:
            # Fallback message
            send_whatsapp_message(
                "I analyzed your poster but couldn't extract clear event information. "
                "Please try with a clearer image or tell me what event you're interested in!",
                sender
            )
        
    except httpx.HTTPError as e:
        logger.error(f"❌ Failed to download image: {e}")
        send_whatsapp_message(
            "Sorry, I couldn't download the image. Please try sending it again.",
            sender
        )
    except Exception as e:
        logger.error(f"❌ Error processing poster: {e}", exc_info=True)
        send_whatsapp_message(
            "Sorry, I encountered an error analyzing your poster. "
            "Please try again or send a different image.",
            sender
        )
    finally:
        # Clean up temporary file
        if temp_file_path and os.path.exists(temp_file_path):
            try:
                os.remove(temp_file_path)
                logger.info(f"🧹 Cleaned up temporary file: {temp_file_path}")
            except Exception as cleanup_error:
                logger.error(f"Failed to cleanup temp file: {cleanup_error}")


async def handle_conversational_query(query: str, sender: str) -> str:
    """
    Handle a conversational query about events using the agent architecture.
    
    Args:
        query: The user's query
        sender: WhatsApp number of the sender
        
    Returns:
        str: Response message for the user
    """
    logger = get_logger()
    logger.info(f"🔍 Processing query with agent from {sender}: {query[:50]}...")
    
    try:
        # Create input for the agent
        input_state = {
            "input": query,
            "messages": [],
            "intermediate_steps": [],
            "output": None,
            "error": None,
            "metadata": {"sender": sender},
            "events_found": [],
            "query_filters": {},
            "needs_enrichment": False
        }
        
        # Use the event discovery agent
        result = await event_discovery_graph.ainvoke(input_state)
        
        if result.get("output"):
            return result["output"]
        elif result.get("error"):
            logger.error(f"Agent error: {result['error']}")
            return (
                "I'm sorry, I encountered an error while searching for events. "
                "Please try again or rephrase your question."
            )
        else:
            return "I couldn't find any events matching your query. Try asking in a different way!"
        
    except Exception as e:
        logger.error(f"Error in agent query handling: {e}")
        return (
            "I'm sorry, I encountered an error while searching for events. "
            "Please try again or rephrase your question."
        )


async def handle_conversational_query_and_respond(query: str, sender: str):
    """
    Handle conversational query using agent and send response via WhatsApp.
    
    Args:
        query: The user's query
        sender: WhatsApp number of the sender
    """
    logger = get_logger()
    
    try:
        # Process the query using agent
        response = await handle_conversational_query(query, sender)
        
        # Send response
        send_whatsapp_message(response, sender)
        
        logger.info(f"✅ Sent agent response to {sender}")
        
    except Exception as e:
        logger.error(f"Error in conversational query handling: {e}")
        try:
            # Send error message
            send_whatsapp_message(
                "I'm sorry, I encountered an error while processing your query. "
                "Please try again later.",
                sender
            )
        except Exception as send_error:
            logger.error(f"Failed to send error message: {send_error}")
