"""
Background task processing functions for Local Pulse WhatsApp integration.

This module contains the business logic for processing poster images and
conversational queries, separated from the web layer concerns.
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
from ...services.conversation.responses import generate_conversational_query_response, generate_conversational_event_summary
from ...services.conversation.event_search import search_events_by_filters, get_recent_events
from ...services.conversation.query_parser import parse_conversational_query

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
    Process a poster image from WhatsApp and send results back.
    
    Args:
        media_url: URL of the image from Twilio
        sender: WhatsApp number of the sender
    """
    logger = get_logger()
    logger.info(f"🔄 Starting poster processing for {sender}")
    
    try:
        # Download image to temporary file using Twilio SDK approach
        logger.info(f"📥 Downloading media from: {media_url}")
        
        # Twilio media URLs require Basic Authentication
        auth = (settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN)
        
        async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as http_client:
            try:
                response = await http_client.get(media_url, auth=auth)
                response.raise_for_status()
                logger.info(f"✅ Media download successful, size: {len(response.content)} bytes")
            except httpx.HTTPStatusError as e:
                if e.response.status_code == 401:
                    logger.error(f"❌ Twilio authentication failed. Check TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN")
                    logger.error(f"   SID: {settings.TWILIO_ACCOUNT_SID[:10]}...")
                    raise Exception("Twilio authentication failed - check credentials")
                elif e.response.status_code == 307:
                    logger.error(f"❌ Twilio media redirect issue (possibly expired sandbox)")
                    logger.error(f"   This often happens when the Twilio sandbox period expires")
                    logger.error(f"   Try restarting the Twilio sandbox or check if media URL is still valid")
                    raise Exception("Twilio media URL expired or sandbox issue")
                else:
                    logger.error(f"❌ Twilio media download failed: {e.response.status_code} - {e.response.text}")
                    raise
            
            # Get appropriate file extension
            extension = _get_file_extension_from_url(media_url)
            
            # Create temporary file
            with tempfile.NamedTemporaryFile(delete=False, suffix=extension) as temp_file:
                temp_file.write(response.content)
                temp_path = temp_file.name
        
        logger.info(f"📁 Downloaded image to {temp_path}")
        
        # Analyze the poster
        result = await analyze_poster(temp_path)
        
        if result.get("success") and result.get("events"):
            events = result["events"]
            logger.info(f"✅ Successfully extracted {len(events)} event(s)")
            
            # Store in Firestore and get document ID
            from google.cloud import firestore, storage
            db = firestore.Client(project=settings.GCP_PROJECT_ID)
            doc_ref = db.collection(settings.FIRESTORE_COLLECTION).add(result)
            doc_id = doc_ref[1].id
            
            # Store image in Google Cloud Storage
            storage_client = storage.Client(project=settings.GCP_PROJECT_ID)
            bucket = storage_client.bucket(settings.GCS_BUCKET_NAME)
            blob_name = f"posters/{doc_id}{extension}"
            blob = bucket.blob(blob_name)
            
            with open(temp_path, 'rb') as image_file:
                blob.upload_from_file(image_file)
            
            logger.info(f"☁️ Stored image in GCS: {blob_name}")
            
            # Update Firestore with GCS path
            doc_ref[1].update({
                "gcs_image_path": blob_name,
                "sender": sender
            })
            
            # Trigger enrichment if enabled and Redis is available
            try:
                from .tasks import enrich_event_task
                # Test Redis connection before triggering enrichment
                import redis
                redis_client = redis.from_url(os.getenv("REDIS_URL", "redis://localhost:6379"))
                redis_client.ping()  # Test connection
                
                enrich_event_task.delay(doc_id)
                logger.info(f"🚀 Triggered enrichment for event {doc_id}")
            except (ImportError, redis.ConnectionError):
                logger.warning(f"⚠️ Redis not available - skipping enrichment for event {doc_id}")
                logger.info(f"💡 Event analysis completed successfully without enrichment")
            except Exception as e:
                logger.warning(f"⚠️ Failed to trigger enrichment: {e}")
                logger.info(f"💡 Event analysis completed successfully without enrichment")
            
            # Generate conversational summary
            try:
                summary = await generate_conversational_event_summary(events, "poster_analysis")
            except Exception as e:
                logger.warning(f"Failed to generate conversational summary: {e}")
                # Fallback to basic summary
                event = events[0]
                summary = f"🎉 Found event: {event.get('eventName', 'Unknown Event')}"
                if event.get('venue', {}).get('name'):
                    summary += f" at {event['venue']['name']}"
                if event.get('date', {}).get('rawText'):
                    summary += f" on {event['date']['rawText']}"
            
            # Send result to user
            send_whatsapp_message(summary, sender)
            
        else:
            logger.warning("❌ No events found in the image")
            send_whatsapp_message(
                "I couldn't find any event information in that image. "
                "Please make sure it's a clear photo of an event poster with visible text.",
                sender
            )
            
    except Exception as e:
        logger.error(f"❌ Error processing poster: {e}")
        try:
            send_whatsapp_message(
                "Sorry, I encountered an error processing your image. "
                "Please try again or contact support if the problem persists.",
                sender
            )
        except Exception as send_error:
            logger.error(f"Failed to send error message: {send_error}")
        
    finally:
        # Clean up temporary file
        try:
            if 'temp_path' in locals():
                os.unlink(temp_path)
                logger.info(f"🗑️ Cleaned up temporary file: {temp_path}")
        except Exception as cleanup_error:
            logger.error(f"Failed to cleanup temp file: {cleanup_error}")


async def handle_conversational_query(query: str, sender: str) -> str:
    """
    Handle a conversational query about events.
    
    Args:
        query: The user's query
        sender: WhatsApp number of the sender
        
    Returns:
        str: Response message for the user
    """
    logger = get_logger()
    logger.info(f"🔍 Processing conversational query from {sender}: {query[:50]}...")
    
    try:
        # Parse the query to extract filters
        filters = parse_conversational_query(query)
        
        # Search for events
        if any([filters.event_types, filters.venues, filters.artists, filters.date_range, filters.price_range]):
            # Query has specific filters - use filtered search
            events = await search_events_by_filters(filters)
        else:
            # General query - get recent events
            events = await get_recent_events(limit=10)
        
        # Generate conversational response
        response = await generate_conversational_query_response(events, query)
        
        return response
        
    except Exception as e:
        logger.error(f"Error handling conversational query: {e}")
        return (
            "I'm sorry, I encountered an error while searching for events. "
            "Please try again or rephrase your question."
        )


async def handle_conversational_query_and_respond(query: str, sender: str):
    """
    Handle conversational query and send response via WhatsApp.
    
    Args:
        query: The user's query
        sender: WhatsApp number of the sender
    """
    logger = get_logger()
    
    try:
        # Process the query
        response = await handle_conversational_query(query, sender)
        
        # Send response
        send_whatsapp_message(response, sender)
        
        logger.info(f"✅ Sent conversational response to {sender}")
        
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
