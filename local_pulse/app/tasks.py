"""
Background task processing for Local Pulse WhatsApp integration.

This module handles the heavy lifting of processing poster images asynchronously,
including downloading images, running analysis, and storing results.
"""

import os
import uuid
import tempfile
import logging
from typing import Dict, Any, Optional, List
from datetime import datetime
import cv2
import numpy as np

import requests
import imagehash
from PIL import Image
from twilio.rest import Client as TwilioClient

import local_pulse
from .config import settings
from .gcp_services import upload_to_gcs, save_event_to_firestore, get_firestore_client
from ..services.poster_detection import detect_and_extract_posters
from ..services.llm_interpret_poster_and_create_json import analyze_poster_complete

logger = logging.getLogger(__name__)


def get_twilio_client() -> TwilioClient:
    """Get or create the Twilio client."""
    return TwilioClient(settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN)


async def _calculate_image_hash(image_path: str) -> str:
    """
    Calculate perceptual hash for duplicate detection.
    
    Args:
        image_path: Path to the image file
        
    Returns:
        str: Hexadecimal perceptual hash string
    """
    try:
        image = Image.open(image_path)
        # Use perceptual hash for duplicate detection
        phash = imagehash.phash(image, hash_size=16)  # 16x16 = 256-bit hash
        hash_str = str(phash)
        logger.debug(f"🔍 Calculated image hash: {hash_str}")
        return hash_str
    except Exception as e:
        logger.error(f"❌ Failed to calculate image hash: {e}")
        # Fallback to UUID if hashing fails
        return str(uuid.uuid4())


async def _calculate_poster_hash(poster_crop: np.ndarray) -> str:
    """
    Calculate perceptual hash for a poster crop (numpy array).
    
    Args:
        poster_crop: Poster image as numpy array
        
    Returns:
        str: Hexadecimal perceptual hash string
    """
    try:
        # Convert numpy array to PIL Image
        if poster_crop.dtype != np.uint8:
            poster_crop = (poster_crop * 255).astype(np.uint8)
        
        # Convert BGR to RGB if needed (OpenCV uses BGR)
        if len(poster_crop.shape) == 3 and poster_crop.shape[2] == 3:
            poster_crop = cv2.cvtColor(poster_crop, cv2.COLOR_BGR2RGB)
        
        pil_image = Image.fromarray(poster_crop)
        
        # Use perceptual hash for duplicate detection
        phash = imagehash.phash(pil_image, hash_size=16)  # 16x16 = 256-bit hash
        hash_str = str(phash)
        logger.debug(f"🔍 Calculated poster hash: {hash_str}")
        return hash_str
    except Exception as e:
        logger.error(f"❌ Failed to calculate poster hash: {e}")
        # Fallback to UUID if hashing fails
        return str(uuid.uuid4())


async def _check_duplicate_image(image_hash: str) -> Optional[Dict[str, Any]]:
    """
    Check if an image with this hash has been processed before.
    
    Args:
        image_hash: Perceptual hash of the image
        
    Returns:
        dict: Existing Firestore document if duplicate found, None otherwise
    """
    try:
        firestore_client = get_firestore_client()
        collection = firestore_client.collection(settings.FIRESTORE_COLLECTION)
        
        # Query for existing documents with this image hash
        query = collection.where("image_hash", "==", image_hash).limit(1)
        docs = list(query.stream())
        
        if docs:
            existing_doc = docs[0].to_dict()
            logger.info(f"🔄 Duplicate image detected! Hash: {image_hash}")
            logger.info(f"   Previous processing: {existing_doc.get('processing_id')}")
            return existing_doc
        
        return None
        
    except Exception as e:
        logger.warning(f"⚠️ Failed to check for duplicates: {e}")
        return None


