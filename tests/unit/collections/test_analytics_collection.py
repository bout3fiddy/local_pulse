"""
Tests for Analytics Collection

Purpose:
    Comprehensive test coverage for analytics tracking
    including event recording, metrics aggregation, and cost tracking.

Test Coverage:
    - Event recording and retrieval
    - User statistics aggregation
    - System metrics calculation
    - Cost breakdown analysis
    - Error handling and data validation
    - Event type handling

Navigation Guide:
    1. Event recording tests (lines 40-120)
    2. User statistics tests (lines 121-200)
    3. System metrics tests (lines 201-280)
    4. Cost tracking tests (lines 281-340)
    5. Error handling tests (lines 341-400)
"""

import pytest
from datetime import datetime, timedelta
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock
import json

from de_onderbuik_v4.core.collections.analytics_collection import (
    AnalyticsCollection, AnalyticsEvent, EventType, UserStats, SystemMetrics
)


@pytest.fixture
async def mock_db_manager():
    """Mock ChromaDB manager."""
    db_manager = MagicMock()
    
    # Mock collection
    mock_collection = AsyncMock()
    db_manager.get_collection.return_value = mock_collection
    
    return db_manager, mock_collection


@pytest.fixture
async def analytics_collection(mock_db_manager):
    """Create analytics collection with mocked dependencies."""
    db_manager, mock_collection = mock_db_manager
    
    analytics = AnalyticsCollection(db_manager)
    await analytics.initialize()
    
    return analytics, mock_collection


class TestEventRecording:
    """Test analytics event recording."""

    @pytest.mark.asyncio
    async def test_record_basic_event(self, analytics_collection):
        """Test recording a basic analytics event."""
        analytics, mock_collection = analytics_collection
        
        # Mock successful add
        mock_collection.add.return_value = None
        
        # Record event
        event_id = await analytics.record_event(
            event_type=EventType.QUERY,
            user_id="usr_123",
            metadata={"query": "jazz tonight", "results": 5},
            duration_ms=150.5,
            cost=0.002
        )
        
        assert event_id.startswith("evt_")
        
        # Verify add was called correctly
        mock_collection.add.assert_called_once()
        call_args = mock_collection.add.call_args
        
        assert len(call_args[1]["ids"]) == 1
        assert len(call_args[1]["documents"]) == 1
        assert len(call_args[1]["metadatas"]) == 1
        
        # Check metadata content
        metadata = call_args[1]["metadatas"][0]
        assert metadata["event_type"] == "query"
        assert metadata["user_id"] == "usr_123"
        assert metadata["duration_ms"] == 150.5
        assert metadata["cost"] == 0.002

    @pytest.mark.asyncio
    async def test_record_event_with_error(self, analytics_collection):
        """Test recording event with error information."""
        analytics, mock_collection = analytics_collection
        
        # Mock successful add
        mock_collection.add.return_value = None
        
        # Create test error
        test_error = ValueError("Test error message")
        
        # Record error event
        event_id = await analytics.record_event(
            event_type=EventType.ERROR,
            user_id="usr_123",
            error=test_error
        )
        
        assert event_id.startswith("evt_")
        
        # Check metadata includes error info
        call_args = mock_collection.add.call_args
        metadata = call_args[1]["metadatas"][0]
        
        assert metadata["error_type"] == "ValueError"
        
        # Check document includes error message
        document_data = json.loads(call_args[1]["documents"][0])
        assert document_data["error_message"] == "Test error message"

    @pytest.mark.asyncio
    async def test_record_event_all_fields(self, analytics_collection):
        """Test recording event with all possible fields."""
        analytics, mock_collection = analytics_collection
        
        # Mock successful add
        mock_collection.add.return_value = None
        
        # Record comprehensive event
        event_id = await analytics.record_event(
            event_type=EventType.ENRICHMENT,
            user_id="usr_123",
            organizer_id="org_456",
            session_id="ses_789",
            metadata={"venue": "Jazz Cafe", "api_calls": 3},
            duration_ms=2500.0,
            cost=0.025
        )
        
        assert event_id.startswith("evt_")
        
        # Verify all fields are included
        call_args = mock_collection.add.call_args
        metadata = call_args[1]["metadatas"][0]
        
        assert metadata["event_type"] == "enrichment"
        assert metadata["user_id"] == "usr_123"
        assert metadata["organizer_id"] == "org_456"
        assert metadata["session_id"] == "ses_789"
        assert metadata["duration_ms"] == 2500.0
        assert metadata["cost"] == 0.025

    @pytest.mark.asyncio
    async def test_event_type_validation(self, analytics_collection):
        """Test that all EventType values work correctly."""
        analytics, mock_collection = analytics_collection
        
        # Mock successful add
        mock_collection.add.return_value = None
        
        # Test all event types
        for event_type in EventType:
            event_id = await analytics.record_event(
                event_type=event_type,
                user_id="usr_test"
            )
            assert event_id.startswith("evt_")


