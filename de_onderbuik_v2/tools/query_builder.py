"""
Pure functions for building Firestore queries from parsed intents.
"""

from typing import Dict, Any, List
from datetime import datetime


def construct_firestore_query(
    parsed_intent: dict,
    collection: str
) -> dict:
    """Build Firestore query from parsed intent.

    Pure function that transforms intent to query structure.
    """
    query_parts = []

    # Date filters (using flattened field)
    if date_range := parsed_intent.get('filters', {}).get('date_range'):
        query_parts.append(('event_date', '>=', date_range['start']))
        query_parts.append(('event_date', '<=', date_range['end']))

    # Price filters (using flattened field)
    if max_price := parsed_intent.get('filters', {}).get('max_price'):
        query_parts.append(('price_amount', '<=', max_price))

    # Location filters (using flattened fields)
    if city := parsed_intent.get('filters', {}).get('city'):
        query_parts.append(('venue_city', '==', city))

    if venue := parsed_intent.get('filters', {}).get('venue_name'):
        query_parts.append(('venue_name', '==', venue))

    # Category filter
    if category := parsed_intent.get('filters', {}).get('category'):
        query_parts.append(('event_category', '==', category))

    # Text search (basic containment)
    if search_text := parsed_intent.get('filters', {}).get('search_text'):
        # Use lowercase search_text field
        query_parts.append(('search_text', '>=', search_text.lower()))
        query_parts.append(('search_text', '<=', search_text.lower() + '\uf8ff'))

    return {
        'collection': collection,
        'where': query_parts,
        'order_by': parsed_intent.get('sort', {'field': 'event_date', 'direction': 'asc'}),
        'limit': parsed_intent.get('limit', 10)
    }


def passes_filters(doc_data: dict, filters: dict) -> bool:
    """Check if document passes all filters.

    Used for post-filtering in hybrid search.
    """
    # Debug print for troubleshooting
    # print(f"DEBUG: doc_data={doc_data}, filters={filters}")
    # Date range check
    if 'date_range' in filters:
        event_date = doc_data.get('event_date')
        if event_date:
            try:
                # Handle both datetime objects and strings
                if isinstance(event_date, str):
                    event_date = datetime.fromisoformat(event_date.replace('Z', '+00:00'))
                
                start_date = filters['date_range']['start']
                end_date = filters['date_range']['end']
                
                if isinstance(start_date, str):
                    start_date = datetime.fromisoformat(start_date.replace('Z', '+00:00'))
                if isinstance(end_date, str):
                    end_date = datetime.fromisoformat(end_date.replace('Z', '+00:00'))
                
                if not (start_date <= event_date <= end_date):
                    return False
            except (ValueError, TypeError):
                # Skip date filtering if parsing fails
                pass

    # Price check - try both 'price_amount' and 'price' fields
    if 'max_price' in filters:
        price = doc_data.get('price_amount') or doc_data.get('price')
        # Missing price should be treated as no limit (should pass)
        if price is not None and price > filters['max_price']:
            return False
    
    # Minimum price check
    if 'min_price' in filters:
        price = doc_data.get('price_amount') or doc_data.get('price')
        # Missing price should be treated as no limit (should pass)
        if price is not None and price < filters['min_price']:
            return False

    # Location check
    if 'city' in filters:
        venue_city = doc_data.get('venue_city')
        if venue_city is None or venue_city != filters['city']:
            return False

    # Direct venue_city check (used in tests)
    if 'venue_city' in filters:
        venue_city = doc_data.get('venue_city')
        if venue_city is None or venue_city != filters['venue_city']:
            return False

    # Category check
    if 'category' in filters:
        event_category = doc_data.get('event_category')
        if event_category is None or event_category != filters['category']:
            return False

    # Direct event_category check (used in tests)
    if 'event_category' in filters:
        event_category = doc_data.get('event_category')
        if event_category is None or event_category != filters['event_category']:
            return False

    # Venue name check
    if 'venue_name' in filters:
        venue_name = doc_data.get('venue_name')
        if venue_name is None or venue_name != filters['venue_name']:
            return False

    return True


