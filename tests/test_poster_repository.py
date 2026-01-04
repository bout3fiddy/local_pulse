"""
Comprehensive Test Suite for PosterRepository.

Purpose:
    Tests the PosterRepository class that handles poster database operations
    including status updates, metadata loading, rejection handling,
    and cost metrics flushing.

Test Coverage:
    - Update poster status
    - Load poster metadata
    - Mark poster as rejected
    - Flush cost metrics
"""

from unittest.mock import AsyncMock, MagicMock

import pytest

from apps.enrichment.repositories.poster_repository import PosterRepository


@pytest.fixture
def mock_db_pool():
    """Mock database connection pool with proper async context manager."""
    pool = MagicMock()

    conn = MagicMock()
    conn.fetchrow = AsyncMock()
    conn.fetch = AsyncMock()
    conn.fetchval = AsyncMock()
    conn.execute = AsyncMock()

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


class TestPosterRepositoryUpdateStatus:
    """Test poster status update functionality."""

    @pytest.mark.asyncio
    async def test_update_status_enriched(self, mock_db_pool):
        """Should update status to 'enriched'."""
        repo = PosterRepository(mock_db_pool)

        await repo.update_status("test-poster-id", "enriched")

        mock_db_pool._mock_conn.execute.assert_called_once()
        call_args = mock_db_pool._mock_conn.execute.call_args
        assert "UPDATE posters" in call_args[0][0]
        assert call_args[0][1] == "enriched"
        assert call_args[0][2] == "test-poster-id"

    @pytest.mark.asyncio
    async def test_update_status_failed(self, mock_db_pool):
        """Should update status to 'failed'."""
        repo = PosterRepository(mock_db_pool)

        await repo.update_status("test-poster-id", "failed")

        call_args = mock_db_pool._mock_conn.execute.call_args
        assert call_args[0][1] == "failed"

    @pytest.mark.asyncio
    async def test_update_status_pending(self, mock_db_pool):
        """Should update status to 'pending_deep_enrichment'."""
        repo = PosterRepository(mock_db_pool)

        await repo.update_status("test-poster-id", "pending_deep_enrichment")

        call_args = mock_db_pool._mock_conn.execute.call_args
        assert call_args[0][1] == "pending_deep_enrichment"


class TestPosterRepositoryMarkRejected:
    """Test poster rejection functionality."""

    @pytest.mark.asyncio
    async def test_mark_rejected(self, mock_db_pool):
        """Should mark poster as rejected."""
        repo = PosterRepository(mock_db_pool)

        await repo.mark_rejected(
            "test-poster-id",
            "duplicate_content",
            "This poster is a duplicate of poster-123",
        )

        # Should have called update_status with 'rejected'
        call_args = mock_db_pool._mock_conn.execute.call_args
        assert call_args[0][1] == "rejected"

    @pytest.mark.asyncio
    async def test_mark_rejected_without_details(self, mock_db_pool):
        """Should mark poster as rejected without details."""
        repo = PosterRepository(mock_db_pool)

        await repo.mark_rejected("test-poster-id", "not_event_poster")

        call_args = mock_db_pool._mock_conn.execute.call_args
        assert call_args[0][1] == "rejected"


class TestPosterRepositoryLoadMetadata:
    """Test poster metadata loading functionality."""

    @pytest.mark.asyncio
    async def test_load_metadata_found(self, mock_db_pool):
        """Should return metadata dict when poster exists."""
        repo = PosterRepository(mock_db_pool)

        # Mock the database row
        mock_row = {
            "poster_id": "test-poster-id",
            "file_path": "gs://bucket/poster.jpg",
            "website_url": "https://example.com/event",
            "status": "pending_enrichment",
            "user_provided_urls": ["https://spotify.com/artist/123"],
            "location_hint": "Amsterdam, Netherlands",
            "extra_context": "Underground techno event",
            "ticketing_url": "https://tickets.example.com",
            "region": "NL",
        }
        mock_db_pool._mock_conn.fetchrow.return_value = mock_row

        result = await repo.load_metadata("test-poster-id")

        assert result is not None
        assert result["poster_id"] == "test-poster-id"
        assert result["file_path"] == "gs://bucket/poster.jpg"
        assert result["location_hint"] == "Amsterdam, Netherlands"
        assert result["region"] == "NL"

    @pytest.mark.asyncio
    async def test_load_metadata_not_found(self, mock_db_pool):
        """Should return None when poster doesn't exist."""
        repo = PosterRepository(mock_db_pool)

        mock_db_pool._mock_conn.fetchrow.return_value = None

        result = await repo.load_metadata("nonexistent-id")

        assert result is None

    @pytest.mark.asyncio
    async def test_load_metadata_partial_data(self, mock_db_pool):
        """Should handle partial metadata (some fields None)."""
        repo = PosterRepository(mock_db_pool)

        mock_row = {
            "poster_id": "test-poster-id",
            "file_path": "gs://bucket/poster.jpg",
            "website_url": None,
            "status": "pending_enrichment",
            "user_provided_urls": None,
            "location_hint": None,
            "extra_context": None,
            "ticketing_url": None,
            "region": None,
        }
        mock_db_pool._mock_conn.fetchrow.return_value = mock_row

        result = await repo.load_metadata("test-poster-id")

        assert result is not None
        assert result["poster_id"] == "test-poster-id"
        assert result["website_url"] is None
        assert result["location_hint"] is None


