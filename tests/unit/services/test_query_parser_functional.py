"""
Functional tests for query parser service.

Tests natural language query parsing without using classes.

@author: Local Pulse Team
@version: 3.0.0
"""

import pytest
from datetime import datetime, timedelta

from local_pulse.services.conversation.query_parser import (
    parse_conversational_query,
    is_conversational_query,
    get_query_intent,
    QueryFilter,
    _parse_date_filters,
    _parse_venue_filters,
    _parse_price_filters,
    _parse_artist_filters,
    _parse_event_type_filters
)


def test_parse_date_filters_weekend():
    """Test parsing weekend date filters."""
    result = _parse_date_filters("events this weekend")
    assert result is not None
    start_date, end_date = result
    # Should return this coming Saturday and Sunday
    assert start_date <= end_date


def test_parse_date_filters_today():
    """Test parsing today date filters."""
    today = datetime.now().date().isoformat()
    result = _parse_date_filters("events today")
    assert result == (today, today)


def test_parse_date_filters_tomorrow():
    """Test parsing tomorrow date filters."""
    tomorrow = (datetime.now().date() + timedelta(days=1)).isoformat()
    result = _parse_date_filters("events tomorrow")
    assert result == (tomorrow, tomorrow)


def test_parse_date_filters_month():
    """Test parsing specific month filters."""
    result = _parse_date_filters("events in december")
    assert result is not None
    start_date, end_date = result
    assert "12" in start_date  # December


def test_parse_date_filters_no_match():
    """Test parsing with no date patterns."""
    result = _parse_date_filters("electronic music")
    assert result is None


def test_parse_date_filters_this_week():
    """Test parsing 'this week' filter."""
    result = _parse_date_filters("events this week")
    assert result is not None
    start_date, end_date = result
    assert start_date <= end_date


def test_parse_date_filters_next_week():
    """Test parsing 'next week' filter."""
    result = _parse_date_filters("shows next week")
    assert result is not None
    start_date, end_date = result
    assert start_date <= end_date


def test_parse_venue_filters():
    """Test parsing venue filters."""
    result = _parse_venue_filters("events at Paradiso in Amsterdam")
    assert "Paradiso" in result
    assert "Amsterdam" in result


def test_parse_venue_filters_known_venues():
    """Test parsing known venue names."""
    result = _parse_venue_filters("shows at melkweg")
    assert "Melkweg" in result


def test_parse_venue_filters_multiple():
    """Test parsing multiple venues."""
    result = _parse_venue_filters("concerts at Paradiso and Melkweg")
    assert len(result) >= 1  # Should find at least one venue


def test_parse_venue_filters_empty():
    """Test parsing with no venue mentions."""
    result = _parse_venue_filters("electronic music events")
    assert len(result) == 0


def test_parse_price_filters_free():
    """Test parsing free event filters."""
    price_range, is_free = _parse_price_filters("free events")
    assert is_free is True
    assert price_range is None


def test_parse_price_filters_under_amount():
    """Test parsing 'under X' price filters."""
    price_range, is_free = _parse_price_filters("events under €20")
    assert price_range == (0.0, 20.0)
    assert is_free is None


def test_parse_price_filters_between_amounts():
    """Test parsing 'between X and Y' price filters."""
    price_range, is_free = _parse_price_filters("events between €15 and €30")
    assert price_range == (15.0, 30.0)
    assert is_free is None


def test_parse_price_filters_cheap():
    """Test parsing 'cheap' qualifier."""
    price_range, is_free = _parse_price_filters("cheap concerts")
    assert price_range == (0.0, 25.0)


def test_parse_price_filters_expensive():
    """Test parsing 'expensive' qualifier."""
    price_range, is_free = _parse_price_filters("expensive shows")
    assert price_range == (50.0, float('inf'))


def test_parse_price_filters_max():
    """Test parsing 'max' price filters."""
    price_range, is_free = _parse_price_filters("events max €40")
    assert price_range == (0.0, 40.0)


def test_parse_artist_filters():
    """Test parsing artist filters."""
    result = _parse_artist_filters("events with Armin van Buuren")
    assert "Armin Van Buuren" in result


def test_parse_artist_filters_featuring():
    """Test parsing 'featuring' artist patterns."""
    result = _parse_artist_filters("concerts featuring The Beatles")
    assert "The Beatles" in result


