"""
Query operations for enriched event data.
"""

from google.cloud import firestore
from google.cloud import aiplatform
from typing import Optional, List, Callable
from datetime import datetime
import uuid

from utils.logging_config import get_logger
from utils.cost_tracker import CostTracker
from tools.query_builder import passes_filters


logger = get_logger(__name__)


async def query_enriched_events(
    user_query: str,
    intent: dict,
    db_client: firestore.AsyncClient,
    vector_client: Optional[aiplatform.MatchingEngineIndexEndpoint],
    embedding_generator: Callable,
    cost_tracker: CostTracker,
    request_id: Optional[str] = None,
    limit: int = 10
) -> dict:
    """Smart query routing based on parsed intent with comprehensive logging and cost tracking."""
    if not request_id:
        request_id = str(uuid.uuid4())
    
    start_time = datetime.utcnow()
    
    results = []
    
    if intent['type'] == 'structured':
        # Date/price/location queries with Firestore read tracking
        results = await query_firestore_structured(
            db_client=db_client,
            filters=intent['filters'],
            cost_tracker=cost_tracker,
            request_id=request_id,
            limit=limit
        )
        
    elif intent['type'] == 'semantic':
        # Similarity-based queries with vector search cost
        if vector_client:
            embedding = await embedding_generator(intent['semantic_query'])
            cost_tracker.track_vertex_ai_operation(
                operation="embedding_generation",
                request_id=request_id,
                metadata={"character_count": len(intent['semantic_query'])}
            )
            
            results = await query_vector_semantic(
                vector_client=vector_client,
                embedding=embedding,
                cost_tracker=cost_tracker,
                request_id=request_id
            )
        else:
            # Fallback to text search in Firestore
            results = await query_firestore_text_search(
                db_client=db_client,
                search_text=intent['semantic_query'],
                cost_tracker=cost_tracker,
                request_id=request_id,
                limit=limit
            )
        
    elif intent['type'] == 'entity_lookup':
        # Specific entity metadata with Firestore read
        entity_result = await lookup_entity_metadata(
            db_client=db_client,
            entity_name=intent['entity_name'],
            metadata_field=intent['metadata_field'],
            cost_tracker=cost_tracker,
            request_id=request_id
        )
        # Wrap in list to match expected format
        results = [entity_result] if entity_result.get('found') else []
        
    else:  # hybrid
        # Combined structured + semantic with both costs
        if vector_client:
            embedding = await embedding_generator(intent['semantic_query'])
            cost_tracker.track_vertex_ai_operation(
                operation="embedding_generation",
                request_id=request_id,
                metadata={"character_count": len(intent['semantic_query'])}
            )
            
            results = await hybrid_search(
                db_client=db_client,
                vector_client=vector_client,
                embedding=embedding,
                filters=intent.get('filters', {}),
                cost_tracker=cost_tracker,
                request_id=request_id
            )
        else:
            # Fallback to structured search only
            results = await query_firestore_structured(
                db_client=db_client,
                filters=intent.get('filters', {}),
                cost_tracker=cost_tracker,
                request_id=request_id,
                limit=limit
            )
    
    # Log complete query processing
    duration_ms = (datetime.utcnow() - start_time).total_seconds() * 1000
    logger.log_workflow_step(
        workflow="query_processing",
        step="complete",
        input_data={"query": user_query, "intent_type": intent['type']},
        output_data={"result_count": len(results), "intent": intent},
        duration_ms=duration_ms
    )
    
    # Log cost summary
    cost_tracker.log_request_summary(request_id)
    cost_summary = cost_tracker.get_request_cost(request_id)
    total_cost = cost_summary.get('total_cost_usd', 0.0) if cost_summary else 0.0
    
    return {
        'query': user_query,
        'intent': intent,
        'results': results,
        'request_id': request_id,
        'total_cost_usd': total_cost
    }


async def query_firestore_structured(
    db_client: firestore.AsyncClient,
    filters: dict,
    cost_tracker: CostTracker,
    request_id: str,
    limit: int = 10
) -> list:
    """Execute structured Firestore query."""
    query = db_client.collection('enriched_events')
    
    # Apply filters
    if 'date_range' in filters:
        start_date = filters['date_range']['start']
        end_date = filters['date_range']['end']
        
        # Convert ISO strings to datetime if needed
        if isinstance(start_date, str):
            from datetime import datetime
            start_date = datetime.fromisoformat(start_date.replace('Z', '+00:00'))
        if isinstance(end_date, str):
            from datetime import datetime
            end_date = datetime.fromisoformat(end_date.replace('Z', '+00:00'))
            
        query = query.where('event_date', '>=', start_date)
        query = query.where('event_date', '<=', end_date)

    if 'max_price' in filters:
        query = query.where('price_amount', '<=', filters['max_price'])

    if 'city' in filters:
        query = query.where('venue_city', '==', filters['city'])

    if 'venue_name' in filters:
        query = query.where('venue_name', '==', filters['venue_name'])

    if 'category' in filters:
        query = query.where('event_category', '==', filters['category'])

    # Execute and return
    results = []
    docs = await query.order_by('event_date').limit(limit).get()
    for doc in docs:
        results.append(doc.to_dict())
    
    # Track Firestore read cost
    cost_tracker.track_firestore_operation(
        operation="read",
        document_count=len(results),
        is_write=False,
        collection="enriched_events",
        request_id=request_id,
        metadata={"query_type": "structured", "filters": filters}
    )
    
    return results


