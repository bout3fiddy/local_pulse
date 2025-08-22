"""
Celery task definitions for Local Pulse enrichment pipeline.

This module contains the actual Celery task implementations for
asynchronous background processing of event enrichment.
"""

import logging
import asyncio
from typing import Dict, Any
from google.cloud import firestore

from .celery_config import celery_app
from ..core.config import settings

# Import enrichment-related modules
try:
    from ...data.schemas import EventData
    from ...services.enrichment.enrichment_service import run_enhanced_enrichment_pipeline
    ENRICHMENT_ENABLED = True
except ImportError:
    # Graceful fallback if enrichment dependencies are not available
    ENRICHMENT_ENABLED = False

logger = logging.getLogger(__name__)


# Enrichment task (only available if enrichment is enabled)
if ENRICHMENT_ENABLED and celery_app:
    @celery_app.task(name="enrich_event_task", bind=True)
    def enrich_event_task(self, event_doc_id: str) -> Dict[str, Any]:
        """
        Celery task to enrich event data asynchronously.
        
        Args:
            event_doc_id: Firestore document ID for the event
            
        Returns:
            Dictionary with task result information
        """
        try:
            logger.info(f"Starting enrichment task for event {event_doc_id}")
            
            # Initialize Firestore client
            db = firestore.Client(project=settings.GCP_PROJECT_ID)
            
            # Retrieve event data from Firestore
            doc_ref = db.collection(settings.FIRESTORE_COLLECTION).document(event_doc_id)
            doc = doc_ref.get()
            
            if not doc.exists:
                error_msg = f"Event document {event_doc_id} not found"
                logger.error(error_msg)
                return {
                    "success": False,
                    "error": error_msg,
                    "event_id": event_doc_id
                }
            
            # Extract event data
            event_doc_data = doc.to_dict()
            
            # Handle nested events structure (from the example JSON)
            if "events" in event_doc_data and len(event_doc_data["events"]) > 0:
                # Take the first event for enrichment
                event_raw_data = event_doc_data["events"][0]
            else:
                event_raw_data = event_doc_data
            
            # Convert to EventData schema
            event_data = EventData(**event_raw_data)
            
            # Run enrichment pipeline (this is async, so we need to handle it properly)
            # Create new event loop if none exists
            try:
                loop = asyncio.get_event_loop()
            except RuntimeError:
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
            
            # Run the enhanced enrichment pipeline with language-agnostic queries
            enrichment_result = loop.run_until_complete(
                run_enhanced_enrichment_pipeline(event_data, event_doc_id)
            )
            
            if enrichment_result.success:
                # Update Firestore with enrichment results
                update_data = {}
                
                # Add enrichment metadata
                if "events" in event_doc_data:
                    # Update the first event in the events array
                    events = event_doc_data["events"]
                    if len(events) > 0:
                        events[0]["enrichment"] = {
                            "enriched_at": enrichment_result.enrichment_timestamp.isoformat(),
                            "enriched_venue": enrichment_result.enriched_venue.model_dump() if enrichment_result.enriched_venue else None,
                            "enriched_artists": [artist.model_dump() for artist in enrichment_result.enriched_artists]
                        }
                        update_data["events"] = events
                else:
                    # Direct event document
                    update_data["enrichment"] = {
                        "enriched_at": enrichment_result.enrichment_timestamp.isoformat(),
                        "enriched_venue": enrichment_result.enriched_venue.model_dump() if enrichment_result.enriched_venue else None,
                        "enriched_artists": [artist.model_dump() for artist in enrichment_result.enriched_artists]
                    }
                
                # Update the document
                doc_ref.update(update_data)
                
                logger.info(f"Successfully completed enrichment task for event {event_doc_id}")
                return {
                    "success": True,
                    "event_id": event_doc_id,
                    "enriched_venue_status": enrichment_result.enriched_venue.enrichment_status.value if enrichment_result.enriched_venue else None,
                    "enriched_artists_count": len(enrichment_result.enriched_artists)
                }
            else:
                logger.error(f"Enrichment pipeline failed for event {event_doc_id}: {enrichment_result.error_message}")
                return {
                    "success": False,
                    "error": enrichment_result.error_message,
                    "event_id": event_doc_id
                }
        
        except Exception as e:
            error_msg = f"Error in enrichment task for event {event_doc_id}: {str(e)}"
            logger.error(error_msg)
            return {
                "success": False,
                "error": error_msg,
                "event_id": event_doc_id
            }