def test_parse_artist_filters_by():
    """Test parsing 'by' artist patterns."""
    result = _parse_artist_filters("show by DJ Tiesto")
    assert "Dj Tiesto" in result


def test_parse_artist_filters_performing():
    """Test parsing performing artist patterns."""
    result = _parse_artist_filters("When is Armin van Buuren performing?")
    assert "Armin Van Buuren" in result


def test_parse_artist_filters_empty():
    """Test parsing with no artist mentions."""
    result = _parse_artist_filters("electronic music events")
    assert len(result) == 0


def test_parse_event_type_filters_electronic():
    """Test parsing electronic music event types."""
    result = _parse_event_type_filters("electronic music events")
    assert "electronic" in result


def test_parse_event_type_filters_multiple():
    """Test parsing multiple event types."""
    result = _parse_event_type_filters("rock and jazz concerts")
    assert "rock" in result
    assert "jazz" in result


def test_parse_event_type_filters_concert():
    """Test parsing concert event type."""
    result = _parse_event_type_filters("classical concert tonight")
    assert "concert" in result
    assert "classical" in result


def test_parse_event_type_filters_festival():
    """Test parsing festival event type."""
    result = _parse_event_type_filters("music festival this weekend")
    assert "festival" in result
    assert "music" in result


def test_parse_conversational_query_comprehensive():
    """Test comprehensive query parsing."""
    query = "What electronic music events are happening this weekend at Paradiso under €25?"
    result = parse_conversational_query(query)
    
    assert result.date_range is not None
    assert "Paradiso" in result.venues
    assert result.price_range == (0.0, 25.0)
    assert "electronic" in result.event_types


def test_parse_conversational_query_simple():
    """Test simple query parsing."""
    query = "free concerts today"
    result = parse_conversational_query(query)
    
    assert result.is_free is True
    assert result.date_range is not None
    assert "concert" in result.event_types


def test_parse_conversational_query_artist_focused():
    """Test artist-focused query parsing."""
    query = "When is Armin van Buuren performing at Ziggo Dome?"
    result = parse_conversational_query(query)
    
    assert "Armin Van Buuren" in result.artists
    assert "Ziggo Dome" in result.venues


def test_parse_conversational_query_empty():
    """Test parsing empty query."""
    result = parse_conversational_query("")
    assert isinstance(result, QueryFilter)
    assert len(result.venues) == 0
    assert len(result.artists) == 0


def test_parse_conversational_query_nonsense():
    """Test parsing nonsense query."""
    result = parse_conversational_query("xyz abc def random words")
    assert isinstance(result, QueryFilter)
    # Should handle gracefully without crashing


def test_is_conversational_query_positive_cases():
    """Test positive cases for conversational query detection."""
    positive_queries = [
        "What events are happening this weekend?",
        "Find electronic music concerts",
        "Shows at Paradiso tonight",
        "Free events in Amsterdam",
        "When is the next techno party?",
        "Where can I find jazz concerts?"
    ]
    
    for query in positive_queries:
        assert is_conversational_query(query), f"Should detect '{query}' as conversational"


def test_is_conversational_query_negative_cases():
    """Test negative cases for conversational query detection."""
    negative_queries = [
        "Hello",
        "Hi there",
        "Help me",
        "Start",
        "Thanks",
        "Good morning"
    ]
    
    for query in negative_queries:
        assert not is_conversational_query(query), f"Should not detect '{query}' as conversational"


def test_is_conversational_query_edge_cases():
    """Test edge cases for conversational query detection."""
    # Empty string
    assert not is_conversational_query("")
    
    # Very short
    assert not is_conversational_query("hi")
    
    # Just greeting
    assert not is_conversational_query("hello there")
    
    # Mixed case
    assert is_conversational_query("WHAT EVENTS TODAY?")


def test_get_query_intent_date_time():
    """Test date/time intent detection."""
    queries = [
        "When is the concert?",
        "What time does the show start?",
        "Events happening on Friday"
    ]
    
    for query in queries:
        assert get_query_intent(query) == "date_time"


def test_get_query_intent_location():
    """Test location intent detection."""
    queries = [
        "Where is the concert?",
        "Events at specific venue",
        "Shows in Amsterdam"
    ]
    
    for query in queries:
        assert get_query_intent(query) == "location"


