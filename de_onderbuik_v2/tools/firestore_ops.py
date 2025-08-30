"""
Pure functions for Firestore operations.
"""

from google.cloud import firestore
from typing import Optional, Dict, List, Any
from datetime import datetime
import uuid

from utils.logging_config import get_logger
from utils.cost_tracker import CostTracker


logger = get_logger(__name__)


async def store_raw_event(
    event_data: dict,
    perceptual_hash: str,
    db_client: firestore.AsyncClient,
    cost_tracker: CostTracker,
    request_id: str
) -> dict:
    """Store raw event with duplicate checking.

    Returns:
        {"success": bool, "event_id": str, "is_duplicate": bool}
    """
    # Check for existing event with same phash
    existing_query = db_client.collection('raw_events').where('perceptual_hash', '==', perceptual_hash).limit(1)
    existing_docs = [doc async for doc in existing_query.stream()]
    
    # Track Firestore read cost
    cost_tracker.track_firestore_operation(
        operation="read",
        document_count=1,
        is_write=False,
        collection="raw_events",
        request_id=request_id,
        metadata={"operation": "duplicate_check", "hash": perceptual_hash}
    )
    
    if existing_docs:
        # Duplicate found
        existing_doc = existing_docs[0]
        return {
            "success": True,
            "event_id": existing_doc.id,
            "is_duplicate": True,
            "original_timestamp": existing_doc.get('created_at')
        }
    
    # Store new event (metadata only - NO IMAGE DATA)
    event_id = str(uuid.uuid4())
    
    # Filter out any image data to avoid storage costs
    filtered_event_data = {
        key: value for key, value in event_data.items() 
        if key not in ['image', 'image_bytes', 'compressed_bytes', 'raw_image', 'poster_image']
    }
    
    raw_event = {
        **filtered_event_data,
        "perceptual_hash": perceptual_hash,
        "created_at": firestore.SERVER_TIMESTAMP,
        "processed": False,
        "storage_note": "metadata_only_no_images"
    }
    
    await db_client.collection('raw_events').document(event_id).set(raw_event)
    
    # Track Firestore write cost
    cost_tracker.track_firestore_operation(
        operation="write",
        document_count=1,
        is_write=True,
        collection="raw_events",
        request_id=request_id,
        metadata={"event_id": event_id}
    )
    
    return {
        "success": True,
        "event_id": event_id,
        "is_duplicate": False
    }


async def get_enriched_event(
    event_id: str,
    db_client: firestore.AsyncClient,
    cost_tracker: CostTracker,
    request_id: str
) -> Optional[dict]:
    """Pure retrieval function."""
    doc_ref = db_client.collection('enriched_events').document(event_id)
    doc = await doc_ref.get()
    
    # Track Firestore read cost
    cost_tracker.track_firestore_operation(
        operation="read",
        document_count=1,
        is_write=False,
        collection="enriched_events",
        request_id=request_id,
        metadata={"event_id": event_id}
    )
    
    if doc.exists:
        return doc.to_dict()
    return None


async def query_events(
    filters: dict,
    db_client: firestore.AsyncClient,
    cost_tracker: CostTracker,
    request_id: str,
    limit: int = 100
) -> list:
    """Query with structured filters."""
    query = db_client.collection('enriched_events')
    
    # Apply filters
    if 'date_range' in filters:
        query = query.where('event_date', '>=', filters['date_range']['start'])
        query = query.where('event_date', '<=', filters['date_range']['end'])

    if 'max_price' in filters:
        query = query.where('price_amount', '<=', filters['max_price'])

    if 'city' in filters:
        query = query.where('venue_city', '==', filters['city'])

    if 'category' in filters:
        query = query.where('event_category', '==', filters['category'])

    # Execute query
    results = []
    async for doc in query.limit(limit).stream():
        results.append(doc.to_dict())
    
    # Track Firestore read cost
    cost_tracker.track_firestore_operation(
        operation="read",
        document_count=len(results),
        is_write=False,
        collection="enriched_events",
        request_id=request_id,
        metadata={"filters": filters, "result_count": len(results)}
    )
    
    return results