async def _check_duplicate_poster(poster_hash: str) -> Optional[Dict[str, Any]]:
    """
    Check if a poster segment with this hash has been processed before.
    
    Args:
        poster_hash: Perceptual hash of the poster segment
        
    Returns:
        dict: Existing poster data if duplicate found, None otherwise
    """
    try:
        firestore_client = get_firestore_client()
        # Use a separate collection for poster segments
        collection = firestore_client.collection(f"{settings.FIRESTORE_COLLECTION}_posters")
        
        # Query for existing documents with this poster hash
        query = collection.where("poster_hash", "==", poster_hash).limit(1)
        docs = list(query.stream())
        
        if docs:
            existing_doc = docs[0].to_dict()
            logger.info(f"🎯 Duplicate poster detected! Hash: {poster_hash}")
            logger.info(f"   Times processed: {existing_doc.get('processing_count', 0)}")
            logger.info(f"   Last event: {existing_doc.get('last_event_name', 'N/A')}")
            return existing_doc
        
        return None
        
    except Exception as e:
        logger.warning(f"⚠️ Failed to check for duplicate poster: {e}")
        return None


async def _increment_poster_processing_count(poster_hash: str, event_data: Dict[str, Any]) -> int:
    """
    Increment the processing count for a poster and update its data.
    
    Args:
        poster_hash: Perceptual hash of the poster segment
        event_data: Latest event data extracted from this poster
        
    Returns:
        int: Updated processing count
    """
    try:
        firestore_client = get_firestore_client()
        collection = firestore_client.collection(f"{settings.FIRESTORE_COLLECTION}_posters")
        
        # Get existing document
        query = collection.where("poster_hash", "==", poster_hash).limit(1)
        docs = list(query.stream())
        
        if docs:
            doc_ref = docs[0].reference
            doc_data = docs[0].to_dict()
            new_count = doc_data.get('processing_count', 0) + 1
            
            # Update the document
            doc_ref.update({
                'processing_count': new_count,
                'last_processed': datetime.now().isoformat(),
                'last_event_name': event_data.get('eventName', 'N/A'),
                'last_event_confidence': event_data.get('extractionConfidence', 0.0)
            })
            
            logger.info(f"📊 Updated poster processing count to {new_count}")
            return new_count
        else:
            logger.warning(f"⚠️ Poster hash {poster_hash} not found for count increment")
            return 1
            
    except Exception as e:
        logger.error(f"❌ Failed to increment poster processing count: {e}")
        return 1


async def _save_poster_to_database(poster_hash: str, event_data: Dict[str, Any], processing_id: str) -> str:
    """
    Save poster segment data to database.
    
    Args:
        poster_hash: Perceptual hash of the poster segment
        event_data: Event data extracted from this poster
        processing_id: Current processing ID
        
    Returns:
        str: Document ID of saved poster data
    """
    try:
        firestore_client = get_firestore_client()
        collection = firestore_client.collection(f"{settings.FIRESTORE_COLLECTION}_posters")
        
        poster_data = {
            "poster_hash": poster_hash,
            "processing_count": 1,
            "first_processed": datetime.now().isoformat(),
            "last_processed": datetime.now().isoformat(),
            "first_processing_id": processing_id,
            "last_processing_id": processing_id,
            "event_data": event_data,
            "event_name": event_data.get('eventName', 'N/A'),
            "event_confidence": event_data.get('extractionConfidence', 0.0),
            "last_event_name": event_data.get('eventName', 'N/A'),
            "last_event_confidence": event_data.get('extractionConfidence', 0.0)
        }
        
        # Use poster hash as document ID for easy querying
        doc_ref = collection.document(poster_hash)
        doc_ref.set(poster_data)
        
        logger.info(f"💾 Saved poster data: {poster_hash}")
        return poster_hash
        
    except Exception as e:
        logger.error(f"❌ Failed to save poster data: {e}")
        raise


