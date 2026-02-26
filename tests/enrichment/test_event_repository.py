"""
Comprehensive Test Suite for EventRepository.

Purpose:
    Tests the EventRepository class that handles event database operations
    including storing events, date normalization, and pricing normalization.

Test Coverage:
    - Store events (single and multi-day)
    - Date normalization to next occurrence
    - Pricing normalization (string, list, dict)
    - Event datetimes parsing
"""

from datetime import date, datetime, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest

from local_pulse.pipeline.enrichment.repositories.event_repository import EventRepository
from local_pulse.pipeline.parsing.date_parser import normalize_to_next_occurrence as normalize_event_date_to_next_occurrence


@pytest.fixture
def mock_db_pool():
    """Mock database connection pool with proper async context manager."""
    pool = MagicMock()

    class TransactionContextManager:
        async def __aenter__(self):
            return None

        async def __aexit__(self, exc_type, exc_val, exc_tb):
            return None

    conn = MagicMock()
    conn.fetchrow = AsyncMock()
    conn.fetch = AsyncMock()
    conn.fetchval = AsyncMock()
    conn.execute = AsyncMock()
    conn.transaction.return_value = TransactionContextManager()

    class AcquireContextManager:
        async def __aenter__(self):
            return conn

        async def __aexit__(self, exc_type, exc_val, exc_tb):
            return None

    ctx_manager = AcquireContextManager()
    pool.acquire.return_value = ctx_manager

    pool._mock_conn = conn
    pool._mock_ctx = ctx_manager

    return pool


class TestNormalizeDateToNextOccurrence:
    """Test date normalization logic."""

    def test_future_date_preserved(self):
        """Future dates should be kept as-is."""
        future_dt = datetime(2026, 6, 15, 20, 0, tzinfo=timezone.utc)
        ref_date = date(2025, 1, 1)

        result = normalize_event_date_to_next_occurrence(future_dt, ref_date)

        assert result.year == 2026
        assert result.month == 6
        assert result.day == 15

    def test_past_date_normalized_to_next_year(self):
        """Past dates should be normalized to next occurrence."""
        past_dt = datetime(2024, 3, 15, 20, 0, tzinfo=timezone.utc)
        ref_date = date(2025, 6, 1)

        result = normalize_event_date_to_next_occurrence(past_dt, ref_date)

        # March 15 is before June 1, so should be next year
        assert result.year == 2026
        assert result.month == 3
        assert result.day == 15

    def test_past_date_same_year_if_upcoming(self):
        """Past dates should stay same year if still upcoming in current year."""
        past_dt = datetime(2024, 9, 15, 20, 0, tzinfo=timezone.utc)
        ref_date = date(2025, 3, 1)

        result = normalize_event_date_to_next_occurrence(past_dt, ref_date)

        # September 15 is after March 1, so should be this year
        assert result.year == 2025
        assert result.month == 9
        assert result.day == 15

    def test_feb_29_on_non_leap_year(self):
        """Feb 29 on non-leap year should be handled gracefully."""
        leap_dt = datetime(2024, 2, 29, 20, 0, tzinfo=timezone.utc)
        ref_date = date(2025, 3, 1)

        result = normalize_event_date_to_next_occurrence(leap_dt, ref_date)

        # Feb 29 doesn't exist in 2025/2026, should fallback to Feb 28
        assert result.month == 2
        assert result.day == 28

    def test_naive_datetime_gets_utc(self):
        """Naive datetimes should be assigned UTC timezone."""
        naive_dt = datetime(2026, 6, 15, 20, 0)  # No timezone
        ref_date = date(2025, 1, 1)

        result = normalize_event_date_to_next_occurrence(naive_dt, ref_date)

        assert result.tzinfo == timezone.utc

    def test_today_is_valid(self):
        """Event today should not be pushed to next year."""
        today = datetime.now(timezone.utc)
        ref_date = today.date()

        result = normalize_event_date_to_next_occurrence(today, ref_date)

        assert result.date() == ref_date

    def test_none_reference_date_uses_today(self):
        """None reference_date should default to today."""
        future_dt = datetime(2030, 6, 15, 20, 0, tzinfo=timezone.utc)

        result = normalize_event_date_to_next_occurrence(future_dt, None)

        assert result.year == 2030