async def store_enriched_event(
    event_data: dict,
    raw_event_id: str,
    perceptual_hash: str,
    db_client: firestore.AsyncClient,
    cost_tracker: CostTracker,
    request_id: str
) -> dict:
    """Store enriched event in Firestore with cost tracking."""
    # Flatten and store in Firestore
    flat_data = flatten_for_firestore(event_data)
    flat_data['raw_event_id'] = raw_event_id
    flat_data['perceptual_hash'] = perceptual_hash
    flat_data['created_at'] = firestore.SERVER_TIMESTAMP
    
    await db_client.collection('enriched_events').document(raw_event_id).set(flat_data)
    
    # Track Firestore write cost
    cost_tracker.track_firestore_operation(
        operation="write",
        document_count=1,
        is_write=True,
        collection="enriched_events",
        request_id=request_id,
        metadata={"event_id": raw_event_id}
    )
    
    logger.log_api_call(
        service="firestore",
        operation="store_enriched_event",
        request={"event_id": raw_event_id, "hash": perceptual_hash},
        response={"success": True},
        duration_ms=0,
        cost_usd=cost_tracker.get_request_cost(request_id)['total_cost_usd']
    )
    
    return {'enriched_event_id': raw_event_id}


def flatten_for_firestore(event_data: dict) -> dict:
    """Flatten nested structure for efficient Firestore queries."""
    flat = {}
    
    # Core event fields
    if 'event' in event_data:
        event = event_data['event']
        flat['event_name'] = event.get('name')
        flat['event_date'] = event.get('date')
        flat['event_description'] = event.get('description')
        flat['event_category'] = event.get('category')
    
    # Venue fields (flattened)
    if 'venue' in event_data:
        venue = event_data['venue']
        flat['venue_name'] = venue.get('name')
        flat['venue_address'] = venue.get('address')
        flat['venue_type'] = venue.get('type')
        
        if 'coordinates' in venue:
            coords = venue['coordinates']
            flat['venue_lat'] = coords.get('lat')
            flat['venue_lng'] = coords.get('lng')
    
    # Price fields (flattened)
    if 'price' in event_data:
        price = event_data['price']
        flat['price_amount'] = price.get('amount')
        flat['price_currency'] = price.get('currency')
    
    # Search optimization
    search_parts = []
    if flat.get('event_name'):
        search_parts.append(flat['event_name'])
    if flat.get('event_description'):
        search_parts.append(flat['event_description'])
    if flat.get('venue_name'):
        search_parts.append(flat['venue_name'])
    if 'entities' in event_data:
        search_parts.extend([e.get('name', '') for e in event_data['entities']])
    
    flat['search_text'] = ' '.join(search_parts).lower()
    
    # Keep nested for complex data
    flat['entities'] = event_data.get('entities', [])
    flat['enrichment'] = event_data.get('enrichment', {})
    
    return flat


async def register_entities(
    entities: List[dict],
    db_client: firestore.AsyncClient,
    cost_tracker: CostTracker,
    request_id: str
) -> List[str]:
    """Register or retrieve existing entities."""
    entity_ids = []
    
    for entity in entities:
        canonical_name = normalize_entity_name(entity['name'], entity['type'])
        
        # Check if entity exists
        existing_query = db_client.collection('entity_registry')\
            .where('canonical_name', '==', canonical_name)\
            .where('type', '==', entity['type'])\
            .limit(1)
        
        existing_docs = [doc async for doc in existing_query.stream()]
        
        if existing_docs:
            entity_ids.append(existing_docs[0].id)
        else:
            # Create new entity
            entity_id = str(uuid.uuid4())
            entity_doc = {
                'name': entity['name'],
                'type': entity['type'],
                'canonical_name': canonical_name,
                'metadata': entity.get('metadata', {}),
                'appears_in_events': [],
                'created_at': firestore.SERVER_TIMESTAMP
            }
            
            await db_client.collection('entity_registry').document(entity_id).set(entity_doc)
            entity_ids.append(entity_id)
    
    # Track Firestore operations
    cost_tracker.track_firestore_operation(
        operation="read",
        document_count=len(entities),
        is_write=False,
        collection="entity_registry",
        request_id=request_id,
        metadata={"operation": "entity_lookup"}
    )
    
    new_entities = len(entities) - len([e for e in entities if any(existing_docs)])
    if new_entities > 0:
        cost_tracker.track_firestore_operation(
            operation="write",
            document_count=new_entities,
            is_write=True,
            collection="entity_registry",
            request_id=request_id,
            metadata={"operation": "entity_creation"}
        )
    
    return entity_ids


def normalize_entity_name(name: str, entity_type: str = None) -> str:
    """Create canonical name for entity deduplication."""
    # Lowercase, remove special chars, sort words
    cleaned = name.lower().strip()
    cleaned = ''.join(c for c in cleaned if c.isalnum() or c.isspace())
    words = sorted(cleaned.split())
    canonical = ' '.join(words)
    
    # Add type suffix for uniqueness
    if entity_type:
        canonical = f"{canonical}_{entity_type.lower()}"
    
    return canonical