async def process_poster_image(image_url: str, sender_id: str) -> Dict[str, Any]:
    """
    Download, process, and store results for a single poster image.
    
    This function handles the complete pipeline:
    1. Download image from WhatsApp/Twilio
    2. Run Local Pulse analysis
    3. Upload original and segmented images to GCS
    4. Save event data to Firestore
    5. Send results back to user via WhatsApp
    
    Args:
        image_url: URL of the image to process
        sender_id: WhatsApp sender ID (e.g., "whatsapp:+1234567890")
        
    Returns:
        dict: Processing results with status and metadata
    """
    start_time = datetime.now()
    processing_id = str(uuid.uuid4())
    
    logger.info(f"🚀 Starting poster processing for {sender_id} (ID: {processing_id})")
    
    temp_image_path = None
    try:
        # Step 1: Download image
        logger.info(f"📥 Downloading image from {image_url}")
        temp_image_path = await _download_image(image_url, processing_id)
        
        # Step 1.5: Calculate image hash and check for duplicates
        logger.info(f"🔍 Calculating image hash for duplicate detection")
        image_hash = await _calculate_image_hash(temp_image_path)
        
        # Check if we've seen this image before
        existing_result = await _check_duplicate_image(image_hash)
        if existing_result:
            logger.info(f"✅ Returning cached results for duplicate image")
            
            # Send existing results to user with duplicate notice
            events = existing_result.get("events", [])
            await _send_duplicate_results_to_user(sender_id, events, existing_result)
            
            # Return cached results with new processing ID for tracking
            processing_time = (datetime.now() - start_time).total_seconds()
            return {
                "status": "success_cached",
                "processing_id": processing_id,
                "original_processing_id": existing_result.get("processing_id"),
                "image_hash": image_hash,
                "events_found": len(events),
                "gcs_url": existing_result.get("image_url"),
                "processing_time_seconds": processing_time,
                "cache_hit": True
            }
        
        # Step 2: Load image and detect poster segments
        logger.info(f"🔍 Loading image and detecting poster segments")
        from ..utils.image_processing import load_image
        from ..config import get_config
        
        image = load_image(temp_image_path)
        config = get_config()
        poster_crops = await detect_and_extract_posters(image, config)
        
        logger.info(f"📸 Detected {len(poster_crops)} poster segments")
        
        # Step 3: Process each poster segment with deduplication
        all_events = []
        poster_processing_stats = []
        
        for i, poster_crop in enumerate(poster_crops):
            logger.info(f"🔍 Processing poster segment {i+1}/{len(poster_crops)}")
            
            # Calculate hash for this poster segment
            poster_hash = await _calculate_poster_hash(poster_crop)
            
            # Check if we've seen this poster segment before
            existing_poster = await _check_duplicate_poster(poster_hash)
            
            if existing_poster:
                # Poster already processed - return cached event data
                cached_event = existing_poster.get('event_data', {})
                processing_count = await _increment_poster_processing_count(poster_hash, cached_event)
                
                logger.info(f"🎯 Using cached results for poster segment {i+1} (processed {processing_count} times)")
                all_events.append(cached_event)
                
                poster_processing_stats.append({
                    "poster_index": i+1,
                    "poster_hash": poster_hash,
                    "cache_hit": True,
                    "processing_count": processing_count,
                    "event_name": cached_event.get('eventName', 'N/A')
                })
            else:
                # New poster - run LLM analysis
                logger.info(f"🧠 Running LLM analysis on new poster segment {i+1}")
                event_data = await analyze_poster_complete(poster_crop, config)
                
                if event_data:
                    all_events.append(event_data)
                    
                    # Save poster data to database
                    await _save_poster_to_database(poster_hash, event_data, processing_id)
                    
                    logger.info(f"✅ New poster processed: {event_data.get('eventName', 'N/A')}")
                    
                    poster_processing_stats.append({
                        "poster_index": i+1,
                        "poster_hash": poster_hash,
                        "cache_hit": False,
                        "processing_count": 1,
                        "event_name": event_data.get('eventName', 'N/A')
                    })
                else:
                    logger.warning(f"⚠️ No event data extracted from poster segment {i+1}")
                    poster_processing_stats.append({
                        "poster_index": i+1,
                        "poster_hash": poster_hash,
                        "cache_hit": False,
                        "processing_count": 1,
                        "event_name": "No event detected"
                    })
        
        # Step 4: Create analysis result with enhanced metadata
        analysis_result = {
            "success": True,
            "events": all_events,
            "total_posters_analyzed": len(poster_crops),
            "successful_extractions": len(all_events),
            "poster_processing_stats": poster_processing_stats,
            "cache_hits": sum(1 for stat in poster_processing_stats if stat["cache_hit"]),
            "new_llm_calls": sum(1 for stat in poster_processing_stats if not stat["cache_hit"]),
            "processing_time_seconds": (datetime.now() - start_time).total_seconds(),
            "metadata": {
                "image_hash": image_hash,
                "poster_segments": len(poster_crops),
                "analysis_timestamp": datetime.now().isoformat()
            }
        }
        
        logger.info(f"🎯 Poster processing summary:")
        logger.info(f"   Total segments: {len(poster_crops)}")
        logger.info(f"   Cache hits: {analysis_result['cache_hits']}")
        logger.info(f"   New LLM calls: {analysis_result['new_llm_calls']}")
        logger.info(f"   Events found: {len(all_events)}")
        
        # Step 5: Process results
        if analysis_result.get("success", False):
            events = analysis_result.get("events", [])
            logger.info(f"✅ Analysis successful: {len(events)} events found")
            
            # Step 6: Upload to GCS and save to Firestore (with enhanced metadata)
            gcs_url = await _upload_to_storage(temp_image_path, processing_id, image_hash)
            firestore_doc_id = await _save_results_to_database(
                analysis_result, processing_id, sender_id, gcs_url, image_hash
            )
            
            # Step 7: Send results to user
            await _send_results_to_user(sender_id, events, analysis_result)
            
            processing_time = (datetime.now() - start_time).total_seconds()
            logger.info(f"🎉 Processing completed successfully in {processing_time:.2f}s")
            
            return {
                "status": "success",
                "processing_id": processing_id,
                "image_hash": image_hash,
                "events_found": len(events),
                "firestore_doc_id": firestore_doc_id,
                "gcs_url": gcs_url,
                "processing_time_seconds": processing_time,
                "cache_hit": False
            }
        else:
            error_msg = analysis_result.get("error", "Unknown analysis error")
            logger.error(f"❌ Analysis failed: {error_msg}")
            
            # Send specific error for debugging
            debug_message = f"❌ Analysis Error: {error_msg}\n\nThis is a debug message to help with development."
            await _send_error_to_user(sender_id, debug_message)
            
            return {
                "status": "error",
                "processing_id": processing_id,
                "error": error_msg,
                "processing_time_seconds": (datetime.now() - start_time).total_seconds()
            }
            
    except Exception as e:
        error_msg = f"Processing failed: {str(e)}"
        logger.error(f"❌ {error_msg}")
        
        try:
            # Send specific error for debugging
            debug_message = f"❌ Processing Error: {str(e)}\n\nThis is a debug message to help with development."
            await _send_error_to_user(sender_id, debug_message)
        except Exception as send_error:
            logger.error(f"❌ Failed to send error message: {send_error}")
        
        return {
            "status": "error",
            "processing_id": processing_id,
            "error": error_msg,
            "processing_time_seconds": (datetime.now() - start_time).total_seconds()
        }
        
    finally:
        # Cleanup temporary file
        if temp_image_path and os.path.exists(temp_image_path):
            try:
                os.remove(temp_image_path)
                logger.debug(f"🧹 Cleaned up temporary file: {temp_image_path}")
            except Exception as e:
                logger.warning(f"⚠️ Failed to cleanup temp file {temp_image_path}: {e}")


