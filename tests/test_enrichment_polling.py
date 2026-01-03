"""Tests for enrichment polling logic extracted to enrichment_poller module."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from apps.ingestion.api.enrichment_poller import (
    ENRICHMENT_POLL_INTERVAL_SECONDS,
    ENRICHMENT_TIMEOUT_SECONDS,
    EnrichmentPoller,
    EnrichmentResult,
)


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


class TestEnrichmentPoller:
    """Tests for EnrichmentPoller class."""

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

        poller = EnrichmentPoller(pool)
        result = await poller.wait_for_completion("test-poster-id")

        assert result.completed is True
        assert result.event_title == "Jazz Night"
        assert result.venue_name == "Blue Note"
        assert result.wait_time == 0.0

    @pytest.mark.asyncio
    async def test_polls_until_enriched(self, mock_db_pool):
        """Test that polling continues until status becomes enriched."""
        pool, conn = mock_db_pool

        conn.fetchrow.side_effect = [
            {"status": "pending_enrichment"},
            {"status": "pending_enrichment"},
            {"status": "enriched"},
            {"title": "Festival", "venue_name": "Stadium"},
        ]

        with patch("apps.ingestion.api.enrichment_poller.asyncio.sleep", new_callable=AsyncMock):
            poller = EnrichmentPoller(pool)
            result = await poller.wait_for_completion("test-poster-id")

        assert result.completed is True
        assert result.event_title == "Festival"

    @pytest.mark.asyncio
    async def test_returns_incomplete_on_timeout(self, mock_db_pool):
        """Test that polling returns incomplete after timeout."""
        pool, conn = mock_db_pool

        conn.fetchrow.return_value = {"status": "pending_enrichment"}

        with patch("apps.ingestion.api.enrichment_poller.asyncio.sleep", new_callable=AsyncMock):
            poller = EnrichmentPoller(pool, poll_interval=0.05, timeout=0.1)
            result = await poller.wait_for_completion("test-poster-id")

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

        poller = EnrichmentPoller(pool)
        result = await poller.wait_for_completion("test-poster-id")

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

        poller = EnrichmentPoller(pool)
        result = await poller.wait_for_completion("test-poster-id")

        assert result.completed is True
        assert result.event_title == "Concert"
        assert result.venue_name is None

    @pytest.mark.asyncio
    async def test_returns_incomplete_when_poster_not_found(self, mock_db_pool):
        """Test that polling returns incomplete when poster doesn't exist in database."""
        pool, conn = mock_db_pool

        # Poster not found returns None for status query
        conn.fetchrow.return_value = None

        with patch("apps.ingestion.api.enrichment_poller.asyncio.sleep", new_callable=AsyncMock):
            poller = EnrichmentPoller(pool, poll_interval=0.05, timeout=0.1)
            result = await poller.wait_for_completion("nonexistent-poster-id")

        assert result.completed is False
        assert result.event_title is None
        assert result.venue_name is None

    @pytest.mark.asyncio
    async def test_wait_for_completion_handles_db_error(self, mock_db_pool):
        """Test that database errors surface to the caller."""
        pool, conn = mock_db_pool

        conn.fetchrow.side_effect = RuntimeError("db unavailable")

        poller = EnrichmentPoller(pool, poll_interval=0.1, timeout=0.2)

        with pytest.raises(RuntimeError, match="db unavailable"):
            await poller.wait_for_completion("test-poster-id")

    @pytest.mark.asyncio
    async def test_wait_time_tracks_elapsed_time(self, mock_db_pool):
        """Test that wait_time correctly tracks elapsed polling time."""
        pool, conn = mock_db_pool

        # Return pending twice, then enriched
        conn.fetchrow.side_effect = [
            {"status": "pending_enrichment"},
            {"status": "pending_enrichment"},
            {"status": "enriched"},
            {"title": "Test Event", "venue_name": "Test Venue"},
        ]

        with patch("apps.ingestion.api.enrichment_poller.asyncio.sleep", new_callable=AsyncMock):
            poller = EnrichmentPoller(pool, poll_interval=0.5, timeout=10.0)
            result = await poller.wait_for_completion("test-poster-id")

        assert result.completed is True
        # After 2 polls with 0.5 interval, wait_time should be 1.0
        assert result.wait_time == 1.0


class TestEnrichmentConstants:
    """Tests for enrichment polling constants."""

    def test_poll_interval_is_reasonable(self):
        """Poll interval should be short but not too aggressive."""
        assert 0.1 <= ENRICHMENT_POLL_INTERVAL_SECONDS <= 2.0

    def test_timeout_is_reasonable(self):
        """Timeout should allow for enrichment to complete."""
        assert 30.0 <= ENRICHMENT_TIMEOUT_SECONDS <= 120.0
