"""
Functional tests for event search functionality.

Tests database search and filtering without using classes.

@author: Local Pulse Team
@version: 3.0.0
"""

import pytest
from unittest.mock import patch, MagicMock
from datetime import datetime, timedelta

from local_pulse.services.conversation.event_search import (
    search_events_by_filters,
    get_recent_events,
    get_event_statistics,
    _event_matches_filters,
    _matches_venue_filter,
    _matches_price_filter,
    _matches_free_filter,
    _matches_artist_filter,
    _matches_event_type_filter,
    _matches_keyword_filter,
    _matches_date_filter
)
from local_pulse.services.conversation.query_parser import QueryFilter


def test_matches_venue_filter_positive():
    """Test venue filter matching with positive result."""
    event = {
        "venue": {
            "name": "VOGELFREI UTRECHT",
            "address": "Utrecht, Netherlands"
        }
    }
    venues = ["VOGELFREI", "Utrecht"]
    result = _matches_venue_filter(event, venues)
    assert result is True


def test_matches_venue_filter_negative():
    """Test venue filter matching with negative result."""
    event = {
        "venue": {
            "name": "VOGELFREI UTRECHT",
            "address": "Utrecht, Netherlands"
        }
    }
    venues = ["Paradiso", "Amsterdam"]
    result = _matches_venue_filter(event, venues)
    assert result is False


def test_matches_venue_filter_address_match():
    """Test venue filter matching with address."""
    event = {
        "venue": {
            "name": "Unknown Venue",
            "address": "Amsterdam, Netherlands"
        }
    }
    venues = ["Netherlands"]
    result = _matches_venue_filter(event, venues)
    assert result is True


def test_matches_venue_filter_empty_venue():
    """Test venue filter with empty venue data."""
    event = {"venue": None}
    result = _matches_venue_filter(event, ["Test Venue"])
    assert result is False


def test_matches_venue_filter_location_details():
    """Test venue filter matching location details."""
    event = {
        "venue": {
            "name": "Concert Hall",
            "address": None,
            "locationDetails": "Behind the main building"
        }
    }
    venues = ["main building"]
    result = _matches_venue_filter(event, venues)
    assert result is True


def test_matches_price_filter_within_range():
    """Test price filter with event within range."""
    event = {
        "price": {
            "priceRange": [18.0, 18.0],
            "isFree": False
        }
    }
    price_range = (10.0, 25.0)
    result = _matches_price_filter(event, price_range)
    assert result is True


def test_matches_price_filter_outside_range():
    """Test price filter with event outside range."""
    event = {
        "price": {
            "priceRange": [30.0, 35.0],
            "isFree": False
        }
    }
    price_range = (10.0, 25.0)
    result = _matches_price_filter(event, price_range)
    assert result is False


def test_matches_price_filter_overlapping_range():
    """Test price filter with overlapping ranges."""
    event = {
        "price": {
            "priceRange": [20.0, 40.0],
            "isFree": False
        }
    }
    price_range = (25.0, 50.0)
    result = _matches_price_filter(event, price_range)
    assert result is True  # Ranges overlap


def test_matches_price_filter_no_price_data():
    """Test price filter with no price data."""
    event = {"price": None}
    result = _matches_price_filter(event, (10.0, 20.0))
    assert result is True  # Should not filter out if no price data


def test_matches_price_filter_free_event():
    """Test price filter with free event."""
    event = {
        "price": {
            "isFree": True,
            "priceRange": [0.0, 0.0]
        }
    }
    price_range = (0.0, 10.0)
    result = _matches_price_filter(event, price_range)
    assert result is True


def test_matches_free_filter_paid_event():
    """Test free filter with paid event."""
    event = {
        "price": {
            "isFree": False,
            "priceRange": [20.0, 20.0]
        }
    }
    
    result = _matches_free_filter(event, True)
    assert result is False
    
    result = _matches_free_filter(event, False)
    assert result is True


def test_matches_free_filter_free_event():
    """Test free filter with free event."""
    event = {
        "price": {
            "isFree": True,
            "priceRange": [0.0, 0.0]
        }
    }
    
    result = _matches_free_filter(event, True)
    assert result is True
    
    result = _matches_free_filter(event, False)
    assert result is False


def test_matches_free_filter_no_price_data():
    """Test free filter with no price data."""
    event = {"price": None}
    
    # If no price info, assume it's not free
    result = _matches_free_filter(event, True)
    assert result is False
    
    result = _matches_free_filter(event, False)
    assert result is True


