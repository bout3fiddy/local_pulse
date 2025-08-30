"""
Storage operations for hybrid Firestore + Vertex AI Vector Search.
"""

from google.cloud import firestore
from google.cloud import aiplatform
from typing import Optional, Dict, List, Any, Callable
import uuid

from utils.logging_config import get_logger
from utils.cost_tracker import CostTracker
from tools.firestore_ops import register_entities, flatten_for_firestore
from tools.embeddings import generate_embedding


logger = get_logger(__name__)


async def store_enriched_event(
    event_data: dict,
    raw_event_id: str,
    perceptual_hash: str,
    db_client: firestore.AsyncClient,
    vector_client: Optional[aiplatform.MatchingEngineIndexEndpoint],
    embedding_generator: Callable,
    cost_tracker: CostTracker,
    request_id: str
) -> dict:
    """Store structured data in Firestore, embeddings in Vector Search."""
    
    # 1. Deduplicate and register entities
    entity_ids = await register_entities(
        event_data.get('entities', []),
        db_client,
        cost_tracker,
        request_id
    )
    
    # 2. Generate embedding for semantic search
    embedding_text = f"{event_data.get('event_name', '')} {event_data.get('description', '')}"
    embedding = await embedding_generator(embedding_text)
    
    # Track Vertex AI embedding generation cost
    cost_tracker.track_vertex_ai_operation(
        operation="embedding_generation",
        request_id=request_id,
        metadata={"character_count": len(embedding_text)}
    )
    
    # 3. Store embedding in Vector Search (if available)
    embedding_id = f"emb_{raw_event_id}"
    if vector_client:
        try:
            await vector_client.upsert_datapoint(
                index_id='events_semantic',
                datapoint_id=embedding_id,
                feature_vector=embedding,
                metadata={
                    'firestore_id': raw_event_id,
                    'event_date': event_data.get('event_date', '').isoformat() if hasattr(event_data.get('event_date', ''), 'isoformat') else str(event_data.get('event_date', '')),
                    'venue_name': event_data.get('venue_name', '')
                }
            )
        except Exception as e:
            logger.log_error(
                error_type="vector_storage_failed",
                error_message=str(e),
                context={"request_id": request_id, "embedding_id": embedding_id}
            )
    
    # 4. Flatten and store in Firestore
    flattened = flatten_for_firestore(event_data)
    flattened['entity_ids'] = entity_ids
    flattened['embedding_id'] = embedding_id
    flattened['perceptual_hash'] = perceptual_hash
    flattened['raw_event_id'] = raw_event_id
    
    await db_client.collection('enriched_events').document(raw_event_id).set(flattened)
    
    # Track Firestore write cost
    cost_tracker.track_firestore_operation(
        operation="write",
        document_count=1,
        is_write=True,
        collection="enriched_events",
        request_id=request_id,
        metadata={"event_id": raw_event_id}
    )
    
    return {
        'firestore_id': raw_event_id,
        'vector_id': embedding_id,
        'entity_ids': entity_ids
    }