class TestUserStatistics:
    """Test user statistics aggregation."""

    @pytest.mark.asyncio
    async def test_get_user_stats_basic(self, analytics_collection):
        """Test basic user statistics retrieval."""
        analytics, mock_collection = analytics_collection
        
        # Mock user events
        now = datetime.now()
        mock_collection.get.return_value = MagicMock(
            ids=["evt1", "evt2", "evt3"],
            metadatas=[
                {
                    "event_type": "query",
                    "timestamp": now.isoformat(),
                    "cost": 0.001
                },
                {
                    "event_type": "session_start", 
                    "timestamp": (now - timedelta(hours=1)).isoformat(),
                    "cost": 0.0
                },
                {
                    "event_type": "query",
                    "timestamp": (now - timedelta(hours=2)).isoformat(),
                    "cost": 0.002
                }
            ]
        )
        
        # Get user stats
        stats = await analytics.get_user_stats("usr_123", days=7)
        
        assert stats.user_id == "usr_123"
        assert stats.total_queries == 2
        assert stats.total_sessions == 1
        assert stats.total_cost == Decimal("0.003")
        assert stats.last_active == now

    @pytest.mark.asyncio
    async def test_get_user_stats_empty(self, analytics_collection):
        """Test user statistics with no events."""
        analytics, mock_collection = analytics_collection
        
        # Mock no events
        mock_collection.get.return_value = MagicMock(ids=[])
        
        # Get user stats
        stats = await analytics.get_user_stats("usr_empty")
        
        assert stats.user_id == "usr_empty"
        assert stats.total_queries == 0
        assert stats.total_sessions == 0
        assert stats.total_cost == Decimal("0.00")
        assert stats.last_active is None

    @pytest.mark.asyncio
    async def test_get_user_stats_time_filter(self, analytics_collection):
        """Test user statistics time filtering."""
        analytics, mock_collection = analytics_collection
        
        # Get stats for 30 days
        await analytics.get_user_stats("usr_123", days=30)
        
        # Verify where clause includes time filter
        call_args = mock_collection.get.call_args
        where_clause = call_args[1]["where"]
        
        assert "user_id" in where_clause
        assert where_clause["user_id"] == "usr_123"
        assert "timestamp" in where_clause
        assert "$gte" in where_clause["timestamp"]