async def query_firestore_text_search(
    db_client: firestore.AsyncClient,
    search_text: str,
    cost_tracker: CostTracker,
    request_id: str,
    limit: int = 10
) -> list:
    """Execute text search in Firestore using search_text field."""
    search_lower = search_text.lower()
    
    # Use Firestore's string prefix search
    query = db_client.collection('enriched_events')\
        .where('search_text', '>=', search_lower)\
        .where('search_text', '<=', search_lower + '\uf8ff')\
        .limit(limit)
    
    results = []
    docs = await query.get()
    for doc in docs:
        results.append(doc.to_dict())
    
    # Track Firestore read cost
    cost_tracker.track_firestore_operation(
        operation="read",
        document_count=len(results),
        is_write=False,
        collection="enriched_events",
        request_id=request_id,
        metadata={"query_type": "text_search", "search_text": search_text}
    )
    
    return results


async def query_vector_semantic(
    vector_client: aiplatform.MatchingEngineIndexEndpoint,
    embedding: List[float],
    cost_tracker: CostTracker,
    request_id: str,
    top_k: int = 10
) -> list:
    """Execute semantic vector search."""
    try:
        # Search for similar events
        neighbors = await vector_client.find_neighbors(
            deployed_index_id='events_semantic',
            queries=[embedding],
            num_neighbors=top_k
        )
        
        # Track Vector Search cost
        cost_tracker.track_vertex_ai_operation(
            operation="vector_search",
            request_id=request_id,
            metadata={"result_count": len(neighbors[0]) if neighbors else 0}
        )
        
        # Extract results with similarity scores
        results = []
        if neighbors:
            for neighbor in neighbors[0]:
                result = {
                    'firestore_id': neighbor.datapoint.metadata.get('firestore_id'),
                    'similarity_score': 1.0 - neighbor.distance,  # Convert distance to similarity
                    'metadata': neighbor.datapoint.metadata
                }
                results.append(result)
        
        return results
        
    except Exception as e:
        logger.log_error(
            error_type="vector_search_failed",
            error_message=str(e),
            context={"request_id": request_id}
        )
        return []


async def hybrid_search(
    db_client: firestore.AsyncClient,
    vector_client: aiplatform.MatchingEngineIndexEndpoint,
    embedding: List[float],
    filters: dict,
    cost_tracker: CostTracker,
    request_id: str,
    top_k: int = 10
) -> list:
    """Combine structured and semantic search."""
    
    # Get semantic candidates (wider net)
    semantic_results = await query_vector_semantic(
        vector_client=vector_client,
        embedding=embedding,
        cost_tracker=cost_tracker,
        request_id=request_id,
        top_k=50  # Get more candidates
    )
    
    # Apply structured filters on candidates
    filtered = []
    firestore_ids = [r['firestore_id'] for r in semantic_results if r.get('firestore_id')]
    
    for firestore_id in firestore_ids:
        doc = await db_client.collection('enriched_events').document(firestore_id).get()
        if doc.exists:
            doc_data = doc.to_dict()
            
            # Check filters
            if passes_filters(doc_data, filters):
                # Add similarity score
                similarity = next((r['similarity_score'] for r in semantic_results if r['firestore_id'] == firestore_id), 0.0)
                doc_data['_similarity_score'] = similarity
                filtered.append(doc_data)
    
    # Track additional Firestore reads
    cost_tracker.track_firestore_operation(
        operation="read",
        document_count=len(firestore_ids),
        is_write=False,
        collection="enriched_events",
        request_id=request_id,
        metadata={"query_type": "hybrid", "candidates_checked": len(firestore_ids)}
    )
    
    # Sort by combined score (similarity + relevance)
    return sorted(filtered, key=lambda x: x['_similarity_score'], reverse=True)[:top_k]


async def lookup_entity_metadata(
    db_client: firestore.AsyncClient,
    entity_name: str,
    metadata_field: str,
    cost_tracker: CostTracker,
    request_id: str
) -> dict:
    """Look up specific entity metadata."""
    from .firestore_ops import normalize_entity_name
    
    canonical_name = normalize_entity_name(entity_name)
    
    # Query entity registry
    query = db_client.collection('entity_registry').where('canonical_name', '==', canonical_name).limit(1)
    results = await query.get()
    
    # Track Firestore read cost
    cost_tracker.track_firestore_operation(
        operation="read",
        document_count=1,
        is_write=False,
        collection="entity_registry",
        request_id=request_id,
        metadata={"entity": entity_name, "field": metadata_field}
    )
    
    if not results:
        return {'found': False, 'entity': entity_name}
    
    entity = results[0].to_dict()
    return {
        'found': True,
        'entity': entity_name,
        'field': metadata_field,
        'value': entity.get('metadata', {}).get(metadata_field),
        'all_metadata': entity.get('metadata', {})
    }


def passes_filters(doc_data: dict, filters: dict) -> bool:
    """Check if document passes all filters."""
    # Date range check
    if 'date_range' in filters:
        event_date = doc_data.get('event_date')
        if event_date and not (filters['date_range']['start'] <= event_date <= filters['date_range']['end']):
            return False
    
    # Price check
    if 'max_price' in filters:
        price = doc_data.get('price_amount')
        if price is not None and price > filters['max_price']:
            return False
    
    # Location check
    if 'city' in filters:
        if doc_data.get('venue_city') != filters['city']:
            return False
    
    # Category check
    if 'category' in filters:
        if doc_data.get('event_category') != filters['category']:
            return False
    
    return True