class TestPosterRepositoryProcessingState:
    """Test processing state retrieval."""

    @pytest.mark.asyncio
    async def test_get_processing_state_found(self, mock_db_pool):
        repo = PosterRepository(mock_db_pool)

        mock_db_pool._mock_conn.fetchrow.return_value = {
            "status": "compiled",
            "compiled_pulse_script": "# Event",
            "compiled_at": None,
        }

        result = await repo.get_processing_state("poster-1")

        assert result.status == "compiled"
        assert result.is_compiled() is True

    @pytest.mark.asyncio
    async def test_get_processing_state_missing(self, mock_db_pool):
        repo = PosterRepository(mock_db_pool)

        mock_db_pool._mock_conn.fetchrow.return_value = None

        result = await repo.get_processing_state("poster-1")

        assert result.status is None
        assert result.is_compiled() is False


class TestPosterRepositoryFlushCostMetrics:
    """Test cost metrics flushing functionality."""

    @pytest.mark.asyncio
    async def test_flush_cost_metrics_success(self, mock_db_pool):
        """Should flush cost metrics to database successfully."""
        repo = PosterRepository(mock_db_pool)

        # Mock cost tracker
        mock_cost_tracker = MagicMock()
        mock_cost_tracker.flush_to_db = AsyncMock()

        await repo.flush_cost_metrics(
            poster_id="test-poster-id",
            run_id="run-uuid",
            stage="pre_enrichment",
            cost_tracker=mock_cost_tracker,
        )

        mock_cost_tracker.flush_to_db.assert_called_once_with(
            "test-poster-id",
            "run-uuid",
            "pre_enrichment",
            mock_db_pool._mock_conn,
        )

    @pytest.mark.asyncio
    async def test_flush_cost_metrics_failure_does_not_raise(self, mock_db_pool):
        """Cost tracking failure should not raise (non-blocking)."""
        repo = PosterRepository(mock_db_pool)

        # Mock cost tracker that raises exception
        mock_cost_tracker = MagicMock()
        mock_cost_tracker.flush_to_db = AsyncMock(
            side_effect=Exception("Database error")
        )

        # Should not raise - cost tracking is non-blocking
        await repo.flush_cost_metrics(
            poster_id="test-poster-id",
            run_id="run-uuid",
            stage="pre_enrichment",
            cost_tracker=mock_cost_tracker,
        )

        # Verify it was called despite error
        mock_cost_tracker.flush_to_db.assert_called_once()

    @pytest.mark.asyncio
    async def test_flush_cost_metrics_different_stages(self, mock_db_pool):
        """Should work with different processing stages."""
        repo = PosterRepository(mock_db_pool)

        mock_cost_tracker = MagicMock()
        mock_cost_tracker.flush_to_db = AsyncMock()

        stages = ["pre_enrichment", "deep_enrichment", "compilation"]

        for stage in stages:
            await repo.flush_cost_metrics(
                poster_id="test-poster-id",
                run_id="run-uuid",
                stage=stage,
                cost_tracker=mock_cost_tracker,
            )

            call_args = mock_cost_tracker.flush_to_db.call_args
            assert call_args[0][2] == stage