class TestEventRepositoryStoreEvents:
    """Test event storage functionality."""

    @pytest.mark.asyncio
    async def test_store_events_empty_list(self, mock_db_pool):
        """Storing empty events list should return 0."""
        repo = EventRepository(mock_db_pool)

        result = await repo.store_events("test-poster-id", [])

        assert result == 0
        mock_db_pool._mock_conn.execute.assert_not_called()

    @pytest.mark.asyncio
    async def test_store_single_event(self, mock_db_pool):
        """Storing a single event should work correctly."""
        repo = EventRepository(mock_db_pool)

        mock_db_pool._mock_conn.fetchrow.return_value = None
        # Mock count after insert
        mock_db_pool._mock_conn.fetchval.return_value = 1

        events = [
            {
                "title": "Test Event",
                "description": "A test event",
                "datetime": "2025-06-15T20:00:00Z",
                "location": "Test Venue",
                "performers": ["Artist 1"],
                "pricing": {"amount": 10, "currency": "EUR"},
            }
        ]

        result = await repo.store_events("test-poster-id", events)

        assert result == 1
        # Should delete existing events
        mock_db_pool._mock_conn.execute.assert_any_call(
            "DELETE FROM events WHERE poster_id = $1", "test-poster-id"
        )

    @pytest.mark.asyncio
    async def test_store_multi_day_event(self, mock_db_pool):
        """Multi-day events should create separate records per date."""
        repo = EventRepository(mock_db_pool)

        mock_db_pool._mock_conn.fetchrow.return_value = None
        mock_db_pool._mock_conn.fetchval.return_value = 3  # 3 dates

        events = [
            {
                "title": "Festival",
                "description": "Multi-day festival",
                "datetime": "2025-06-15T12:00:00Z",
                "datetimes": [
                    "2025-06-15T12:00:00Z",
                    "2025-06-16T12:00:00Z",
                    "2025-06-17T12:00:00Z",
                ],
                "location": "Festival Grounds",
                "performers": ["Various"],
                "pricing": {"min": 50, "max": 100, "currency": "EUR"},
            }
        ]

        result = await repo.store_events("test-poster-id", events)

        assert result == 3


class TestEventRepositoryPricingNormalization:
    """Test pricing normalization in EventRepository."""

    def test_normalize_pricing_string(self, mock_db_pool):
        """String pricing should be converted to details dict."""
        repo = EventRepository(mock_db_pool)

        result = repo._normalize_pricing("Free entry")

        assert result == {"free": True}

    def test_normalize_pricing_list(self, mock_db_pool):
        """List pricing should extract numeric values."""
        repo = EventRepository(mock_db_pool)

        result = repo._normalize_pricing(["€10", "€20", "€30"])

        assert "min" in result
        assert "max" in result
        assert result["min"] == 10.0
        assert result["max"] == 30.0
        assert result["currency"] == "EUR"

    def test_normalize_pricing_single_value_list(self, mock_db_pool):
        """Single value list should use amount instead of min/max."""
        repo = EventRepository(mock_db_pool)

        result = repo._normalize_pricing(["€15"])

        assert "amount" in result
        assert result["amount"] == 15.0

    def test_normalize_pricing_dict_passthrough(self, mock_db_pool):
        """Dict pricing should be normalized via normalize_pricing util."""
        repo = EventRepository(mock_db_pool)

        result = repo._normalize_pricing({"amount": 25, "currency": "EUR"})

        assert result["amount"] == 25
        assert result["currency"] == "EUR"

    def test_normalize_pricing_empty(self, mock_db_pool):
        """Empty pricing should return empty dict."""
        repo = EventRepository(mock_db_pool)

        assert repo._normalize_pricing({}) == {}
        assert repo._normalize_pricing(None) == {}
        assert repo._normalize_pricing(123) == {}


class TestEventRepositoryDatetimeParsing:
    """Test datetime parsing in EventRepository."""

    def test_parse_event_datetime_iso_string(self, mock_db_pool):
        """ISO string should be parsed correctly."""
        repo = EventRepository(mock_db_pool)

        # Use future date (2030) to avoid date normalization pushing it forward
        event = {"datetime": "2030-06-15T20:00:00Z"}
        result = repo._parse_event_datetime(event)

        assert result is not None
        assert result.year == 2030
        assert result.month == 6
        assert result.day == 15

    def test_parse_event_datetime_already_datetime(self, mock_db_pool):
        """Datetime object should be passed through."""
        repo = EventRepository(mock_db_pool)

        # Use future date (2030) to avoid date normalization pushing it forward
        dt = datetime(2030, 6, 15, 20, 0, tzinfo=timezone.utc)
        event = {"datetime": dt}
        result = repo._parse_event_datetime(event)

        assert result is not None
        assert result.year == 2030

    def test_parse_event_datetime_none(self, mock_db_pool):
        """Missing datetime should return None."""
        repo = EventRepository(mock_db_pool)

        event = {"title": "No date event"}
        result = repo._parse_event_datetime(event)

        assert result is None

    def test_parse_event_datetime_invalid(self, mock_db_pool):
        """Invalid datetime string should return None."""
        repo = EventRepository(mock_db_pool)

        event = {"datetime": "not-a-date"}
        result = repo._parse_event_datetime(event)

        assert result is None

    def test_parse_event_datetimes_array(self, mock_db_pool):
        """Array of datetimes should be parsed and sorted."""
        repo = EventRepository(mock_db_pool)

        event = {
            "datetimes": [
                "2025-06-17T20:00:00Z",
                "2025-06-15T20:00:00Z",
                "2025-06-16T20:00:00Z",
            ]
        }
        result = repo._parse_event_datetimes(event, None)

        assert len(result) == 3
        # Should be sorted chronologically
        assert result[0].day == 15
        assert result[1].day == 16
        assert result[2].day == 17

    def test_parse_event_datetimes_fallback_to_primary(self, mock_db_pool):
        """Empty datetimes should fallback to primary datetime."""
        repo = EventRepository(mock_db_pool)

        primary = datetime(2025, 6, 15, 20, 0, tzinfo=timezone.utc)
        event = {"datetimes": []}
        result = repo._parse_event_datetimes(event, primary)

        assert len(result) == 1
        assert result[0] == primary
