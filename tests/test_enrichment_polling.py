"""Tests for enrichment polling logic in routes module."""

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from apps.ingestion.api.routes import (
    ENRICHMENT_POLL_INTERVAL_SECONDS,
    ENRICHMENT_TIMEOUT_SECONDS,
    EnrichmentResult,
    wait_for_enrichment,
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


class TestWaitForEnrichment:
    """Tests for wait_for_enrichment polling logic."""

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

        # First query returns enriched status
        conn.fetchrow.side_effect = [
            {"status": "enriched"},  # Status check
            {"title": "Jazz Night", "venue_name": "Blue Note"},  # Event details
        ]

        result = await wait_for_enrichment("test-poster-id", pool)

        assert result.completed is True
        assert result.event_title == "Jazz Night"
        assert result.venue_name == "Blue Note"
        assert result.wait_time == 0.0

    @pytest.mark.asyncio
    async def test_polls_until_enriched(self, mock_db_pool):
        """Test that polling continues until status becomes enriched."""
        pool, conn = mock_db_pool

        # Simulate: pending -> pending -> enriched
        conn.fetchrow.side_effect = [
            {"status": "pending_enrichment"},
            {"status": "pending_enrichment"},
            {"status": "enriched"},
            {"title": "Festival", "venue_name": "Stadium"},
        ]

        with patch("apps.ingestion.api.routes.asyncio.sleep", new_callable=AsyncMock):
            result = await wait_for_enrichment("test-poster-id", pool)

        assert result.completed is True
        assert result.event_title == "Festival"

    @pytest.mark.asyncio
    async def test_returns_incomplete_on_timeout(self, mock_db_pool):
        """Test that polling returns incomplete after timeout."""
        pool, conn = mock_db_pool

        # Always return pending status
        conn.fetchrow.return_value = {"status": "pending_enrichment"}

        # Patch timeout to a small value for fast test
        with patch("apps.ingestion.api.routes.ENRICHMENT_TIMEOUT_SECONDS", 0.1):
            with patch(
                "apps.ingestion.api.routes.ENRICHMENT_POLL_INTERVAL_SECONDS", 0.05
            ):
                with patch(
                    "apps.ingestion.api.routes.asyncio.sleep", new_callable=AsyncMock
                ):
                    result = await wait_for_enrichment("test-poster-id", pool)

        assert result.completed is False
        assert result.event_title is None
        assert result.venue_name is None

    @pytest.mark.asyncio
    async def test_handles_missing_event_details(self, mock_db_pool):
        """Test handling when event row is None."""
        pool, conn = mock_db_pool

        conn.fetchrow.side_effect = [
            {"status": "enriched"},
            None,  # No event details found
        ]

        result = await wait_for_enrichment("test-poster-id", pool)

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

        result = await wait_for_enrichment("test-poster-id", pool)

        assert result.completed is True
        assert result.event_title == "Concert"
        assert result.venue_name is None


class TestEnrichmentConstants:
    """Tests for enrichment polling constants."""

    def test_poll_interval_is_reasonable(self):
        """Poll interval should be short but not too aggressive."""
        assert 0.1 <= ENRICHMENT_POLL_INTERVAL_SECONDS <= 2.0

    def test_timeout_is_reasonable(self):
        """Timeout should allow for enrichment to complete."""
        assert 30.0 <= ENRICHMENT_TIMEOUT_SECONDS <= 120.0