def test_matches_artist_filter_positive():
    """Test artist filter matching with positive result."""
    event = {
        "artists": ["PLASTIC PERSOON", "BOTERBOTER", "WILDGROEI"]
    }
    artists = ["PLASTIC PERSOON", "Unknown Artist"]
    result = _matches_artist_filter(event, artists)
    assert result is True


def test_matches_artist_filter_partial_match():
    """Test artist filter with partial name match."""
    event = {
        "artists": ["PLASTIC PERSOON", "BOTERBOTER"]
    }
    artists = ["PLASTIC"]
    result = _matches_artist_filter(event, artists)
    assert result is True


def test_matches_artist_filter_case_insensitive():
    """Test artist filter is case insensitive."""
    event = {
        "artists": ["DJ Example", "Producer Test"]
    }
    artists = ["dj example"]
    result = _matches_artist_filter(event, artists)
    assert result is True


def test_matches_artist_filter_negative():
    """Test artist filter matching with negative result."""
    event = {
        "artists": ["Artist A", "Artist B"]
    }
    artists = ["Artist C", "Artist D"]
    result = _matches_artist_filter(event, artists)
    assert result is False


def test_matches_artist_filter_empty_artists():
    """Test artist filter with empty artists list."""
    event = {"artists": []}
    result = _matches_artist_filter(event, ["Test Artist"])
    assert result is False


def test_matches_event_type_filter_in_name():
    """Test event type filter matching in event name."""
    event = {
        "eventName": "ELEKTRON LONGING RESILIENCE",
        "fullExtractedText": "Some text",
        "artists": []
    }
    event_types = ["electronic", "ELEKTRON"]
    result = _matches_event_type_filter(event, event_types)
    assert result is True


def test_matches_event_type_filter_in_text():
    """Test event type filter matching in full text."""
    event = {
        "eventName": "Music Event",
        "fullExtractedText": "Electronic music festival with great artists",
        "artists": []
    }
    event_types = ["electronic"]
    result = _matches_event_type_filter(event, event_types)
    assert result is True


def test_matches_event_type_filter_in_artists():
    """Test event type filter matching in artists."""
    event = {
        "eventName": "Concert",
        "fullExtractedText": "Live performance",
        "artists": ["Electronic DJ", "House Producer"]
    }
    event_types = ["electronic"]
    result = _matches_event_type_filter(event, event_types)
    assert result is True


def test_matches_event_type_filter_negative():
    """Test event type filter with no match."""
    event = {
        "eventName": "Classical Concert",
        "fullExtractedText": "Orchestra performance",
        "artists": ["Violinist", "Pianist"]
    }
    event_types = ["rock", "electronic", "techno"]
    result = _matches_event_type_filter(event, event_types)
    assert result is False


def test_matches_keyword_filter_positive():
    """Test keyword filter with matching keywords."""
    event = {
        "eventName": "ELEKTRON LONGING RESILIENCE",
        "fullExtractedText": "Electronic music event",
        "artists": ["DJ Test"],
        "venue": {"name": "Club Venue"}
    }
    keywords = ["longing", "resilience"]
    result = _matches_keyword_filter(event, keywords)
    assert result is True


def test_matches_keyword_filter_venue_match():
    """Test keyword filter matching venue name."""
    event = {
        "eventName": "Music Event",
        "fullExtractedText": "Concert",
        "artists": [],
        "venue": {"name": "VOGELFREI UTRECHT"}
    }
    keywords = ["vogelfrei"]
    result = _matches_keyword_filter(event, keywords)
    assert result is True


def test_matches_keyword_filter_case_insensitive():
    """Test keyword filter is case insensitive."""
    event = {
        "eventName": "ELECTRONIC MUSIC EVENT",
        "fullExtractedText": "Great electronic show",
        "artists": ["DJ EXAMPLE"],
        "venue": {"name": "CLUB VENUE"}
    }
    keywords = ["electronic", "VENUE", "dj"]
    result = _matches_keyword_filter(event, keywords)
    assert result is True


def test_matches_keyword_filter_negative():
    """Test keyword filter with no matches."""
    event = {
        "eventName": "Jazz Concert",
        "fullExtractedText": "Live jazz performance",
        "artists": ["Jazz Trio"],
        "venue": {"name": "Jazz Club"}
    }
    keywords = ["rock", "electronic", "techno"]
    result = _matches_keyword_filter(event, keywords)
    assert result is False