def build_search_filters_from_query(query: str) -> Dict[str, Any]:
    """Extract structured filters from natural language query."""
    filters = {}
    query_lower = query.lower()
    
    # Price extraction
    import re
    price_patterns = [
        r'under\s*€?(\d+)',
        r'below\s*€?(\d+)',
        r'less\s+than\s*€?(\d+)',
        r'max\s*€?(\d+)',
        r'€(\d+)\s*or\s*less'
    ]
    
    for pattern in price_patterns:
        match = re.search(pattern, query_lower)
        if match:
            filters['max_price'] = int(match.group(1))
            break
    
    # City extraction
    dutch_cities = [
        'amsterdam', 'rotterdam', 'the hague', 'utrecht', 'eindhoven',
        'tilburg', 'groningen', 'almere', 'breda', 'nijmegen', 'enschede',
        'haarlem', 'arnhem', 'zaanstad', 'amersfoort', 'apeldoorn'
    ]
    
    for city in dutch_cities:
        if city in query_lower:
            filters['city'] = city.title()
            break
    
    # Time range extraction
    time_keywords = {
        'today': 0,
        'tomorrow': 1,
        'this weekend': 7,
        'this week': 7,
        'next week': 14,
        'this month': 30
    }
    
    for keyword, days in time_keywords.items():
        if keyword in query_lower:
            from datetime import datetime, timedelta
            now = datetime.now()
            filters['date_range'] = {
                'start': now.isoformat(),
                'end': (now + timedelta(days=days)).isoformat()
            }
            break
    
    # Category extraction
    categories = ['music', 'concert', 'festival', 'conference', 'sports', 'workshop', 'theater', 'comedy']
    for category in categories:
        if category in query_lower:
            filters['category'] = category
            break
    
    return filters


def extract_semantic_keywords(query: str) -> List[str]:
    """Extract keywords for semantic search."""
    # Remove common stop words
    stop_words = {
        'the', 'a', 'an', 'and', 'or', 'but', 'in', 'on', 'at', 'to', 'for',
        'of', 'with', 'by', 'from', 'up', 'about', 'into', 'through', 'during',
        'before', 'after', 'above', 'below', 'between', 'among', 'i', 'you',
        'he', 'she', 'it', 'we', 'they', 'is', 'are', 'was', 'were', 'be',
        'been', 'being', 'have', 'has', 'had', 'do', 'does', 'did', 'will',
        'would', 'could', 'should', 'may', 'might', 'can', 'what', 'where',
        'when', 'why', 'how', 'find', 'show', 'get', 'events', 'event'
    }
    
    words = query.lower().split()
    keywords = [word.strip('.,!?;:') for word in words if word not in stop_words and len(word) > 2]
    
    return keywords


def determine_query_intent(query: str) -> Dict[str, Any]:
    """Determine the intent of a natural language query."""
    query_lower = query.lower()
    
    # Check for entity lookup patterns
    entity_patterns = [
        r'what\s+is\s+the\s+(\w+)\s+of\s+(.+)',
        r'(\w+)\s+of\s+(.+)',
        r'find\s+(\w+)\s+for\s+(.+)'
    ]
    
    for pattern in entity_patterns:
        import re
        match = re.search(pattern, query_lower)
        if match:
            return {
                'type': 'entity_lookup',
                'metadata_field': match.group(1),
                'entity_name': match.group(2),
                'confidence': 0.8
            }
    
    # Check for structured query indicators
    structured_indicators = ['under', 'below', 'before', 'after', 'in', 'at', 'on', 'this', 'next']
    has_structured = any(indicator in query_lower for indicator in structured_indicators)
    
    # Check for semantic query indicators
    semantic_indicators = ['like', 'similar', 'vibes', 'style', 'type of', 'kind of', 'feel']
    has_semantic = any(indicator in query_lower for indicator in semantic_indicators)
    
    if has_structured and has_semantic:
        return {
            'type': 'hybrid',
            'confidence': 0.7,
            'structured_part': extract_structured_part(query),
            'semantic_part': extract_semantic_part(query)
        }
    elif has_structured:
        return {
            'type': 'structured',
            'confidence': 0.8,
            'filters': build_search_filters_from_query(query)
        }
    elif has_semantic:
        return {
            'type': 'semantic',
            'confidence': 0.8,
            'semantic_query': query,
            'keywords': extract_semantic_keywords(query)
        }
    else:
        # Default to semantic search for general queries
        return {
            'type': 'semantic',
            'confidence': 0.6,
            'semantic_query': query,
            'keywords': extract_semantic_keywords(query)
        }


def extract_structured_part(query: str) -> str:
    """Extract the structured part of a hybrid query."""
    # Simple implementation - in practice, this would be more sophisticated
    structured_keywords = ['under', 'below', 'before', 'after', 'in', 'at', 'on', 'this', 'next']
    words = query.split()
    
    structured_words = []
    for i, word in enumerate(words):
        if word.lower() in structured_keywords:
            # Include the keyword and surrounding context
            start = max(0, i-1)
            end = min(len(words), i+3)
            structured_words.extend(words[start:end])
    
    return ' '.join(structured_words)


def extract_semantic_part(query: str) -> str:
    """Extract the semantic part of a hybrid query."""
    # Simple implementation - remove structured parts
    semantic_keywords = ['like', 'similar', 'vibes', 'style', 'type of', 'kind of', 'feel']
    
    for keyword in semantic_keywords:
        if keyword in query.lower():
            # Find the part after the semantic keyword
            parts = query.lower().split(keyword)
            if len(parts) > 1:
                return parts[1].strip()
    
    # Fallback to full query
    return query
