"""
Named entity recognition and classification tools.
"""

from typing import List, Dict, Any, Optional
import re
from datetime import datetime
from collections import defaultdict


async def extract_named_entities(
    text: str,
    context: Optional[dict] = None
) -> List[Dict[str, Any]]:
    """Extract all named entities from text.

    Returns:
        [
            {"name": str, "type": str, "confidence": float, "context": str}
        ]
    """
    # This is a simplified implementation
    # In production, you'd use spaCy, Hugging Face transformers, or LLM-based NER
    
    entities = []
    
    # Simple regex patterns for common entity types
    patterns = {
        'DATE': [
            r'\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b',  # 12/25/2024
            r'\b\d{1,2}\s+(january|february|march|april|may|june|july|august|september|october|november|december)\s+\d{2,4}\b',
            r'\b(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b'
        ],
        'TIME': [
            r'\b\d{1,2}:\d{2}\s*(am|pm|AM|PM)?\b',
            r'\b\d{1,2}h\d{2}\b'
        ],
        'PRICE': [
            r'€\s*\d+(?:[.,]\d{2})?',
            r'\$\s*\d+(?:[.,]\d{2})?',
            r'\b\d+(?:[.,]\d{2})?\s*(?:euro|euros|dollar|dollars)\b'
        ],
        'PERSON': [
            # This would be more sophisticated in practice
            r'\b[A-Z][a-z]+\s+[A-Z][a-z]+\b'  # Simple pattern for names
        ]
    }
    
    for entity_type, type_patterns in patterns.items():
        for pattern in type_patterns:
            matches = re.finditer(pattern, text, re.IGNORECASE)
            for match in matches:
                entity_text = match.group().strip()
                
                # Basic confidence scoring
                confidence = 0.8 if entity_type in ['DATE', 'TIME', 'PRICE'] else 0.6
                
                entities.append({
                    'name': entity_text,
                    'type': entity_type,
                    'confidence': confidence,
                    'context': text[max(0, match.start()-20):match.end()+20],
                    'start_pos': match.start(),
                    'end_pos': match.end()
                })
    
    # Remove duplicates
    seen = set()
    unique_entities = []
    for entity in entities:
        key = (entity['name'].lower(), entity['type'])
        if key not in seen:
            seen.add(key)
            unique_entities.append(entity)
    
    return unique_entities


def classify_entity_for_enrichment(
    entity: dict,
    event_context: dict
) -> dict:
    """Determine enrichment strategy for entity.

    Returns:
        {"entity": dict, "enrichment_type": str, "priority": int}
    """
    entity_type = entity.get('type', '').upper()
    entity_name = entity.get('name', '').lower()
    
    # Determine enrichment type and priority
    if entity_type == 'PERSON':
        # Likely performer/artist
        enrichment_type = "performer_profile"
        priority = 5
        
        # Higher priority for main performers (heuristic)
        if any(keyword in entity_name for keyword in ['dj', 'mc', 'band']):
            priority = 8
            
    elif entity_type == 'ORGANIZATION':
        # Could be venue, organizer, or sponsor
        enrichment_type = "organization_profile"
        priority = 4
        
        # Higher priority for venues
        if any(keyword in entity_name for keyword in ['venue', 'club', 'hall', 'theater', 'arena']):
            priority = 7
            enrichment_type = "venue_profile"
            
    elif entity_type == 'LOCATION':
        # Geographic location
        enrichment_type = "location_info"
        priority = 3
        
    elif entity_type == 'DATE':
        # Event date
        enrichment_type = "date_validation"
        priority = 9  # High priority for event timing
        
    elif entity_type == 'TIME':
        # Event time
        enrichment_type = "time_validation"
        priority = 8
        
    elif entity_type == 'PRICE':
        # Ticket price
        enrichment_type = "price_validation"
        priority = 6
        
    else:
        # Unknown entity type
        enrichment_type = "general_search"
        priority = 2
    
    return {
        "entity": entity,
        "enrichment_type": enrichment_type,
        "priority": priority,
        "search_strategy": _get_search_strategy(enrichment_type)
    }