async def _download_image(image_url: str, processing_id: str) -> str:
    """Download image from URL to a temporary file."""
    try:
        # For Twilio media URLs, we need to authenticate with Account SID and Auth Token
        auth = (settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN)
        response = requests.get(image_url, stream=True, timeout=30, auth=auth)
        response.raise_for_status()
        
        # Create temporary file with proper extension
        file_extension = _get_file_extension_from_url(image_url)
        with tempfile.NamedTemporaryFile(
            delete=False, 
            suffix=file_extension,
            prefix=f"poster_{processing_id}_"
        ) as temp_file:
            for chunk in response.iter_content(chunk_size=8192):
                temp_file.write(chunk)
            temp_path = temp_file.name
            
        file_size = os.path.getsize(temp_path)
        logger.info(f"📁 Downloaded image: {file_size} bytes -> {temp_path}")
        return temp_path
        
    except Exception as e:
        logger.error(f"❌ Failed to download image from {image_url}: {e}")
        raise


async def _upload_to_storage(temp_image_path: str, processing_id: str, image_hash: str) -> str:
    """Upload processed image to Google Cloud Storage using hash-based naming."""
    try:
        # Generate content-based blob name for deduplication
        file_extension = os.path.splitext(temp_image_path)[1]
        blob_name = f"posters/{image_hash}/original{file_extension}"
        
        # Check if this image already exists in GCS
        try:
            from google.cloud import storage
            storage_client = storage.Client()
            bucket = storage_client.bucket(settings.GCS_BUCKET_NAME)
            blob = bucket.blob(blob_name)
            
            if blob.exists():
                logger.info(f"📦 Image already exists in GCS, reusing: {blob_name}")
                return blob.public_url
        except Exception as e:
            logger.debug(f"⚠️ Could not check GCS existence (proceeding with upload): {e}")
        
        # Upload to GCS
        gcs_url = upload_to_gcs(
            bucket_name=settings.GCS_BUCKET_NAME,
            source_file_name=temp_image_path,
            destination_blob_name=blob_name
        )
        
        logger.info(f"☁️ Uploaded to GCS: {gcs_url}")
        return gcs_url
        
    except Exception as e:
        logger.error(f"❌ Failed to upload to GCS: {e}")
        raise


