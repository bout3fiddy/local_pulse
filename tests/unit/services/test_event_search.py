"""
Tests for event search functionality.

@author: Local Pulse Team
@version: 3.0.0
"""

import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from datetime import datetime, timedelta
from typing import Dict, Any, List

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


class TestEventSearch:
    """Test event search functionality."""

    @pytest.fixture
    def sample_event(self) -> Dict[str, Any]:
        """Sample event data for testing."""
        return {
            "eventName": "ELEKTRON LONGING RESILIENCE",
            "artists": ["PLASTIC PERSOON", "BOTERBOTER", "WILDGROEI"],
            "venue": {
                "name": "VOGELFREI UTRECHT",
                "address": "Utrecht, Netherlands",
                "locationDetails": None
            },
            "date": {
                "rawText": "31 okt + 01 nov",
                "startDate_iso_8601": "2025-10-31",
                "endDate_iso_8601": "2025-11-01"
            },
            "time": {
                "rawText": "20:00 - 01:00",
                "startTime_24h": "20:00",
                "endTime_24h": "01:00"
            },
            "price": {
                "rawText": "EARLY - €18",
                "priceDescription": None,
                "priceRange": [18.0, 18.0],
                "currency": "EUR",
                "isFree": False
            },
            "fullExtractedText": "ELEKTRON LONGING RESILIENCE electronic music event",
            "extractionConfidence": 0.85
        }

    @pytest.fixture
    def sample_free_event(self) -> Dict[str, Any]:
        """Sample free event data for testing."""
        return {
            "eventName": "Free Jazz Concert",
            "artists": ["Jazz Trio"],
            "venue": {
                "name": "Central Park",
                "address": "New York, NY",
                "locationDetails": None
            },
            "date": {
                "rawText": "Tomorrow",
                "startDate_iso_8601": "2025-01-20",
                "endDate_iso_8601": "2025-01-20"
            },
            "price": {
                "rawText": "Free Entry",
                "isFree": True,
                "priceRange": [0.0, 0.0]
            },
            "fullExtractedText": "Free Jazz Concert in the park",
            "extractionConfidence": 0.9
        }

    def test_matches_venue_filter_positive(self, sample_event):
        """Test venue filter matching with positive result."""
        venues = ["VOGELFREI", "Utrecht"]
        result = _matches_venue_filter(sample_event, venues)
        assert result is True

    def test_matches_venue_filter_negative(self, sample_event):
        """Test venue filter matching with negative result."""
        venues = ["Paradiso", "Amsterdam"]
        result = _matches_venue_filter(sample_event, venues)
        assert result is False

    def test_matches_venue_filter_address(self, sample_event):
        """Test venue filter matching with address."""
        venues = ["Netherlands"]
        result = _matches_venue_filter(sample_event, venues)
        assert result is True

    def test_matches_price_filter_within_range(self, sample_event):
        """Test price filter with event within range."""
        price_range = (10.0, 25.0)
        result = _matches_price_filter(sample_event, price_range)
        assert result is True

    def test_matches_price_filter_outside_range(self, sample_event):
        """Test price filter with event outside range."""
        price_range = (25.0, 50.0)
        result = _matches_price_filter(sample_event, price_range)
        assert result is False

    def test_matches_price_filter_exact_match(self, sample_event):
        """Test price filter with exact price match."""
        price_range = (18.0, 18.0)
        result = _matches_price_filter(sample_event, price_range)
        assert result is True

    def test_matches_free_filter_paid_event(self, sample_event):
        """Test free filter with paid event."""
        result = _matches_free_filter(sample_event, True)
        assert result is False
        
        result = _matches_free_filter(sample_event, False)
        assert result is True

    def test_matches_free_filter_free_event(self, sample_free_event):
        """Test free filter with free event."""
        result = _matches_free_filter(sample_free_event, True)
        assert result is True
        
        result = _matches_free_filter(sample_free_event, False)
        assert result is False

    def test_matches_artist_filter_positive(self, sample_event):
        """Test artist filter matching with positive result."""
        artists = ["PLASTIC PERSOON", "Unknown Artist"]
        result = _matches_artist_filter(sample_event, artists)
        assert result is True

    def test_matches_artist_filter_partial_match(self, sample_event):
        """Test artist filter with partial name match."""
        artists = ["PLASTIC"]
        result = _matches_artist_filter(sample_event, artists)
        assert result is True

    def test_matches_artist_filter_negative(self, sample_event):
        """Test artist filter matching with negative result."""
        artists = ["Unknown Artist", "Different Band"]
        result = _matches_artist_filter(sample_event, artists)
        assert result is False

    def test_matches_event_type_filter_in_name(self, sample_event):
        """Test event type filter matching in event name."""
        event_types = ["electronic", "ELEKTRON"]
        result = _matches_event_type_filter(sample_event, event_types)
        assert result is True

    def test_matches_event_type_filter_in_text(self, sample_event):
        """Test event type filter matching in full text."""
        event_types = ["music"]
        result = _matches_event_type_filter(sample_event, event_types)
        assert result is True

    def test_matches_event_type_filter_negative(self, sample_event):
        """Test event type filter with no match."""
        event_types = ["rock", "jazz", "classical"]
        result = _matches_event_type_filter(sample_event, event_types)
        assert result is False

    def test_matches_keyword_filter_positive(self, sample_event):
        """Test keyword filter with matching keywords."""
        keywords = ["longing", "resilience"]
        result = _matches_keyword_filter(sample_event, keywords)
        assert result is True

    def test_matches_keyword_filter_venue_match(self, sample_event):
        """Test keyword filter matching venue name."""
        keywords = ["vogelfrei"]
        result = _matches_keyword_filter(sample_event, keywords)
        assert result is True

    def test_matches_keyword_filter_negative(self, sample_event):
        """Test keyword filter with no matches."""
        keywords = ["nonexistent", "random"]
        result = _matches_keyword_filter(sample_event, keywords)
        assert result is False

    def test_matches_date_filter_within_range(self, sample_event):
        """Test date filter with event within date range."""
        date_range = ("2025-10-01", "2025-11-30")
        result = _matches_date_filter(sample_event, date_range)
        assert result is True

    def test_matches_date_filter_outside_range(self, sample_event):
        """Test date filter with event outside date range."""
        date_range = ("2025-12-01", "2025-12-31")
        result = _matches_date_filter(sample_event, date_range)
        assert result is False

    def test_matches_date_filter_overlapping(self, sample_event):
        """Test date filter with overlapping date ranges."""
        date_range = ("2025-10-31", "2025-10-31")  # Single day overlap
        result = _matches_date_filter(sample_event, date_range)
        assert result is True

    def test_event_matches_filters_all_match(self, sample_event):
        """Test event matching with all filters matching."""
        filters = QueryFilter(
            venues=["VOGELFREI"],
            price_range=(10.0, 25.0),
            artists=["PLASTIC PERSOON"],
            event_types=["electronic"],
            keywords=["longing"]
        )
        
        result = _event_matches_filters(sample_event, filters)
        assert result is True

    def test_event_matches_filters_partial_match(self, sample_event):
        """Test event matching with some filters not matching."""
        filters = QueryFilter(
            venues=["VOGELFREI"],
            price_range=(25.0, 50.0),  # This won't match
            artists=["PLASTIC PERSOON"]
        )
        
        result = _event_matches_filters(sample_event, filters)
        assert result is False

    def test_event_matches_filters_empty_filters(self, sample_event):
        """Test event matching with no filters (should match all)."""
        filters = QueryFilter()
        
        result = _event_matches_filters(sample_event, filters)
        assert result is True

    @patch('local_pulse.services.event_search.get_firestore_client')
    async def test_search_events_by_filters(self, mock_firestore, sample_event):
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
            "events": [sample_event],
            "timestamp": "2025-01-19T12:00:00",
            "sender_id": "test_user"
        }
        mock_query.stream.return_value = [mock_doc]
        
        # Test search
        filters = QueryFilter(venues=["VOGELFREI"])
        results = await search_events_by_filters(filters, limit=5)
        
        assert len(results) == 1
        assert results[0]["eventName"] == "ELEKTRON LONGING RESILIENCE"
        assert results[0]["_document_id"] == "test_doc_id"

    @patch('local_pulse.services.event_search.get_firestore_client')
    async def test_get_recent_events(self, mock_firestore, sample_event):
        """Test getting recent events."""
        # Mock Firestore client and query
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
            "events": [sample_event],
            "timestamp": "2025-01-19T12:00:00"
        }
        mock_query.stream.return_value = [mock_doc]
        
        # Test getting recent events
        results = await get_recent_events(limit=3)
        
        assert len(results) == 1
        assert results[0]["eventName"] == "ELEKTRON LONGING RESILIENCE"
        assert results[0]["_document_id"] == "recent_doc_id"

    @patch('local_pulse.services.event_search.get_firestore_client')
    async def test_get_event_statistics(self, mock_firestore, sample_event):
        """Test getting event statistics."""
        # Mock Firestore client and query
        mock_client = MagicMock()
        mock_firestore.return_value = mock_client
        
        mock_collection = MagicMock()
        mock_client.collection.return_value = mock_collection
        
        mock_query = MagicMock()
        mock_collection.where.return_value = mock_query
        mock_query.limit.return_value = mock_query
        
        # Mock document data
        mock_doc = MagicMock()
        mock_doc.to_dict.return_value = {
            "analysis_success": True,
            "events": [sample_event]
        }
        mock_query.stream.return_value = [mock_doc]
        
        # Test getting statistics
        stats = await get_event_statistics()
        
        assert stats["total_documents"] == 1
        assert stats["total_events"] == 1
        assert stats["unique_venues"] == 1
        assert stats["unique_artists"] == 3  # PLASTIC PERSOON, BOTERBOTER, WILDGROEI
        assert "VOGELFREI UTRECHT" in stats["top_venues"]

    @patch('local_pulse.services.event_search.get_firestore_client')
    async def test_search_events_firestore_error(self, mock_firestore):
        """Test search events with Firestore error."""
        mock_firestore.side_effect = Exception("Firestore connection error")
        
        filters = QueryFilter(venues=["Test Venue"])
        results = await search_events_by_filters(filters)
        
        assert results == []

    @patch('local_pulse.services.event_search.get_firestore_client')
    async def test_get_recent_events_firestore_error(self, mock_firestore):
        """Test get recent events with Firestore error."""
        mock_firestore.side_effect = Exception("Firestore connection error")
        
        results = await get_recent_events()
        
        assert results == []

    @patch('local_pulse.services.event_search.get_firestore_client')
    async def test_get_event_statistics_firestore_error(self, mock_firestore):
        """Test get event statistics with Firestore error."""
        mock_firestore.side_effect = Exception("Firestore connection error")
        
        stats = await get_event_statistics()
        
        assert stats["total_documents"] == 0
        assert stats["total_events"] == 0
        assert stats["unique_venues"] == 0
        assert stats["unique_artists"] == 0


class TestFilterMatching:
    """Test individual filter matching functions."""

    def test_matches_venue_filter_empty_venue(self):
        """Test venue filter with empty venue data."""
        event = {"venue": None}
        result = _matches_venue_filter(event, ["Test Venue"])
        assert result is False

    def test_matches_price_filter_no_price_data(self):
        """Test price filter with no price data."""
        event = {"price": None}
        result = _matches_price_filter(event, (10.0, 20.0))
        assert result is True  # Should not filter out if no price data

    def test_matches_artist_filter_empty_artists(self):
        """Test artist filter with empty artists list."""
        event = {"artists": []}
        result = _matches_artist_filter(event, ["Test Artist"])
        assert result is False

    def test_matches_date_filter_invalid_dates(self):
        """Test date filter with invalid date strings."""
        event = {
            "date": {
                "startDate_iso_8601": "invalid-date",
                "endDate_iso_8601": "also-invalid"
            }
        }
        result = _matches_date_filter(event, ("2025-01-01", "2025-01-31"))
        assert result is True  # Should not filter out if date parsing fails

    def test_matches_keyword_filter_case_insensitive(self):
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


if __name__ == "__main__":
    pytest.main([__file__])