def test_matches_date_filter_within_range():
    """Test date filter with event within date range."""
    event = {
        "date": {
            "startDate_iso_8601": "2025-10-31",
            "endDate_iso_8601": "2025-11-01"
        }
    }
    date_range = ("2025-10-01", "2025-11-30")
    result = _matches_date_filter(event, date_range)
    assert result is True


def test_matches_date_filter_outside_range():
    """Test date filter with event outside date range."""
    event = {
        "date": {
            "startDate_iso_8601": "2025-12-15",
            "endDate_iso_8601": "2025-12-15"
        }
    }
    date_range = ("2025-10-01", "2025-11-30")
    result = _matches_date_filter(event, date_range)
    assert result is False


def test_matches_date_filter_overlapping():
    """Test date filter with overlapping date ranges."""
    event = {
        "date": {
            "startDate_iso_8601": "2025-10-31",
            "endDate_iso_8601": "2025-11-02"
        }
    }
    date_range = ("2025-11-01", "2025-11-05")
    result = _matches_date_filter(event, date_range)
    assert result is True  # Should overlap on Nov 1-2


def test_matches_date_filter_no_date_data():
    """Test date filter with no date data."""
    event = {"date": None}
    date_range = ("2025-01-01", "2025-12-31")
    result = _matches_date_filter(event, date_range)
    assert result is True  # Should not filter out if no date data


def test_matches_date_filter_invalid_dates():
    """Test date filter with invalid date strings."""
    event = {
        "date": {
            "startDate_iso_8601": "invalid-date",
            "endDate_iso_8601": "also-invalid"
        }
    }
    result = _matches_date_filter(event, ("2025-01-01", "2025-01-31"))
    assert result is True  # Should not filter out if date parsing fails


def test_event_matches_filters_all_match():
    """Test event matching with all filters matching."""
    event = {
        "eventName": "Electronic Music Festival",
        "artists": ["DJ Test", "Electronic Artist"],
        "venue": {"name": "VOGELFREI UTRECHT"},
        "date": {
            "startDate_iso_8601": "2025-10-31",
            "endDate_iso_8601": "2025-10-31"
        },
        "price": {
            "priceRange": [20.0, 20.0],
            "isFree": False
        },
        "fullExtractedText": "Electronic music festival event"
    }
    
    filters = QueryFilter(
        venues=["VOGELFREI"],
        price_range=(10.0, 25.0),
        artists=["DJ Test"],
        event_types=["electronic"],
        keywords=["music"]
    )
    
    result = _event_matches_filters(event, filters)
    assert result is True


def test_event_matches_filters_partial_match():
    """Test event matching with some filters not matching."""
    event = {
        "eventName": "Jazz Concert",
        "artists": ["Jazz Trio"],
        "venue": {"name": "Jazz Club"},
        "price": {
            "priceRange": [40.0, 40.0],
            "isFree": False
        }
    }
    
    filters = QueryFilter(
        venues=["Jazz Club"],
        price_range=(10.0, 30.0),  # This won't match (price too high)
        artists=["Jazz Trio"]
    )
    
    result = _event_matches_filters(event, filters)
    assert result is False


def test_event_matches_filters_empty_filters():
    """Test event matching with no filters (should match all)."""
    event = {
        "eventName": "Any Event",
        "artists": ["Any Artist"],
        "venue": {"name": "Any Venue"}
    }
    
    filters = QueryFilter()
    result = _event_matches_filters(event, filters)
    assert result is True


def test_event_matches_filters_free_event():
    """Test event matching with free event filters."""
    free_event = {
        "eventName": "Free Concert",
        "price": {
            "isFree": True,
            "priceRange": [0.0, 0.0]
        }
    }
    
    paid_event = {
        "eventName": "Paid Concert",
        "price": {
            "isFree": False,
            "priceRange": [25.0, 25.0]
        }
    }
    
    free_filter = QueryFilter(is_free=True)
    paid_filter = QueryFilter(is_free=False)
    
    assert _event_matches_filters(free_event, free_filter) is True
    assert _event_matches_filters(free_event, paid_filter) is False
    assert _event_matches_filters(paid_event, free_filter) is False
    assert _event_matches_filters(paid_event, paid_filter) is True


