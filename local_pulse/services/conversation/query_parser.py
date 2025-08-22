"""
Smart query parsing for conversational event queries.

This module provides functions for parsing natural language queries about events
and converting them into structured search parameters for Firestore queries.

@author: Local Pulse Team
@version: 3.0.0
"""

import re
from datetime import datetime, timedelta
from typing import Dict, List, Any, Optional, Tuple
from dataclasses import dataclass

from ...utils.logger import get_logger


@dataclass
class QueryFilter:
    """Structured query filter for event searches."""
    date_range: Optional[Tuple[str, str]] = None  # (start_date, end_date) in ISO format
    venues: List[str] = None  # Venue names to search for
    price_range: Optional[Tuple[float, float]] = None  # (min_price, max_price)
    artists: List[str] = None  # Artist names to search for
    event_types: List[str] = None  # Event type keywords
    is_free: Optional[bool] = None  # Whether to filter for free events
    keywords: List[str] = None  # General keywords to search in event text
    
    def __post_init__(self):
        """Initialize empty lists if None."""
        if self.venues is None:
            self.venues = []
        if self.artists is None:
            self.artists = []
        if self.event_types is None:
            self.event_types = []
        if self.keywords is None:
            self.keywords = []


def parse_conversational_query(query: str) -> QueryFilter:
    """
    Parse a conversational query into structured filters.
    
    @param query: Natural language query from user
    @return: QueryFilter object with parsed parameters
    """
    logger = get_logger()
    logger.info(f"🔍 Parsing query: '{query}'")
    
    query_lower = query.lower().strip()
    filter_obj = QueryFilter()
    
    # Parse date-related queries
    filter_obj.date_range = _parse_date_filters(query_lower)
    
    # Parse venue-related queries
    filter_obj.venues = _parse_venue_filters(query_lower)
    
    # Parse price-related queries
    filter_obj.price_range, filter_obj.is_free = _parse_price_filters(query_lower)
    
    # Parse artist-related queries
    filter_obj.artists = _parse_artist_filters(query_lower)
    
    # Parse event type queries
    filter_obj.event_types = _parse_event_type_filters(query_lower)
    
    # Extract general keywords
    filter_obj.keywords = _extract_general_keywords(query_lower, filter_obj)
    
    logger.info(f"✅ Parsed query into filters: date_range={filter_obj.date_range}, venues={filter_obj.venues}, "
                f"price_range={filter_obj.price_range}, is_free={filter_obj.is_free}, "
                f"artists={filter_obj.artists}, event_types={filter_obj.event_types}, "
                f"keywords={filter_obj.keywords}")
    
    return filter_obj


def _parse_date_filters(query: str) -> Optional[Tuple[str, str]]:
    """Parse date-related filters from query."""
    today = datetime.now().date()
    
    # Weekend patterns
    if re.search(r'\b(this\s+weekend|weekend)\b', query):
        # Calculate next weekend (Saturday-Sunday)
        days_until_saturday = (5 - today.weekday()) % 7
        if days_until_saturday == 0 and today.weekday() == 5:  # Today is Saturday
            start_date = today
        else:
            start_date = today + timedelta(days=days_until_saturday)
        end_date = start_date + timedelta(days=1)  # Sunday
        return (start_date.isoformat(), end_date.isoformat())
    
    # Week patterns
    if re.search(r'\b(this\s+week|week)\b', query):
        start_date = today
        end_date = today + timedelta(days=7)
        return (start_date.isoformat(), end_date.isoformat())
    
    # Month patterns
    if re.search(r'\b(this\s+month|month)\b', query):
        start_date = today
        # Last day of current month
        next_month = today.replace(day=28) + timedelta(days=4)
        end_date = next_month - timedelta(days=next_month.day)
        return (start_date.isoformat(), end_date.isoformat())
    
    # Today/tonight patterns
    if re.search(r'\b(today|tonight)\b', query):
        return (today.isoformat(), today.isoformat())
    
    # Tomorrow patterns
    if re.search(r'\b(tomorrow)\b', query):
        tomorrow = today + timedelta(days=1)
        return (tomorrow.isoformat(), tomorrow.isoformat())
    
    # Next week patterns
    if re.search(r'\b(next\s+week)\b', query):
        start_date = today + timedelta(days=7)
        end_date = start_date + timedelta(days=7)
        return (start_date.isoformat(), end_date.isoformat())
    
    # Specific month patterns
    months = {
        'january': 1, 'february': 2, 'march': 3, 'april': 4, 'may': 5, 'june': 6,
        'july': 7, 'august': 8, 'september': 9, 'october': 10, 'november': 11, 'december': 12,
        'jan': 1, 'feb': 2, 'mar': 3, 'apr': 4, 'jun': 6, 'jul': 7, 'aug': 8,
        'sep': 9, 'oct': 10, 'nov': 11, 'dec': 12
    }
    
    for month_name, month_num in months.items():
        if re.search(rf'\b{month_name}\b', query):
            year = today.year
            if month_num < today.month:  # Assume next year if month has passed
                year += 1
            start_date = datetime(year, month_num, 1).date()
            # Last day of the month
            if month_num == 12:
                end_date = datetime(year + 1, 1, 1).date() - timedelta(days=1)
            else:
                end_date = datetime(year, month_num + 1, 1).date() - timedelta(days=1)
            return (start_date.isoformat(), end_date.isoformat())
    
    return None