class TestSystemMetrics:
    """Test system-wide metrics calculation."""

    @pytest.mark.asyncio
    async def test_get_system_metrics_comprehensive(self, analytics_collection):
        """Test comprehensive system metrics calculation."""
        analytics, mock_collection = analytics_collection
        
        # Mock system events
        now = datetime.now()
        mock_collection.get.return_value = MagicMock(
            ids=["evt1", "evt2", "evt3", "evt4", "evt5"],
            metadatas=[
                {
                    "event_type": "query",
                    "user_id": "usr_1",
                    "duration_ms": 100.0,
                    "cost": 0.001
                },
                {
                    "event_type": "query", 
                    "user_id": "usr_2",
                    "duration_ms": 200.0,
                    "cost": 0.002
                },
                {
                    "event_type": "error",
                    "user_id": "usr_1",
                    "cost": 0.0
                },
                {
                    "event_type": "cache_hit",
                    "user_id": "usr_2",
                    "cost": 0.0
                },
                {
                    "event_type": "cache_miss",
                    "user_id": "usr_1", 
                    "cost": 0.0
                }
            ]
        )
        
        # Get system metrics
        metrics = await analytics.get_system_metrics(hours=24)
        
        assert metrics.total_events == 5
        assert metrics.unique_users == 2
        assert metrics.total_queries == 2
        assert metrics.total_cost == Decimal("0.003")
        assert metrics.avg_response_time_ms == 150.0  # (100 + 200) / 2
        assert metrics.error_rate == 20.0  # 1 error / 5 events * 100
        assert metrics.cache_hit_rate == 50.0  # 1 hit / 2 cache events * 100

    @pytest.mark.asyncio
    async def test_get_system_metrics_empty(self, analytics_collection):
        """Test system metrics with no events."""
        analytics, mock_collection = analytics_collection
        
        # Mock no events
        mock_collection.get.return_value = MagicMock(ids=[])
        
        # Get system metrics
        metrics = await analytics.get_system_metrics(hours=1)
        
        assert metrics.total_events == 0
        assert metrics.unique_users == 0
        assert metrics.total_queries == 0
        assert metrics.total_cost == Decimal("0.00")
        assert metrics.avg_response_time_ms == 0
        assert metrics.error_rate == 0
        assert metrics.cache_hit_rate == 0

    @pytest.mark.asyncio
    async def test_system_metrics_time_filter(self, analytics_collection):
        """Test system metrics time filtering."""
        analytics, mock_collection = analytics_collection
        
        # Get metrics for 12 hours
        await analytics.get_system_metrics(hours=12)
        
        # Verify time filter
        call_args = mock_collection.get.call_args
        where_clause = call_args[1]["where"]
        
        assert "timestamp" in where_clause
        assert "$gte" in where_clause["timestamp"]


class TestCostTracking:
    """Test cost breakdown and tracking."""

    @pytest.mark.asyncio
    async def test_get_cost_breakdown_basic(self, analytics_collection):
        """Test basic cost breakdown calculation."""
        analytics, mock_collection = analytics_collection
        
        # Mock cost events
        mock_collection.get.return_value = MagicMock(
            ids=["evt1", "evt2", "evt3"],
            metadatas=[
                {
                    "event_type": "query",
                    "cost": 0.001
                },
                {
                    "event_type": "enrichment",
                    "cost": 0.025
                },
                {
                    "event_type": "api_call",
                    "cost": 0.005
                }
            ]
        )
        
        # Get cost breakdown
        breakdown = await analytics.get_cost_breakdown(days=30)
        
        assert breakdown["query"] == 0.001
        assert breakdown["enrichment"] == 0.025
        assert breakdown["api_call"] == 0.005
        assert breakdown["total"] == 0.031
        assert breakdown["daily_average"] == 0.031 / 30

    @pytest.mark.asyncio
    async def test_get_cost_breakdown_organizer_filter(self, analytics_collection):
        """Test cost breakdown with organizer filtering."""
        analytics, mock_collection = analytics_collection
        
        # Get cost breakdown for specific organizer
        await analytics.get_cost_breakdown(organizer_id="org_123", days=7)
        
        # Verify organizer filter
        call_args = mock_collection.get.call_args
        where_clause = call_args[1]["where"]
        
        assert "organizer_id" in where_clause
        assert where_clause["organizer_id"] == "org_123"

    @pytest.mark.asyncio
    async def test_cost_breakdown_decimal_handling(self, analytics_collection):
        """Test proper decimal handling in cost calculations."""
        analytics, mock_collection = analytics_collection
        
        # Mock events with precise costs
        mock_collection.get.return_value = MagicMock(
            ids=["evt1", "evt2"],
            metadatas=[
                {
                    "event_type": "query",
                    "cost": 0.001234
                },
                {
                    "event_type": "enrichment", 
                    "cost": 0.025678
                }
            ]
        )
        
        # Get cost breakdown
        breakdown = await analytics.get_cost_breakdown(days=1)
        
        # Should handle precision correctly
        assert isinstance(breakdown["query"], float)
        assert isinstance(breakdown["enrichment"], float)
        assert isinstance(breakdown["total"], float)
        
        # Check precision
        assert abs(breakdown["total"] - 0.026912) < 0.000001

    @pytest.mark.asyncio
    async def test_cost_breakdown_empty(self, analytics_collection):
        """Test cost breakdown with no events."""
        analytics, mock_collection = analytics_collection
        
        # Mock no events
        mock_collection.get.return_value = MagicMock(ids=[], metadatas=[])
        
        # Get cost breakdown
        breakdown = await analytics.get_cost_breakdown()
        
        assert breakdown["query"] == 0.0
        assert breakdown["enrichment"] == 0.0
        assert breakdown["api_call"] == 0.0
        assert breakdown["total"] == 0.0
        assert breakdown["daily_average"] == 0.0