@pytest.mark.asyncio
@patch('local_pulse.services.event_search.get_firestore_client')
async def test_search_events_by_filters(mock_firestore):
    """Test searching events by filters."""
    # Mock Firestore client and query
    mock_client = MagicMock()
    mock_firestore.return_value = mock_client
    
    mock_collection = MagicMock()
    mock_client.collection.return_value = mock_collection
    
    mock_query = MagicMock()
    mock_collection.where.return_value = mock_query
    mock_query.where.return_value = mock_query
    mock_query.limit.return_value = mock_query
    
    # Mock document data
    mock_doc = MagicMock()
    mock_doc.id = "test_doc_id"
    mock_doc.to_dict.return_value = {
        "analysis_success": True,
        "events": [{
            "eventName": "Test Event",
            "venue": {"name": "Test Venue"},
            "artists": ["Test Artist"],
            "extractionConfidence": 0.9
        }],
        "timestamp": "2025-01-19T12:00:00",
        "sender_id": "test_user"
    }
    mock_query.stream.return_value = [mock_doc]
    
    # Test search
    filters = QueryFilter(venues=["Test Venue"])
    results = await search_events_by_filters(filters, limit=5)
    
    assert len(results) == 1
    assert results[0]["eventName"] == "Test Event"
    assert results[0]["_document_id"] == "test_doc_id"


@pytest.mark.asyncio
@patch('local_pulse.services.event_search.get_firestore_client')
async def test_search_events_by_filters_no_results(mock_firestore):
    """Test searching events with no matching results."""
    mock_client = MagicMock()
    mock_firestore.return_value = mock_client
    
    mock_collection = MagicMock()
    mock_client.collection.return_value = mock_collection
    
    mock_query = MagicMock()
    mock_collection.where.return_value = mock_query
    mock_query.where.return_value = mock_query
    mock_query.limit.return_value = mock_query
    mock_query.stream.return_value = []  # No documents
    
    filters = QueryFilter(venues=["Nonexistent Venue"])
    results = await search_events_by_filters(filters)
    
    assert len(results) == 0


@pytest.mark.asyncio
@patch('local_pulse.services.event_search.get_firestore_client')
async def test_search_events_by_filters_with_date_range(mock_firestore):
    """Test searching events with date range filters."""
    mock_client = MagicMock()
    mock_firestore.return_value = mock_client
    
    mock_collection = MagicMock()
    mock_client.collection.return_value = mock_collection
    
    mock_query = MagicMock()
    mock_collection.where.return_value = mock_query
    mock_query.where.return_value = mock_query
    mock_query.limit.return_value = mock_query
    mock_query.stream.return_value = []
    
    # Test with date range
    filters = QueryFilter(date_range=("2025-01-01", "2025-01-31"))
    await search_events_by_filters(filters)
    
    # Verify date filters were applied to query
    assert mock_query.where.call_count >= 2  # Should have date filters


@pytest.mark.asyncio
@patch('local_pulse.services.event_search.get_firestore_client')
async def test_search_events_firestore_error(mock_firestore):
    """Test search events with Firestore error."""
    mock_firestore.side_effect = Exception("Firestore connection error")
    
    filters = QueryFilter(venues=["Test Venue"])
    results = await search_events_by_filters(filters)
    
    assert results == []


@pytest.mark.asyncio
@patch('local_pulse.services.event_search.get_firestore_client')
async def test_get_recent_events(mock_firestore):
    """Test getting recent events."""
    mock_client = MagicMock()
    mock_firestore.return_value = mock_client
    
    mock_collection = MagicMock()
    mock_client.collection.return_value = mock_collection
    
    mock_query = MagicMock()
    mock_collection.where.return_value = mock_query
    mock_query.order_by.return_value = mock_query
    mock_query.limit.return_value = mock_query
    
    # Mock document data
    mock_doc = MagicMock()
    mock_doc.id = "recent_doc_id"
    mock_doc.to_dict.return_value = {
        "analysis_success": True,
        "events": [{
            "eventName": "Recent Event",
            "venue": {"name": "Recent Venue"},
            "extractionConfidence": 0.85
        }],
        "timestamp": "2025-01-19T12:00:00"
    }
    mock_query.stream.return_value = [mock_doc]
    
    # Test getting recent events
    results = await get_recent_events(limit=3)
    
    assert len(results) == 1
    assert results[0]["eventName"] == "Recent Event"
    assert results[0]["_document_id"] == "recent_doc_id"


