"""Tests for enrichment polling logic extracted to enrichment_poller module."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from local_pulse.ingestion.api.enrichment_poller import (
    ENRICHMENT_EVENT_DETAILS_QUERY,
    EnrichmentResult,
    wait_for_enrichment,
)
from local_pulse.shared.settings import settings


class TestEnrichmentResult:
    """Tests for EnrichmentResult dataclass."""

    def test_default_values(self):
        result = EnrichmentResult(completed=False)
        assert result.completed is False
        assert result.event_title is None
        assert result.venue_name is None
        assert result.wait_time == 0.0

    def test_with_all_values(self):
        result = EnrichmentResult(
            completed=True,
            event_title="Test Event",
            venue_name="Test Venue",
            wait_time=5.5,
        )
        assert result.completed is True
        assert result.event_title == "Test Event"
        assert result.venue_name == "Test Venue"
        assert result.wait_time == 5.5


class TestWaitForEnrichment:
    """Tests for wait_for_enrichment function."""

    @pytest.fixture
    def mock_db_pool(self):
        """Create a mock database pool."""
        pool = MagicMock()
        conn = AsyncMock()
        pool.acquire.return_value.__aenter__.return_value = conn
        pool.acquire.return_value.__aexit__.return_value = None
        return pool, conn

    @pytest.mark.asyncio
    async def test_returns_immediately_when_already_enriched(self, mock_db_pool):
        """Test that polling returns immediately if poster is already enriched."""
        pool, conn = mock_db_pool

        conn.fetchrow.side_effect = [
            {"status": "enriched"},
            {"title": "Jazz Night", "venue_name": "Blue Note"},
        ]

        result = await wait_for_enrichment(pool, "test-poster-id")

        assert result.completed is True
        assert result.event_title == "Jazz Night"
        assert result.venue_name == "Blue Note"
        assert result.wait_time == 0.0

    @pytest.mark.asyncio
    async def test_polls_until_enriched(self, mock_db_pool):
        """Test that polling continues until status becomes ready."""
        pool, conn = mock_db_pool

        conn.fetchrow.side_effect = [
            {"status": "pending"},
            {"status": "pending_enrichment"},
            {"title": "Festival", "venue_name": "Stadium"},
        ]

        with patch("local_pulse.ingestion.api.enrichment_poller.asyncio.sleep", new_callable=AsyncMock):
            result = await wait_for_enrichment(pool, "test-poster-id")

        assert result.completed is True
        assert result.event_title == "Festival"

    @pytest.mark.asyncio
    async def test_returns_incomplete_on_timeout(self, mock_db_pool):
        """Test that polling returns incomplete after timeout."""
        pool, conn = mock_db_pool

        conn.fetchrow.return_value = {"status": "pending"}

        with patch("local_pulse.ingestion.api.enrichment_poller.asyncio.sleep", new_callable=AsyncMock):
            result = await wait_for_enrichment(
                pool, "test-poster-id", poll_interval=0.05, timeout=0.1
            )

        assert result.completed is False
        assert result.event_title is None
        assert result.venue_name is None

    @pytest.mark.asyncio
    async def test_handles_missing_event_details(self, mock_db_pool):
        """Test handling when event row is None."""
        pool, conn = mock_db_pool

        conn.fetchrow.side_effect = [
            {"status": "enriched"},
            None,
        ]

        result = await wait_for_enrichment(pool, "test-poster-id")

        assert result.completed is True
        assert result.event_title is None
        assert result.venue_name is None

    @pytest.mark.asyncio
    async def test_handles_partial_event_details(self, mock_db_pool):
        """Test handling when only some event details exist."""
        pool, conn = mock_db_pool

        conn.fetchrow.side_effect = [
            {"status": "enriched"},
            {"title": "Concert", "venue_name": None},
        ]

        result = await wait_for_enrichment(pool, "test-poster-id")

        assert result.completed is True
        assert result.event_title == "Concert"
        assert result.venue_name is None

    @pytest.mark.asyncio
    async def test_returns_incomplete_when_poster_not_found(self, mock_db_pool):
        """Test that polling returns incomplete when poster doesn't exist in database."""
        pool, conn = mock_db_pool

        # Poster not found returns None for status query
        conn.fetchrow.return_value = None

        with patch("local_pulse.ingestion.api.enrichment_poller.asyncio.sleep", new_callable=AsyncMock):
            result = await wait_for_enrichment(
                pool, "nonexistent-poster-id", poll_interval=0.05, timeout=0.1
            )

        assert result.completed is False
        assert result.event_title is None
        assert result.venue_name is None

    @pytest.mark.asyncio
    async def test_wait_for_enrichment_handles_db_error(self, mock_db_pool):
        """Test that database errors surface to the caller."""
        pool, conn = mock_db_pool

        conn.fetchrow.side_effect = RuntimeError("db unavailable")

        with pytest.raises(RuntimeError, match="db unavailable"):
            await wait_for_enrichment(pool, "test-poster-id", poll_interval=0.1, timeout=0.2)

    @pytest.mark.asyncio
    async def test_wait_time_tracks_elapsed_time(self, mock_db_pool):
        """Test that wait_time correctly tracks elapsed polling time."""
        pool, conn = mock_db_pool

        # Return pending twice, then pending_enrichment
        conn.fetchrow.side_effect = [
            {"status": "pending"},
            {"status": "pending"},
            {"status": "pending_enrichment"},
            {"title": "Test Event", "venue_name": "Test Venue"},
        ]

        with patch("local_pulse.ingestion.api.enrichment_poller.asyncio.sleep", new_callable=AsyncMock):
            result = await wait_for_enrichment(
                pool, "test-poster-id", poll_interval=0.5, timeout=10.0
            )

        assert result.completed is True
        # After 2 polls with 0.5 interval, wait_time should be 1.0
        assert result.wait_time == 1.0


class TestEnrichmentConstants:
    """Tests for enrichment polling constants."""

    def test_poll_interval_is_reasonable(self):
        """Poll interval should be short but not too aggressive."""
        assert 0.1 <= settings.enrichment_poll_interval_seconds <= 2.0

    def test_timeout_is_reasonable(self):
        """Timeout should allow for enrichment to complete."""
        assert 30.0 <= settings.enrichment_timeout_seconds <= 120.0


class TestEnrichmentEventDetailsQuery:
    """Regression tests for the SQL query used by the enrichment poller."""

    def test_query_does_not_reference_dropped_entities_table(self):
        """The entities table was dropped; the poller must not join it."""
        normalized = " ".join(ENRICHMENT_EVENT_DETAILS_QUERY.lower().split())
        assert " entities " not in normalized
        assert "join entities" not in normalized

    def test_query_reads_venue_name_from_search_blob(self):
        """Venue name should now be sourced from posters.search_blob."""
        normalized = " ".join(ENRICHMENT_EVENT_DETAILS_QUERY.lower().split())
        assert "search_blob" in normalized
        assert "venue_name" in normalized