class TestAnalyticsEventModel:
    """Test AnalyticsEvent model functionality."""

    def test_analytics_event_creation(self):
        """Test AnalyticsEvent creation and defaults."""
        event = AnalyticsEvent(
            id="evt_test",
            timestamp=datetime.now(),
            event_type=EventType.QUERY
        )
        
        assert event.id == "evt_test"
        assert event.event_type == EventType.QUERY
        assert event.user_id is None
        assert event.metadata is None
        assert event.cost == Decimal("0.00")
        assert event.error_type is None

    def test_analytics_event_metadata_conversion(self):
        """Test metadata conversion."""
        now = datetime.now()
        event = AnalyticsEvent(
            id="evt_test",
            timestamp=now,
            event_type=EventType.ENRICHMENT,
            user_id="usr_123",
            organizer_id="org_456",
            session_id="ses_789",
            duration_ms=250.5,
            cost=Decimal("0.025")
        )
        
        metadata = event.to_metadata()
        
        assert metadata["id"] == "evt_test"
        assert metadata["timestamp"] == now.isoformat()
        assert metadata["event_type"] == "enrichment"
        assert metadata["user_id"] == "usr_123"
        assert metadata["organizer_id"] == "org_456"
        assert metadata["session_id"] == "ses_789"
        assert metadata["duration_ms"] == 250.5
        assert metadata["cost"] == 0.025
        assert metadata["date"] == now.date().isoformat()

    def test_analytics_event_document_serialization(self):
        """Test document serialization."""
        event = AnalyticsEvent(
            id="evt_test",
            timestamp=datetime.now(),
            event_type=EventType.QUERY,
            metadata={"query": "test", "results": 5},
            error_message="Test error"
        )
        
        document = event.to_document()
        
        # Should be valid JSON
        data = json.loads(document)
        assert data["event_type"] == "query"
        assert data["metadata"]["query"] == "test"
        assert data["metadata"]["results"] == 5
        assert data["error_message"] == "Test error"


class TestErrorHandling:
    """Test error handling and edge cases."""

    @pytest.mark.asyncio
    async def test_record_event_database_error(self, analytics_collection):
        """Test handling of database errors during event recording."""
        analytics, mock_collection = analytics_collection
        
        # Mock database error
        mock_collection.add.side_effect = Exception("Database error")
        
        # Should not raise exception
        try:
            event_id = await analytics.record_event(
                event_type=EventType.QUERY,
                user_id="usr_123"
            )
            # If no exception, event_id should still be returned
            assert event_id.startswith("evt_")
        except Exception:
            pytest.fail("record_event should not raise exceptions")

    @pytest.mark.asyncio
    async def test_get_user_stats_database_error(self, analytics_collection):
        """Test handling of database errors in user stats."""
        analytics, mock_collection = analytics_collection
        
        # Mock database error
        mock_collection.get.side_effect = Exception("Database error")
        
        # Should return empty stats, not crash
        stats = await analytics.get_user_stats("usr_123")
        
        assert stats.user_id == "usr_123"
        assert stats.total_queries == 0
        assert stats.total_cost == Decimal("0.00")

    @pytest.mark.asyncio
    async def test_get_system_metrics_database_error(self, analytics_collection):
        """Test handling of database errors in system metrics."""
        analytics, mock_collection = analytics_collection
        
        # Mock database error
        mock_collection.get.side_effect = Exception("Database error")
        
        # Should return empty metrics, not crash
        metrics = await analytics.get_system_metrics()
        
        assert metrics.total_events == 0
        assert metrics.unique_users == 0
        assert metrics.total_cost == Decimal("0.00")

    def test_event_type_enum_values(self):
        """Test that all expected event types are available."""
        expected_types = [
            "query", "ingestion", "enrichment", "cache_hit", "cache_miss",
            "error", "session_start", "session_end", "api_call"
        ]
        
        for expected_type in expected_types:
            # Should not raise ValueError
            event_type = EventType(expected_type)
            assert event_type.value == expected_type
