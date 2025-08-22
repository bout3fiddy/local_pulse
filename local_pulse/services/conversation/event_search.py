"""
Event search functionality for Local Pulse conversational queries.

This module provides functions for searching events in Firestore based on
parsed query filters and returning relevant results for conversational responses.

@author: Local Pulse Team
@version: 3.0.0
"""

from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional, Tuple
import re

from ...app.infrastructure.gcp import get_firestore_client
from ...app.core.config import settings
from ...utils.logger import get_logger
from .query_parser import QueryFilter


async def search_events_by_filters(filters: QueryFilter, limit: int = 10) -> List[Dict[str, Any]]:
    """
    Search events in Firestore based on parsed query filters.
    
    @param filters: QueryFilter object with search parameters
    @param limit: Maximum number of events to return
    @return: List of matching event dictionaries
    """
    logger = get_logger()
    logger.info(f"🔍 Searching events with filters: {filters}")
    
    try:
        firestore_client = get_firestore_client()
        collection_ref = firestore_client.collection(settings.FIRESTORE_COLLECTION)
        
        # Start with base query
        query = collection_ref
        
        # Apply date filters
        if filters.date_range:
            query = _apply_date_filters(query, filters.date_range)
        
        # Apply success filter (only return successful analyses)
        query = query.where("analysis_success", "==", True)
        
        # Limit results
        query = query.limit(limit * 3)  # Get more results for filtering
        
        # Execute query
        docs = query.stream()
        events = []
        
        for doc in docs:
            doc_data = doc.to_dict()
            if doc_data and doc_data.get("events"):
                # Extract events from document
                for event in doc_data["events"]:
                    if _event_matches_filters(event, filters):
                        # Add metadata from document
                        event_with_metadata = event.copy()
                        event_with_metadata["_document_id"] = doc.id
                        event_with_metadata["_timestamp"] = doc_data.get("timestamp")
                        event_with_metadata["_sender_id"] = doc_data.get("sender_id")
                        events.append(event_with_metadata)
                        
                        if len(events) >= limit:
                            break
            
            if len(events) >= limit:
                break
        
        # Sort by relevance/confidence
        events.sort(key=lambda x: x.get('extractionConfidence', 0), reverse=True)
        
        logger.info(f"✅ Found {len(events)} matching events")
        return events[:limit]
        
    except Exception as e:
        logger.error(f"❌ Failed to search events: {e}")
        return []


def _apply_date_filters(query, date_range: Tuple[str, str]):
    """Apply date filters to Firestore query."""
    start_date, end_date = date_range
    
    # Convert to datetime objects for comparison
    start_datetime = datetime.fromisoformat(start_date)
    end_datetime = datetime.fromisoformat(end_date) + timedelta(days=1)  # Include end day
    
    # Filter by document timestamp as a proxy for event dates
    # Note: For more precise filtering, we'd need to index event dates
    query = query.where("timestamp", ">=", start_datetime.isoformat())
    query = query.where("timestamp", "<=", end_datetime.isoformat())
    
    return query


def _event_matches_filters(event: Dict[str, Any], filters: QueryFilter) -> bool:
    """
    Check if an event matches the given filters.
    
    @param event: Event dictionary
    @param filters: QueryFilter object
    @return: True if event matches all filters
    """
    logger = get_logger()
    
    try:
        # Check venue filters
        if filters.venues and not _matches_venue_filter(event, filters.venues):
            logger.debug(f"Event filtered out by venue: {event.get('eventName', 'Unknown')}")
            return False
        
        # Check price filters
        if filters.price_range and not _matches_price_filter(event, filters.price_range):
            logger.debug(f"Event filtered out by price: {event.get('eventName', 'Unknown')}")
            return False
        
        if filters.is_free is not None and not _matches_free_filter(event, filters.is_free):
            logger.debug(f"Event filtered out by free filter: {event.get('eventName', 'Unknown')}")
            return False
        
        # Check artist filters
        if filters.artists and not _matches_artist_filter(event, filters.artists):
            logger.debug(f"Event filtered out by artist: {event.get('eventName', 'Unknown')}")
            return False
        
        # Check event type filters
        if filters.event_types and not _matches_event_type_filter(event, filters.event_types):
            logger.debug(f"Event filtered out by event type: {event.get('eventName', 'Unknown')}")
            return False
        
        # Check keyword filters
        if filters.keywords and not _matches_keyword_filter(event, filters.keywords):
            logger.debug(f"Event filtered out by keywords: {event.get('eventName', 'Unknown')}")
            return False
        
        # Check date filters (if not already filtered at query level)
        if filters.date_range and not _matches_date_filter(event, filters.date_range):
            logger.debug(f"Event filtered out by date: {event.get('eventName', 'Unknown')}")
            return False
        
        return True
        
    except Exception as e:
        logger.error(f"Error matching event filters: {e}")
        return False


