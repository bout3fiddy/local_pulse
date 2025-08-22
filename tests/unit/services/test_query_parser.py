"""
Tests for smart query parsing functionality.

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


class TestQueryParser:
    """Test query parsing functionality."""

    def test_parse_date_filters_weekend(self):
        """Test parsing weekend date filters."""
        result = _parse_date_filters("events this weekend")
        assert result is not None
        start_date, end_date = result
        # Should return this coming Saturday and Sunday
        assert start_date <= end_date

    def test_parse_date_filters_today(self):
        """Test parsing today date filters."""
        today = datetime.now().date().isoformat()
        result = _parse_date_filters("events today")
        assert result == (today, today)

    def test_parse_date_filters_tomorrow(self):
        """Test parsing tomorrow date filters."""
        tomorrow = (datetime.now().date() + timedelta(days=1)).isoformat()
        result = _parse_date_filters("events tomorrow")
        assert result == (tomorrow, tomorrow)

    def test_parse_date_filters_month(self):
        """Test parsing specific month filters."""
        result = _parse_date_filters("events in december")
        assert result is not None
        start_date, end_date = result
        assert "12" in start_date  # December

    def test_parse_date_filters_no_match(self):
        """Test parsing with no date patterns."""
        result = _parse_date_filters("electronic music")
        assert result is None

    def test_parse_venue_filters(self):
        """Test parsing venue filters."""
        result = _parse_venue_filters("events at Paradiso in Amsterdam")
        assert "Paradiso" in result
        assert "Amsterdam" in result

    def test_parse_venue_filters_known_venues(self):
        """Test parsing known venue names."""
        result = _parse_venue_filters("shows at melkweg")
        assert "Melkweg" in result

    def test_parse_price_filters_free(self):
        """Test parsing free event filters."""
        price_range, is_free = _parse_price_filters("free events")
        assert is_free is True
        assert price_range is None

    def test_parse_price_filters_under_amount(self):
        """Test parsing 'under X' price filters."""
        price_range, is_free = _parse_price_filters("events under €20")
        assert price_range == (0.0, 20.0)
        assert is_free is None

    def test_parse_price_filters_between_amounts(self):
        """Test parsing 'between X and Y' price filters."""
        price_range, is_free = _parse_price_filters("events between €15 and €30")
        assert price_range == (15.0, 30.0)
        assert is_free is None

    def test_parse_price_filters_cheap(self):
        """Test parsing 'cheap' qualifier."""
        price_range, is_free = _parse_price_filters("cheap concerts")
        assert price_range == (0.0, 25.0)

    def test_parse_artist_filters(self):
        """Test parsing artist filters."""
        result = _parse_artist_filters("events with Armin van Buuren")
        assert "Armin Van Buuren" in result

    def test_parse_artist_filters_featuring(self):
        """Test parsing 'featuring' artist patterns."""
        result = _parse_artist_filters("concerts featuring The Beatles")
        assert "The Beatles" in result

    def test_parse_event_type_filters_electronic(self):
        """Test parsing electronic music event types."""
        result = _parse_event_type_filters("electronic music events")
        assert "electronic" in result

    def test_parse_event_type_filters_multiple(self):
        """Test parsing multiple event types."""
        result = _parse_event_type_filters("rock and jazz concerts")
        assert "rock" in result
        assert "jazz" in result

    def test_parse_conversational_query_comprehensive(self):
        """Test comprehensive query parsing."""
        query = "What electronic music events are happening this weekend at Paradiso under €25?"
        result = parse_conversational_query(query)
        
        assert result.date_range is not None
        assert "Paradiso" in result.venues
        assert result.price_range == (0.0, 25.0)
        assert "electronic" in result.event_types

    def test_parse_conversational_query_simple(self):
        """Test simple query parsing."""
        query = "free concerts today"
        result = parse_conversational_query(query)
        
        assert result.is_free is True
        assert result.date_range is not None
        assert "concert" in result.event_types

    def test_is_conversational_query_positive_cases(self):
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

    def test_is_conversational_query_negative_cases(self):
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

    def test_get_query_intent_date_time(self):
        """Test date/time intent detection."""
        queries = [
            "When is the concert?",
            "What time does the show start?",
            "Events happening on Friday"
        ]
        
        for query in queries:
            assert get_query_intent(query) == "date_time"

    def test_get_query_intent_location(self):
        """Test location intent detection."""
        queries = [
            "Where is the concert?",
            "Events at specific venue",
            "Shows in Amsterdam"
        ]
        
        for query in queries:
            assert get_query_intent(query) == "location"

    def test_get_query_intent_price(self):
        """Test price intent detection."""
        queries = [
            "How much does it cost?",
            "Free events",
            "Cheap concerts",
            "Expensive shows"
        ]
        
        for query in queries:
            assert get_query_intent(query) == "price"

    def test_get_query_intent_artist(self):
        """Test artist intent detection."""
        queries = [
            "Events with specific artist",
            "Band performances",
            "Musician concerts"
        ]
        
        for query in queries:
            assert get_query_intent(query) == "artist"

    def test_get_query_intent_genre(self):
        """Test genre intent detection."""
        queries = [
            "Electronic music events",
            "Rock concerts",
            "Jazz performances",
            "What type of music?"
        ]
        
        for query in queries:
            assert get_query_intent(query) == "genre"

    def test_get_query_intent_general(self):
        """Test general intent detection."""
        queries = [
            "Tell me about events",
            "What's happening?",
            "Show me something interesting"
        ]
        
        for query in queries:
            assert get_query_intent(query) == "general"

    def test_query_filter_dataclass(self):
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

    def test_query_filter_with_data(self):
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


class TestComplexQueries:
    """Test complex, real-world query scenarios."""

    def test_complex_weekend_query(self):
        """Test complex weekend query with multiple filters."""
        query = "What electronic music festivals are happening this weekend in Amsterdam under €30?"
        result = parse_conversational_query(query)
        
        assert result.date_range is not None  # Weekend dates
        assert "Amsterdam" in result.venues
        assert result.price_range == (0.0, 30.0)
        assert "electronic" in result.event_types
        assert "festival" in result.event_types

    def test_complex_artist_query(self):
        """Test complex artist-specific query."""
        query = "When is Armin van Buuren performing at Ziggo Dome?"
        result = parse_conversational_query(query)
        
        assert "Armin Van Buuren" in result.artists
        assert "Ziggo Dome" in result.venues
        assert get_query_intent(query) == "date_time"

    def test_complex_free_events_query(self):
        """Test complex free events query."""
        query = "Find free jazz concerts in Amsterdam this month"
        result = parse_conversational_query(query)
        
        assert result.is_free is True
        assert "jazz" in result.event_types
        assert "Amsterdam" in result.venues
        assert result.date_range is not None  # This month

    def test_complex_price_range_query(self):
        """Test complex price range query."""
        query = "Rock concerts between €20 and €40 at Melkweg next week"
        result = parse_conversational_query(query)
        
        assert result.price_range == (20.0, 40.0)
        assert "rock" in result.event_types
        assert "Melkweg" in result.venues
        # Note: "next week" parsing would need additional implementation

    def test_edge_case_empty_query(self):
        """Test edge case with empty query."""
        result = parse_conversational_query("")
        assert isinstance(result, QueryFilter)
        assert len(result.venues) == 0
        assert len(result.artists) == 0

    def test_edge_case_nonsense_query(self):
        """Test edge case with nonsense query."""
        result = parse_conversational_query("xyz abc def")
        assert isinstance(result, QueryFilter)
        # Should extract as keywords
        assert len(result.keywords) > 0


if __name__ == "__main__":
    pytest.main([__file__])