async def _save_results_to_database(
    analysis_result: Dict[str, Any], 
    processing_id: str, 
    sender_id: str, 
    gcs_url: str,
    image_hash: str
) -> str:
    """Save analysis results to Firestore."""
    try:
        # Prepare document data with enhanced poster-level metadata
        firestore_data = {
            "processing_id": processing_id,
            "sender_id": sender_id,
            "timestamp": datetime.now().isoformat(),
            "image_url": gcs_url,
            "image_hash": image_hash,
            "analysis_success": analysis_result.get("success", False),
            "events": analysis_result.get("events", []),
            "total_events": len(analysis_result.get("events", [])),
            "processing_time": analysis_result.get("processing_time_seconds", 0),
            "metadata": analysis_result.get("metadata", {}),
            "error": analysis_result.get("error"),
            "error_type": analysis_result.get("error_type"),
            
            # Enhanced poster-level metadata
            "total_posters_analyzed": analysis_result.get("total_posters_analyzed", 0),
            "successful_extractions": analysis_result.get("successful_extractions", 0),
            "cache_hits": analysis_result.get("cache_hits", 0),
            "new_llm_calls": analysis_result.get("new_llm_calls", 0),
            "poster_processing_stats": analysis_result.get("poster_processing_stats", [])
        }
        
        # Save to Firestore
        doc_id = save_event_to_firestore(
            collection_name=settings.FIRESTORE_COLLECTION,
            data=firestore_data,
            document_id=processing_id
        )
        
        logger.info(f"💾 Saved results to Firestore: {doc_id}")
        return doc_id
        
    except Exception as e:
        logger.error(f"❌ Failed to save to Firestore: {e}")
        raise