@pytest.mark.asyncio
@patch('local_pulse.services.event_search.get_firestore_client')
async def test_get_recent_events_firestore_error(mock_firestore):
    """Test get recent events with Firestore error."""
    mock_firestore.side_effect = Exception("Firestore connection error")
    
    results = await get_recent_events()
    assert results == []


@pytest.mark.asyncio
@patch('local_pulse.services.event_search.get_firestore_client')
async def test_get_event_statistics(mock_firestore):
    """Test getting event statistics."""
    mock_client = MagicMock()
    mock_firestore.return_value = mock_client
    
    mock_collection = MagicMock()
    mock_client.collection.return_value = mock_collection
    
    mock_query = MagicMock()
    mock_collection.where.return_value = mock_query
    mock_query.limit.return_value = mock_query
    
    # Mock document data with multiple events
    mock_doc = MagicMock()
    mock_doc.to_dict.return_value = {
        "analysis_success": True,
        "events": [
            {
                "eventName": "Event 1",
                "venue": {"name": "Venue A"},
                "artists": ["Artist 1", "Artist 2"]
            },
            {
                "eventName": "Event 2", 
                "venue": {"name": "Venue B"},
                "artists": ["Artist 3"]
            }
        ]
    }
    mock_query.stream.return_value = [mock_doc]
    
    # Test getting statistics
    stats = await get_event_statistics()
    
    assert stats["total_documents"] == 1
    assert stats["total_events"] == 2
    assert stats["unique_venues"] == 2
    assert stats["unique_artists"] == 3
    assert "Venue A" in stats["top_venues"]
    assert "Artist 1" in stats["top_artists"]


@pytest.mark.asyncio
@patch('local_pulse.services.event_search.get_firestore_client')
async def test_get_event_statistics_firestore_error(mock_firestore):
    """Test get event statistics with Firestore error."""
    mock_firestore.side_effect = Exception("Firestore connection error")
    
    stats = await get_event_statistics()
    
    assert stats["total_documents"] == 0
    assert stats["total_events"] == 0
    assert stats["unique_venues"] == 0
    assert stats["unique_artists"] == 0


def test_complex_filter_combinations():
    """Test complex combinations of filters."""
    event = {
        "eventName": "Electronic Music Festival",
        "artists": ["DJ Test", "Electronic Producer"],
        "venue": {
            "name": "Amsterdam Club",
            "address": "Amsterdam, Netherlands"
        },
        "date": {
            "startDate_iso_8601": "2025-06-15",
            "endDate_iso_8601": "2025-06-15"
        },
        "price": {
            "priceRange": [25.0, 25.0],
            "isFree": False
        },
        "fullExtractedText": "Electronic music festival in Amsterdam"
    }
    
    # Test multiple filter combinations
    filters1 = QueryFilter(
        venues=["Amsterdam"],
        event_types=["electronic"],
        price_range=(20.0, 30.0)
    )
    assert _event_matches_filters(event, filters1) is True
    
    filters2 = QueryFilter(
        venues=["Berlin"],  # Different city
        event_types=["electronic"]
    )
    assert _event_matches_filters(event, filters2) is False
    
    filters3 = QueryFilter(
        artists=["DJ Test"],
        keywords=["festival"]
    )
    assert _event_matches_filters(event, filters3) is True


def test_filter_matching_edge_cases():
    """Test filter matching with edge cases."""
    # Event with minimal data
    minimal_event = {
        "eventName": "Minimal Event"
    }
    
    # Should handle missing fields gracefully
    filters = QueryFilter(
        venues=["Test Venue"],
        artists=["Test Artist"],
        price_range=(10.0, 20.0)
    )
    
    # Should not crash and handle missing data appropriately
    result = _event_matches_filters(minimal_event, filters)
    assert isinstance(result, bool)


def test_date_range_edge_cases():
    """Test date range matching edge cases."""
    # Event with only start date
    event_start_only = {
        "date": {
            "startDate_iso_8601": "2025-06-15"
            # No end date
        }
    }
    
    date_range = ("2025-06-01", "2025-06-30")
    result = _matches_date_filter(event_start_only, date_range)
    assert result is True
    
    # Event with malformed date
    event_bad_date = {
        "date": {
            "startDate_iso_8601": "not-a-date"
        }
    }
    
    result = _matches_date_filter(event_bad_date, date_range)
    assert result is True  # Should not filter out on parse error