def test_get_query_intent_price():
    """Test price intent detection."""
    queries = [
        "How much does it cost?",
        "Free events",
        "Cheap concerts",
        "Expensive shows"
    ]
    
    for query in queries:
        assert get_query_intent(query) == "price"


def test_get_query_intent_artist():
    """Test artist intent detection."""
    queries = [
        "Events with specific artist",
        "Band performances",
        "Musician concerts"
    ]
    
    for query in queries:
        assert get_query_intent(query) == "artist"


def test_get_query_intent_genre():
    """Test genre intent detection."""
    queries = [
        "Electronic music events",
        "Rock concerts",
        "Jazz performances",
        "What type of music?"
    ]
    
    for query in queries:
        assert get_query_intent(query) == "genre"


def test_get_query_intent_general():
    """Test general intent detection."""
    queries = [
        "Tell me about events",
        "What's happening?",
        "Show me something interesting"
    ]
    
    for query in queries:
        assert get_query_intent(query) == "general"


def test_query_filter_dataclass():
    """Test QueryFilter dataclass functionality."""
    filter_obj = QueryFilter()
    
    # Test default initialization
    assert filter_obj.venues == []
    assert filter_obj.artists == []
    assert filter_obj.event_types == []
    assert filter_obj.keywords == []
    assert filter_obj.date_range is None
    assert filter_obj.price_range is None
    assert filter_obj.is_free is None


def test_query_filter_with_data():
    """Test QueryFilter with actual data."""
    filter_obj = QueryFilter(
        date_range=("2025-01-01", "2025-01-07"),
        venues=["Paradiso", "Melkweg"],
        price_range=(10.0, 50.0),
        is_free=False,
        artists=["Artist One"],
        event_types=["electronic", "techno"],
        keywords=["dance", "party"]
    )
    
    assert filter_obj.date_range == ("2025-01-01", "2025-01-07")
    assert "Paradiso" in filter_obj.venues
    assert filter_obj.price_range == (10.0, 50.0)
    assert filter_obj.is_free is False
    assert "Artist One" in filter_obj.artists
    assert "electronic" in filter_obj.event_types
    assert "dance" in filter_obj.keywords


def test_complex_queries():
    """Test complex real-world query scenarios."""
    # Complex weekend query
    query1 = "What electronic music festivals are happening this weekend in Amsterdam under €30?"
    result1 = parse_conversational_query(query1)
    
    assert result1.date_range is not None
    assert "Amsterdam" in result1.venues
    assert result1.price_range == (0.0, 30.0)
    assert "electronic" in result1.event_types
    assert "festival" in result1.event_types
    
    # Artist-specific query
    query2 = "When is Armin van Buuren performing at Ziggo Dome?"
    result2 = parse_conversational_query(query2)
    
    assert "Armin Van Buuren" in result2.artists
    assert "Ziggo Dome" in result2.venues
    
    # Free events query
    query3 = "Find free jazz concerts in Amsterdam this month"
    result3 = parse_conversational_query(query3)
    
    assert result3.is_free is True
    assert "jazz" in result3.event_types
    assert "Amsterdam" in result3.venues
    assert result3.date_range is not None


def test_multilingual_basic():
    """Test basic multilingual query handling."""
    # Dutch
    query_nl = "gratis evenementen amsterdam"
    result_nl = parse_conversational_query(query_nl)
    assert isinstance(result_nl, QueryFilter)  # Should not crash
    
    # Should detect 'gratis' as free
    assert result_nl.is_free is True


def test_special_characters_handling():
    """Test handling of special characters in queries."""
    queries_with_special_chars = [
        "events @ paradiso",
        "concerts $20-$30",
        "shows & performances",
        "events (tonight)",
        "music 🎵 events"
    ]
    
    for query in queries_with_special_chars:
        result = parse_conversational_query(query)
        assert isinstance(result, QueryFilter)  # Should not crash


def test_very_long_query():
    """Test handling of very long queries."""
    long_query = " ".join(["electronic", "music", "events"] * 50)
    result = parse_conversational_query(long_query)
    assert isinstance(result, QueryFilter)
    assert "electronic" in result.event_types
    assert "music" in result.event_types