def _matches_venue_filter(event: Dict[str, Any], venues: List[str]) -> bool:
    """Check if event matches venue filter."""
    venue_data = event.get('venue', {})
    if not venue_data:
        return False
    
    venue_name = venue_data.get('name', '').lower() if venue_data.get('name') else ''
    venue_address = venue_data.get('address', '').lower() if venue_data.get('address') else ''
    venue_details = venue_data.get('locationDetails', '').lower() if venue_data.get('locationDetails') else ''
    
    venue_text = f"{venue_name} {venue_address} {venue_details}"
    
    for venue_filter in venues:
        if venue_filter.lower() in venue_text:
            return True
    
    return False


def _matches_price_filter(event: Dict[str, Any], price_range: Tuple[float, float]) -> bool:
    """Check if event matches price range filter."""
    price_data = event.get('price', {})
    if not price_data:
        return True  # If no price info, don't filter out
    
    min_price, max_price = price_range
    
    # Check if it's a free event
    if price_data.get('isFree', False):
        return min_price == 0.0
    
    # Check price range
    event_price_range = price_data.get('priceRange', [])
    if event_price_range and len(event_price_range) >= 2:
        event_min, event_max = event_price_range[0], event_price_range[1]
        if event_min is not None and event_max is not None:
            # Check if price ranges overlap
            return not (event_min > max_price or event_max < min_price)
    
    return True


def _matches_free_filter(event: Dict[str, Any], is_free: bool) -> bool:
    """Check if event matches free/paid filter."""
    price_data = event.get('price', {})
    if not price_data:
        return not is_free  # If no price info, assume it's not free
    
    event_is_free = price_data.get('isFree', False)
    return event_is_free == is_free


def _matches_artist_filter(event: Dict[str, Any], artists: List[str]) -> bool:
    """Check if event matches artist filter."""
    event_artists = event.get('artists', [])
    if not event_artists:
        return False
    
    event_artists_text = ' '.join(event_artists).lower()
    
    for artist_filter in artists:
        if artist_filter.lower() in event_artists_text:
            return True
    
    return False


def _matches_event_type_filter(event: Dict[str, Any], event_types: List[str]) -> bool:
    """Check if event matches event type filter."""
    # Check in event name
    event_name = event.get('eventName', '').lower()
    
    # Check in full extracted text
    full_text = event.get('fullExtractedText', '').lower()
    
    # Check in artists (for music genres)
    artists_text = ' '.join(event.get('artists', [])).lower()
    
    combined_text = f"{event_name} {full_text} {artists_text}"
    
    for event_type in event_types:
        if event_type.lower() in combined_text:
            return True
    
    return False


def _matches_keyword_filter(event: Dict[str, Any], keywords: List[str]) -> bool:
    """Check if event matches general keyword filter."""
    # Combine all searchable text
    searchable_fields = [
        event.get('eventName', ''),
        event.get('fullExtractedText', ''),
        ' '.join(event.get('artists', [])),
        event.get('venue', {}).get('name', '') if event.get('venue') else '',
    ]
    
    combined_text = ' '.join(searchable_fields).lower()
    
    # Check if any keyword matches
    for keyword in keywords:
        if keyword.lower() in combined_text:
            return True
    
    return False