def _get_search_strategy(enrichment_type: str) -> dict:
    """Get search strategy for entity enrichment type."""
    strategies = {
        "performer_profile": {
            "search_terms": ["spotify", "biography", "tour dates", "discography"],
            "sources": ["spotify", "bandcamp", "official website"],
            "metadata_fields": ["spotify_id", "genre", "social_media"]
        },
        "venue_profile": {
            "search_terms": ["address", "capacity", "upcoming events", "contact"],
            "sources": ["official website", "google maps", "ticketing platforms"],
            "metadata_fields": ["address", "capacity", "website", "phone"]
        },
        "organization_profile": {
            "search_terms": ["about", "events", "contact", "website"],
            "sources": ["official website", "social media"],
            "metadata_fields": ["website", "description", "social_media"]
        },
        "location_info": {
            "search_terms": ["address", "coordinates", "nearby venues"],
            "sources": ["google maps", "wikipedia"],
            "metadata_fields": ["coordinates", "description", "nearby_venues"]
        },
        "date_validation": {
            "search_terms": ["event calendar", "schedule"],
            "sources": ["event platforms"],
            "metadata_fields": ["confirmed_date", "event_duration"]
        },
        "time_validation": {
            "search_terms": ["doors open", "start time", "schedule"],
            "sources": ["event platforms", "venue website"],
            "metadata_fields": ["doors_open", "start_time", "end_time"]
        },
        "price_validation": {
            "search_terms": ["ticket price", "admission", "cost"],
            "sources": ["ticketing platforms", "venue website"],
            "metadata_fields": ["price_confirmed", "early_bird", "vip_options"]
        },
        "general_search": {
            "search_terms": ["information", "details"],
            "sources": ["web search"],
            "metadata_fields": ["description"]
        }
    }
    
    return strategies.get(enrichment_type, strategies["general_search"])


def filter_entities_by_confidence(
    entities: List[Dict[str, Any]],
    min_confidence: float = 0.5
) -> List[Dict[str, Any]]:
    """Filter entities by confidence threshold."""
    return [entity for entity in entities if entity.get('confidence', 0) >= min_confidence]