async def _send_results_to_user(sender_id: str, events: list, analysis_result: Dict[str, Any]):
    """Send analysis results back to the user via WhatsApp with conversational response."""
    try:
        from ..services.conversational_responses import generate_conversational_event_summary
        
        twilio_client = get_twilio_client()
        
        # Generate conversational response
        main_message = await generate_conversational_event_summary(events, "poster_analysis")
        
        # Add processing statistics if available
        cache_hits = analysis_result.get('cache_hits', 0)
        new_llm_calls = analysis_result.get('new_llm_calls', 0)
        total_segments = analysis_result.get('total_posters_analyzed', 0)
        
        if cache_hits > 0 and total_segments > 1:
            # Add efficiency notice for multiple segments with cache hits
            efficiency_message = f"\n\n⚡ Processing efficiency: {cache_hits}/{total_segments} segments used cached results (saved {cache_hits} LLM calls!)"
            main_message += efficiency_message
        
        # Send message
        twilio_client.messages.create(
            from_='whatsapp:+14155238886',  # Twilio WhatsApp sandbox number
            body=main_message,
            to=sender_id
        )
        
        logger.info(f"📤 Sent conversational results to {sender_id} (cache efficiency: {cache_hits}/{total_segments})")
        
    except Exception as e:
        logger.error(f"❌ Failed to send results to {sender_id}: {e}")
        raise


async def _send_duplicate_results_to_user(sender_id: str, events: list, existing_result: Dict[str, Any]):
    """Send cached results for duplicate image with notice."""
    try:
        twilio_client = get_twilio_client()
        
        # Format the results message
        if not events:
            base_message = "I analyzed your poster but didn't find any clear event information."
        elif len(events) == 1:
            event = events[0]
            base_message = _format_single_event_message(event)
        else:
            base_message = _format_multiple_events_message(events)
        
        # Add duplicate notice
        original_date = existing_result.get("timestamp", "unknown time")
        duplicate_message = f"🔄 I've seen this poster before! Here are the cached results from {original_date[:10]}:\n\n{base_message}"
        
        # Send message
        twilio_client.messages.create(
            from_='whatsapp:+14155238886',  # Twilio WhatsApp sandbox number
            body=duplicate_message,
            to=sender_id
        )
        
        logger.info(f"📤 Sent duplicate results to {sender_id}")
        
    except Exception as e:
        logger.error(f"❌ Failed to send duplicate results to {sender_id}: {e}")
        raise


async def _send_error_to_user(sender_id: str, error_message: str):
    """Send error message to user via WhatsApp."""
    try:
        twilio_client = get_twilio_client()
        
        twilio_client.messages.create(
            from_='whatsapp:+14155238886',  # Twilio WhatsApp sandbox number
            body=error_message,
            to=sender_id
        )
        
        logger.info(f"📤 Sent error message to {sender_id}")
        
    except Exception as e:
        logger.error(f"❌ Failed to send error message to {sender_id}: {e}")
        raise


def _format_single_event_message(event: Dict[str, Any]) -> str:
    """Format a single event for WhatsApp message."""
    event_name = event.get('eventName', 'Unknown Event')
    venue = event.get('venue', 'Unknown Venue')
    date = event.get('date', 'Date TBD')
    time = event.get('time', 'Time TBD')
    price = event.get('price', 'Price TBD')
    
    message = f"🎉 *{event_name}*\n\n"
    message += f"📍 *Venue:* {venue}\n"
    message += f"📅 *Date:* {date}\n"
    message += f"🕐 *Time:* {time}\n"
    message += f"💰 *Price:* {price}\n"
    
    artists = event.get('artists', [])
    if artists and artists != ['Unknown']:
        message += f"🎵 *Artists:* {', '.join(artists)}\n"
    
    contact = event.get('contactInfo', {})
    if contact and any(contact.values()):
        message += f"\n📞 *Contact:*\n"
        if contact.get('phone'):
            message += f"Phone: {contact['phone']}\n"
        if contact.get('email'):
            message += f"Email: {contact['email']}\n"
        if contact.get('website'):
            message += f"Website: {contact['website']}\n"
    
    confidence = event.get('extractionConfidence', 0)
    message += f"\n✨ Confidence: {confidence:.1%}"
    
    return message