def _matches_date_filter(event: Dict[str, Any], date_range: Tuple[str, str]) -> bool:
    """Check if event matches date filter."""
    start_date_str, end_date_str = date_range
    
    date_data = event.get('date', {})
    if not date_data:
        return True  # If no date info, don't filter out
    
    try:
        # Parse filter dates
        filter_start = datetime.fromisoformat(start_date_str).date()
        filter_end = datetime.fromisoformat(end_date_str).date()
        
        # Get event dates
        event_start_str = date_data.get('startDate_iso_8601')
        event_end_str = date_data.get('endDate_iso_8601')
        
        if event_start_str:
            event_start = datetime.fromisoformat(event_start_str).date()
            event_end = datetime.fromisoformat(event_end_str).date() if event_end_str else event_start
            
            # Check if date ranges overlap
            return not (event_start > filter_end or event_end < filter_start)
    
    except (ValueError, TypeError) as e:
        # If date parsing fails, don't filter out
        return True
    
    return True


async def get_recent_events(limit: int = 5) -> List[Dict[str, Any]]:
    """
    Get recent events for general queries.
    
    @param limit: Maximum number of events to return
    @return: List of recent event dictionaries
    """
    logger = get_logger()
    
    try:
        firestore_client = get_firestore_client()
        collection_ref = firestore_client.collection(settings.FIRESTORE_COLLECTION)
        
        # Query for recent successful analyses
        query = (collection_ref
                .where("analysis_success", "==", True)
                .order_by("timestamp", direction="DESCENDING")
                .limit(limit * 2))  # Get more for filtering
        
        docs = query.stream()
        events = []
        
        for doc in docs:
            doc_data = doc.to_dict()
            if doc_data and doc_data.get("events"):
                for event in doc_data["events"]:
                    event_with_metadata = event.copy()
                    event_with_metadata["_document_id"] = doc.id
                    event_with_metadata["_timestamp"] = doc_data.get("timestamp")
                    events.append(event_with_metadata)
                    
                    if len(events) >= limit:
                        break
            
            if len(events) >= limit:
                break
        
        logger.info(f"✅ Retrieved {len(events)} recent events")
        return events
        
    except Exception as e:
        logger.error(f"❌ Failed to get recent events: {e}")
        return []


async def get_event_statistics() -> Dict[str, Any]:
    """
    Get statistics about events in the database.
    
    @return: Dictionary with event statistics
    """
    logger = get_logger()
    
    try:
        firestore_client = get_firestore_client()
        collection_ref = firestore_client.collection(settings.FIRESTORE_COLLECTION)
        
        # Get successful analyses
        query = collection_ref.where("analysis_success", "==", True).limit(100)
        docs = query.stream()
        
        total_documents = 0
        total_events = 0
        venues = set()
        artists = set()
        
        for doc in docs:
            doc_data = doc.to_dict()
            if doc_data:
                total_documents += 1
                events = doc_data.get("events", [])
                total_events += len(events)
                
                for event in events:
                    # Collect venue names
                    venue = event.get('venue', {})
                    if venue and venue.get('name'):
                        venues.add(venue['name'])
                    
                    # Collect artist names
                    event_artists = event.get('artists', [])
                    for artist in event_artists:
                        if artist and artist != 'Unknown':
                            artists.add(artist)
        
        stats = {
            "total_documents": total_documents,
            "total_events": total_events,
            "unique_venues": len(venues),
            "unique_artists": len(artists),
            "top_venues": list(venues)[:10],
            "top_artists": list(artists)[:10]
        }
        
        logger.info(f"✅ Generated event statistics: {stats}")
        return stats
        
    except Exception as e:
        logger.error(f"❌ Failed to get event statistics: {e}")
        return {
            "total_documents": 0,
            "total_events": 0,
            "unique_venues": 0,
            "unique_artists": 0,
            "top_venues": [],
            "top_artists": []
        }