def group_entities_by_type(entities: List[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
    """Group entities by their type."""
    grouped = {}
    for entity in entities:
        entity_type = entity.get('type', 'UNKNOWN')
        if entity_type not in grouped:
            grouped[entity_type] = []
        grouped[entity_type].append(entity)
    
    return grouped


def aggregate_poster_analyses(
    poster_analyses: List[Dict[str, Any]],
    original_image_path: str,
    total_segments: int
) -> Dict[str, Any]:
    """Aggregate analysis results from multiple poster segments.
    
    Args:
        poster_analyses: List of analysis results from individual poster segments
        original_image_path: Path to the original image
        total_segments: Total number of segments processed
        
    Returns:
        Aggregated entities, events, and processing summary
    """
    all_entities = []
    all_events = []
    segment_summaries = []
    
    # Process each poster analysis
    for analysis in poster_analyses:
        poster_data = analysis.get('poster_analysis', {})
        segment_meta = analysis.get('segment_metadata', {})
        
        # Extract entities with segment context
        entities = poster_data.get('entities', [])
        for entity in entities:
            entity['source_segment'] = segment_meta.get('segment_id', 'unknown')
            entity['segment_bbox'] = segment_meta.get('bbox', [])
            entity['segment_confidence'] = segment_meta.get('confidence', 0.0)
            all_entities.append(entity)
        
        # Extract event data
        if poster_data.get('event_name'):
            event = {
                'event_name': poster_data.get('event_name'),
                'date_time': poster_data.get('date_time'),
                'location': poster_data.get('location'),
                'description': poster_data.get('description'),
                'price_info': poster_data.get('price_info'),
                'confidence': poster_data.get('confidence', 0.0),
                'source_segment': segment_meta.get('segment_id', 'unknown'),
                'segment_bbox': segment_meta.get('bbox', []),
                'entities': entities
            }
            all_events.append(event)
        
        # Track segment processing summary
        segment_summaries.append({
            'segment_id': segment_meta.get('segment_id', 'unknown'),
            'entities_found': len(entities),
            'event_found': bool(poster_data.get('event_name')),
            'confidence': poster_data.get('confidence', 0.0),
            'dimensions': segment_meta.get('dimensions', [0, 0])
        })
    
    # Deduplicate entities across segments
    deduplicated_entities = deduplicate_entities_across_segments(all_entities)
    
    # Generate processing summary
    summary = {
        'original_image_path': original_image_path,
        'total_segments_processed': total_segments,
        'segments_with_events': len([s for s in segment_summaries if s['event_found']]),
        'total_entities_found': len(all_entities),
        'unique_entities_found': len(deduplicated_entities),
        'average_confidence': sum(s['confidence'] for s in segment_summaries) / max(len(segment_summaries), 1),
        'segment_summaries': segment_summaries,
        'processing_timestamp': datetime.utcnow().isoformat(),
        'entity_types_found': list(set(e.get('type', 'UNKNOWN') for e in deduplicated_entities))
    }
    
    return {
        'aggregated_entities': deduplicated_entities,
        'aggregated_events': all_events,
        'processing_summary': summary
    }


def deduplicate_entities_across_segments(entities: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Remove duplicate entities found across multiple poster segments.
    
    Args:
        entities: List of entities from all segments
        
    Returns:
        Deduplicated list of entities with source segment information
    """
    # Group entities by name and type for deduplication
    entity_groups = defaultdict(list)
    
    for entity in entities:
        key = f"{entity.get('name', '').lower()}_{entity.get('type', 'UNKNOWN')}"
        entity_groups[key].append(entity)
    
    deduplicated = []
    
    for key, group in entity_groups.items():
        if len(group) == 1:
            # Single occurrence, keep as is
            deduplicated.append(group[0])
        else:
            # Multiple occurrences, merge information
            merged_entity = merge_duplicate_entities(group)
            deduplicated.append(merged_entity)
    
    return deduplicated


def merge_duplicate_entities(entity_group: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Merge duplicate entities found across segments.
    
    Args:
        entity_group: List of duplicate entities
        
    Returns:
        Merged entity with combined information
    """
    # Use the entity with highest confidence as base
    base_entity = max(entity_group, key=lambda e: e.get('confidence', 0.0))
    
    # Collect all source segments
    source_segments = []
    segment_bboxes = []
    confidences = []
    
    for entity in entity_group:
        if entity.get('source_segment'):
            source_segments.append(entity['source_segment'])
        if entity.get('segment_bbox'):
            segment_bboxes.append(entity['segment_bbox'])
        if entity.get('confidence'):
            confidences.append(entity['confidence'])
    
    # Create merged entity
    merged = {
        'name': base_entity.get('name', ''),
        'type': base_entity.get('type', 'UNKNOWN'),
        'role': base_entity.get('role', ''),
        'confidence': max(confidences) if confidences else 0.0,
        'context': base_entity.get('context', ''),
        'source_segments': list(set(source_segments)),  # Remove duplicates
        'segment_bboxes': segment_bboxes,
        'occurrence_count': len(entity_group),
        'average_confidence': sum(confidences) / len(confidences) if confidences else 0.0,
        'merged_from_segments': True
    }
    
    return merged


def aggregate_poster_analyses(
    poster_segments: List[Dict[str, Any]], 
    original_image_path: str,
    total_segments: int
) -> Dict[str, Any]:
    """
    Aggregate poster analyses from multiple segments.
    
    Args:
        poster_segments: List of segment analyses with entities and confidence
        original_image_path: Path to original image
        total_segments: Total number of segments processed
        
    Returns:
        Aggregated analysis with entities and confidence score
    """
    all_entities = []
    confidence_scores = []
    
    # Collect all entities and confidence scores
    for segment in poster_segments:
        entities = segment.get('entities', [])
        all_entities.extend(entities)
        
        segment_confidence = segment.get('confidence', 0.0)
        confidence_scores.append(segment_confidence)
    
    # Calculate overall confidence score
    confidence_score = sum(confidence_scores) / len(confidence_scores) if confidence_scores else 0.0
    
    # Deduplicate entities by name and type
    unique_entities = {}
    for entity in all_entities:
        key = (entity.get('name', ''), entity.get('type', ''))
        if key not in unique_entities:
            unique_entities[key] = entity
        else:
            # Keep the one with higher confidence
            if entity.get('confidence', 0) > unique_entities[key].get('confidence', 0):
                unique_entities[key] = entity
    
    aggregated_entities = list(unique_entities.values())
    
    # Create processing summary for compatibility with other parts of the system
    processing_summary = {
        'total_segments': total_segments,
        'segments_processed': len(poster_segments),
        'original_image_path': original_image_path,
        'processing_timestamp': datetime.utcnow().isoformat(),
        'average_confidence': confidence_score,
        'entity_types_found': list(set(e.get('type', '') for e in aggregated_entities)),
        'total_entities_found': len(aggregated_entities)
    }
    
    return {
        'aggregated_entities': aggregated_entities,
        'entities': aggregated_entities,  # For compatibility with other tests
        'aggregated_events': [],  # For compatibility
        'confidence_score': confidence_score,
        'confidence': confidence_score,  # For compatibility with other tests
        'segment_count': len(poster_segments),  # For compatibility with other tests
        'processing_summary': processing_summary
    }