class TestPosterRepositoryFetchPending:
    """Test fetching pending posters functionality."""

    @pytest.fixture
    def mock_db_pool_with_transaction(self):
        """Mock database pool with transaction support."""
        pool = MagicMock()

        conn = MagicMock()
        conn.fetch = AsyncMock()
        conn.execute = AsyncMock()

        # Transaction context manager
        class TransactionContextManager:
            async def __aenter__(self):
                return None

            async def __aexit__(self, exc_type, exc_val, exc_tb):
                return None

        # Acquire context manager that also supports transaction
        class AcquireContextManager:
            async def __aenter__(self):
                return conn

            async def __aexit__(self, exc_type, exc_val, exc_tb):
                return None

        # Make connection support transaction context
        conn.transaction.return_value = TransactionContextManager()
        pool.acquire.return_value = AcquireContextManager()
        pool._mock_conn = conn

        return pool

    @pytest.mark.asyncio
    async def test_fetch_pending_returns_posters(self, mock_db_pool_with_transaction):
        """Should return list of pending posters."""
        repo = PosterRepository(mock_db_pool_with_transaction)

        # Mock database rows
        mock_rows = [
            {"poster_id": "poster-1", "file_path": "/path/1.jpg", "processing_date": "2024-01-01"},
            {"poster_id": "poster-2", "file_path": "/path/2.jpg", "processing_date": "2024-01-02"},
        ]
        mock_db_pool_with_transaction._mock_conn.fetch.return_value = mock_rows

        result = await repo.fetch_pending(batch_size=10)

        assert len(result) == 2
        assert result[0]["poster_id"] == "poster-1"
        assert result[1]["poster_id"] == "poster-2"

    @pytest.mark.asyncio
    async def test_fetch_pending_respects_batch_size(self, mock_db_pool_with_transaction):
        """Should pass batch_size to LIMIT clause."""
        repo = PosterRepository(mock_db_pool_with_transaction)
        mock_db_pool_with_transaction._mock_conn.fetch.return_value = []

        await repo.fetch_pending(batch_size=5)

        call_args = mock_db_pool_with_transaction._mock_conn.fetch.call_args
        # First arg is the query, second is the batch_size
        assert call_args[0][1] == 5

    @pytest.mark.asyncio
    async def test_fetch_pending_empty_list(self, mock_db_pool_with_transaction):
        """Should return empty list when no pending posters."""
        repo = PosterRepository(mock_db_pool_with_transaction)
        mock_db_pool_with_transaction._mock_conn.fetch.return_value = []

        result = await repo.fetch_pending(batch_size=10)

        assert result == []


class TestPosterRepositoryMarkFailed:
    """Test marking posters as failed functionality."""

    @pytest.mark.asyncio
    async def test_mark_failed_updates_status(self, mock_db_pool):
        """Should set status to 'failed' and store error message."""
        repo = PosterRepository(mock_db_pool)

        await repo.mark_failed("test-poster-id", "Database connection error")

        call_args = mock_db_pool._mock_conn.execute.call_args
        query = call_args[0][0]
        assert "status = 'failed'" in query
        assert "failed_reason" in query
        assert call_args[0][1] == "test-poster-id"
        assert call_args[0][2] == "Database connection error"

    @pytest.mark.asyncio
    async def test_mark_failed_truncates_long_message(self, mock_db_pool):
        """Should truncate error message to 500 characters."""
        repo = PosterRepository(mock_db_pool)

        long_message = "x" * 600  # Longer than 500 chars

        await repo.mark_failed("test-poster-id", long_message)

        call_args = mock_db_pool._mock_conn.execute.call_args
        # The third argument (error_message) should be truncated
        assert len(call_args[0][2]) == 500

    @pytest.mark.asyncio
    async def test_mark_failed_empty_message(self, mock_db_pool):
        """Should handle empty error message."""
        repo = PosterRepository(mock_db_pool)

        await repo.mark_failed("test-poster-id", "")

        call_args = mock_db_pool._mock_conn.execute.call_args
        assert call_args[0][2] == ""


class TestPosterRepositoryIntegration:
    """Integration-style tests for PosterRepository."""

    @pytest.mark.asyncio
    async def test_typical_enrichment_workflow(self, mock_db_pool):
        """Test typical enrichment workflow: load -> update -> flush."""
        repo = PosterRepository(mock_db_pool)

        # Mock metadata load
        mock_row = {
            "poster_id": "test-poster-id",
            "file_path": "gs://bucket/poster.jpg",
            "website_url": None,
            "status": "pending_enrichment",
            "user_provided_urls": None,
            "location_hint": "Amsterdam",
            "extra_context": None,
            "ticketing_url": None,
            "region": "NL",
        }
        mock_db_pool._mock_conn.fetchrow.return_value = mock_row

        # Step 1: Load metadata
        metadata = await repo.load_metadata("test-poster-id")
        assert metadata is not None
        assert metadata["status"] == "pending_enrichment"

        # Step 2: Update status to processing
        await repo.update_status("test-poster-id", "processing")

        # Step 3: Update status to enriched
        await repo.update_status("test-poster-id", "enriched")

        # Step 4: Flush metrics
        mock_cost_tracker = MagicMock()
        mock_cost_tracker.flush_to_db = AsyncMock()
        await repo.flush_cost_metrics(
            "test-poster-id", "run-uuid", "pre_enrichment", mock_cost_tracker
        )

        # Verify all calls were made
        assert mock_db_pool._mock_conn.fetchrow.call_count == 1
        assert mock_db_pool._mock_conn.execute.call_count == 2
        assert mock_cost_tracker.flush_to_db.call_count == 1