def _parse_venue_filters(query: str) -> List[str]:
    """Parse venue-related filters from query."""
    venues = []
    
    # Common venue patterns
    venue_patterns = [
        r'\bat\s+([A-Za-z\s]+?)(?:\s|$)',  # "at Venue Name"
        r'\bin\s+([A-Za-z\s]+?)(?:\s|$)',  # "in Amsterdam"
        r'venue[s]?\s+([A-Za-z\s]+?)(?:\s|$)',  # "venues Amsterdam"
    ]
    
    for pattern in venue_patterns:
        matches = re.finditer(pattern, query)
        for match in matches:
            venue = match.group(1).strip()
            if len(venue) > 2 and venue not in ['the', 'and', 'or', 'with']:
                venues.append(venue.title())
    
    # Known venues (could be expanded with a database lookup)
    known_venues = [
        'Paradiso', 'Melkweg', 'Concertgebouw', 'Ziggo Dome', 'AFAS Live',
        'TivoliVredenburg', 'Heineken Music Hall', 'Poppodium 013',
        'Vogelfrei', 'De School', 'Waterfront'
    ]
    
    for venue in known_venues:
        if venue.lower() in query:
            venues.append(venue)
    
    return list(set(venues))  # Remove duplicates


def _parse_price_filters(query: str) -> Tuple[Optional[Tuple[float, float]], Optional[bool]]:
    """Parse price-related filters from query."""
    price_range = None
    is_free = None
    
    # Free events
    if re.search(r'\b(free|gratis|no cost|zonder kosten)\b', query):
        is_free = True
        return price_range, is_free
    
    # Price range patterns
    price_patterns = [
        r'under\s+[€$]?(\d+)',  # "under €20"
        r'below\s+[€$]?(\d+)',  # "below $15"
        r'less than\s+[€$]?(\d+)',  # "less than €25"
        r'max\s+[€$]?(\d+)',  # "max €30"
        r'maximum\s+[€$]?(\d+)',  # "maximum $40"
    ]
    
    for pattern in price_patterns:
        match = re.search(pattern, query)
        if match:
            max_price = float(match.group(1))
            price_range = (0.0, max_price)
            break
    
    # Price range "between X and Y"
    between_pattern = r'between\s+[€$]?(\d+)\s+and\s+[€$]?(\d+)'
    match = re.search(between_pattern, query)
    if match:
        min_price = float(match.group(1))
        max_price = float(match.group(2))
        price_range = (min_price, max_price)
    
    # Expensive/cheap qualifiers
    if re.search(r'\b(cheap|affordable|budget)\b', query):
        price_range = (0.0, 25.0)  # Assume cheap means under €25
    elif re.search(r'\b(expensive|premium|high.end)\b', query):
        price_range = (50.0, float('inf'))  # Assume expensive means over €50
    
    return price_range, is_free


def _parse_artist_filters(query: str) -> List[str]:
    """Parse artist-related filters from query."""
    artists = []
    
    # Artist patterns - improved to capture multi-word names
    artist_patterns = [
        r'with\s+([A-Za-z\s&]+?)(?:\s+(?:at|in|on|performing|playing|concert|show|event)|$)',  # "with Artist Name"
        r'featuring\s+([A-Za-z\s&]+?)(?:\s+(?:at|in|on|performing|playing|concert|show|event)|$)',  # "featuring Artist"
        r'by\s+([A-Za-z\s&]+?)(?:\s+(?:at|in|on|performing|playing|concert|show|event)|$)',  # "by Artist"
        r'artist[s]?\s+([A-Za-z\s&]+?)(?:\s+(?:at|in|on|performing|playing|concert|show|event)|$)',  # "artists like X"
        r'(?:when\s+is\s+|where\s+is\s+)([A-Za-z][a-zA-Z\s]+?)\s+(?:performing|playing)',  # "When is Armin van Buuren performing"
    ]
    
    for pattern in artist_patterns:
        matches = re.finditer(pattern, query, re.IGNORECASE)
        for match in matches:
            artist = match.group(1).strip()
            # Filter out common words and short matches
            if (len(artist) > 2 and 
                artist.lower() not in ['the', 'and', 'or', 'like', 'similar', 'artist', 'artists', 'band', 'bands'] and
                len(artist.split()) <= 4):  # Limit to reasonable artist name length
                artists.append(artist.title())
    
    return list(set(artists))