def _format_multiple_events_message(events: list) -> str:
    """Format multiple events for WhatsApp message."""
    message = f"🎉 Found {len(events)} events in your poster!\n\n"
    
    for i, event in enumerate(events, 1):
        event_name = event.get('eventName', 'Unknown Event')
        venue = event.get('venue', 'Unknown Venue')
        date = event.get('date', 'Date TBD')
        
        message += f"*{i}. {event_name}*\n"
        message += f"📍 {venue} • 📅 {date}\n\n"
    
    message += "Reply with a number (1-{}) for full details of that event.".format(len(events))
    return message


def _get_file_extension_from_url(url: str) -> str:
    """Extract file extension from URL, defaulting to .jpg."""
    try:
        # Extract filename from URL
        filename = url.split('/')[-1].split('?')[0]  # Remove query parameters
        _, ext = os.path.splitext(filename)
        return ext.lower() if ext else '.jpg'
    except Exception:
        return '.jpg'


async def handle_conversational_query(user_query: str, sender_id: str) -> str:
    """
    Handle conversational queries about events.
    
    @param user_query: User's natural language query
    @param sender_id: WhatsApp sender ID
    @return: Conversational response message
    """
    logger.info(f"🗣️ Processing conversational query from {sender_id}: {user_query[:50]}...")
    
    try:
        from ..services.query_parser import parse_conversational_query
        from ..services.event_search import search_events_by_filters, get_recent_events
        from ..services.conversational_responses import generate_conversational_query_response
        
        # Parse the user query
        filters = parse_conversational_query(user_query)
        
        # Search for events based on filters
        if (filters.date_range or filters.venues or filters.price_range or 
            filters.artists or filters.event_types or filters.keywords or 
            filters.is_free is not None):
            # Specific query with filters
            events = await search_events_by_filters(filters, limit=5)
        else:
            # General query - get recent events
            events = await get_recent_events(limit=5)
        
        # Generate conversational response
        response = await generate_conversational_query_response(events, user_query)
        
        logger.info(f"✅ Generated conversational response for {sender_id}: {len(events)} events found")
        return response
        
    except Exception as e:
        logger.error(f"❌ Failed to handle conversational query from {sender_id}: {e}")
        return "I'm sorry, I encountered an error while searching for events. Please try again or rephrase your question."


async def handle_conversational_query_and_respond(user_query: str, sender_id: str):
    """
    Handle conversational query and send response via WhatsApp.
    
    @param user_query: User's natural language query
    @param sender_id: WhatsApp sender ID
    """
    try:
        # Generate conversational response
        response_message = await handle_conversational_query(user_query, sender_id)
        
        # Send response via WhatsApp
        twilio_client = get_twilio_client()
        twilio_client.messages.create(
            from_='whatsapp:+14155238886',  # Twilio WhatsApp sandbox number
            body=response_message,
            to=sender_id
        )
        
        logger.info(f"📤 Sent conversational query response to {sender_id}")
        
    except Exception as e:
        logger.error(f"❌ Failed to send conversational query response to {sender_id}: {e}")
        
        # Send error message
        try:
            twilio_client = get_twilio_client()
            twilio_client.messages.create(
                from_='whatsapp:+14155238886',
                body="I'm sorry, I encountered an error while searching for events. Please try again or rephrase your question.",
                to=sender_id
            )
        except Exception as send_error:
            logger.error(f"❌ Failed to send error message to {sender_id}: {send_error}")