def _parse_event_type_filters(query: str) -> List[str]:
    """Parse event type filters from query."""
    event_types = []
    
    # Music genres and event types
    music_types = {
        'electronic': ['electronic', 'techno', 'house', 'edm', 'dance'],
        'rock': ['rock', 'metal', 'punk', 'alternative'],
        'pop': ['pop', 'mainstream'],
        'jazz': ['jazz', 'blues', 'swing'],
        'classical': ['classical', 'orchestra', 'symphony'],
        'hip-hop': ['hip-hop', 'rap', 'hiphop'],
        'indie': ['indie', 'independent'],
        'folk': ['folk', 'acoustic', 'singer-songwriter']
    }
    
    for category, keywords in music_types.items():
        for keyword in keywords:
            if keyword in query:
                event_types.append(category)
                break
    
    # General event types
    general_types = [
        'concert', 'festival', 'party', 'club', 'exhibition', 'theater', 'theatre',
        'comedy', 'stand-up', 'show', 'performance', 'art', 'music', 'dance'
    ]
    
    for event_type in general_types:
        if event_type in query:
            event_types.append(event_type)
    
    return list(set(event_types))


def _extract_general_keywords(query: str, existing_filters: QueryFilter) -> List[str]:
    """Extract general keywords that weren't captured by specific filters."""
    # Remove words that are already captured in other filters
    stop_words = {
        'the', 'and', 'or', 'in', 'at', 'on', 'for', 'with', 'by', 'is', 'are', 'was', 'were',
        'this', 'that', 'these', 'those', 'what', 'when', 'where', 'how', 'why', 'who',
        'events', 'event', 'show', 'shows', 'happening', 'going', 'find', 'search',
        'today', 'tomorrow', 'weekend', 'week', 'month', 'free', 'under', 'over', 'between'
    }
    
    # Remove venue and artist names that were already captured
    captured_words = set()
    for venue in existing_filters.venues:
        captured_words.update(venue.lower().split())
    for artist in existing_filters.artists:
        captured_words.update(artist.lower().split())
    for event_type in existing_filters.event_types:
        captured_words.update(event_type.lower().split())
    
    # Extract remaining meaningful words
    words = re.findall(r'\b[a-zA-Z]{3,}\b', query.lower())
    keywords = []
    
    for word in words:
        if word not in stop_words and word not in captured_words and len(word) > 2:
            keywords.append(word)
    
    return list(set(keywords))[:5]  # Limit to 5 keywords


def is_conversational_query(message: str) -> bool:
    """
    Determine if a message is a conversational query about events.
    
    @param message: User message text
    @return: True if it's a conversational query, False otherwise
    """
    message_lower = message.lower().strip()
    
    # Greeting patterns - not conversational queries
    greetings = ['hello', 'hi', 'hey', 'start', 'help']
    if any(greeting == message_lower or message_lower.startswith(greeting + ' ') for greeting in greetings):
        return False
    
    # Question patterns that indicate event queries
    query_patterns = [
        r'\bwhat\b.*\b(events?|shows?|concerts?|parties|happening)\b',
        r'\bwhen\b.*\b(is|are|event|show|concert)\b',
        r'\bwhere\b.*\b(is|are|event|show|concert|find)\b',
        r'\bfind\b.*\b(events?|shows?|concerts?)\b',
        r'\bsearch\b.*\b(for|events?)\b',
        r'\b(events?|shows?|concerts?|parties)\b.*\b(this|next|today|tomorrow|weekend)\b',
        r'\b(free|cheap|expensive)\b.*\b(events?|shows?)\b',
        r'\bat\b.*\b(venue|location|paradiso|melkweg)\b',
        r'\bmusic\b.*\b(events?|shows?|concerts?)\b',
        r'\b(electronic|techno|house|rock|jazz)\b.*\b(events?|shows?|concerts?|music)\b',
    ]
    
    for pattern in query_patterns:
        if re.search(pattern, message_lower):
            return True
    
    # Keywords that typically indicate event queries
    event_keywords = [
        'concert', 'festival', 'party', 'club', 'show', 'performance',
        'electronic', 'techno', 'house', 'rock', 'jazz', 'classical',
        'tonight', 'weekend', 'venue', 'artist', 'music', 'dance', 'happening'
    ]
    
    # If message contains event keywords and is a reasonable length
    if len(message_lower.split()) >= 2:
        for keyword in event_keywords:
            if keyword in message_lower:
                return True
    
    return False


def get_query_intent(query: str) -> str:
    """
    Determine the primary intent of a conversational query.
    
    @param query: User query text
    @return: Intent category string
    """
    query_lower = query.lower()
    
    if re.search(r'\b(when|date|time|start|begin)\b', query_lower) and not re.search(r'\bwhat.*happening\b', query_lower):
        return 'date_time'
    elif re.search(r'\b(events?|shows?|concerts?)\s+happening\s+on\s+\b', query_lower):
        return 'date_time'
    elif re.search(r'\b(where|venue|location|at|in)\b', query_lower):
        return 'location'
    elif re.search(r'\b(price|cost|free|cheap|expensive|much|money)\b', query_lower):
        return 'price'
    elif re.search(r'\b(artist|band|musician|performer|singer|dj)\b', query_lower):
        return 'artist'
    elif re.search(r'\b(type|genre|music|electronic|rock|jazz|techno|house|classical)\b', query_lower):
        return 'genre'
    else:
        return 'general'
