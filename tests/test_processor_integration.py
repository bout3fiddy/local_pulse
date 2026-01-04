"""
Integration Tests for Refactored Enrichment Processors

Purpose:
    Tests that PreEnrichmentProcessor and DeepEnrichmentProcessor correctly
    extend BaseEnrichmentProcessor and the template method pattern works
    as expected end-to-end.

Test Coverage:
    - Processor initialization (base class properly invoked)
    - Template method pattern (process -> _execute delegation)
    - Processing time tracking
    - Cost metric flushing on success
    - Error handling and error result creation
    - Stage name and final status configuration
"""

import json
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from apps.enrichment.config import WorkerConfig
from apps.enrichment.core.base_processor import BaseEnrichmentProcessor, EnrichmentResult
from apps.enrichment.deep_enrichment import DeepEnrichmentProcessor
from apps.enrichment.pre_enrichment import PreEnrichmentProcessor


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
    conn.executemany = AsyncMock()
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


@pytest.fixture
def mock_config():
    """Mock worker configuration."""
    config = MagicMock(spec=WorkerConfig)
    config.openrouter_api_key = "test_api_key"
    config.multimodal_model = "google/gemini-2.0-flash-lite"
    config.text_model = "google/gemini-2.0-flash-lite"
    config.spotify_client_id = None
    config.spotify_client_secret = None
    config.google_cse_api_key = "test_cse_key"
    config.google_cse_id = "test_cse_id"
    config.google_places_api_key = "test_places_key"
    config.batch_size = 10
    return config


class TestPreEnrichmentProcessorIntegration:
    """Integration tests for PreEnrichmentProcessor with base class."""

    def test_extends_base_processor(self, mock_db_pool, mock_config):
        """Verify PreEnrichmentProcessor properly extends BaseEnrichmentProcessor."""
        # Patch Google Places to avoid initialization errors
        with patch("apps.enrichment.pre_enrichment.create_places_extractor", return_value=None):
            processor = PreEnrichmentProcessor(mock_db_pool, mock_config)

        assert isinstance(processor, BaseEnrichmentProcessor)
        assert hasattr(processor, "db_pool")
        assert hasattr(processor, "config")
        assert hasattr(processor, "poster_repo")
        assert hasattr(processor, "event_repo")

    def test_stage_name_property(self, mock_db_pool, mock_config):
        """Verify stage_name property returns correct value."""
        with patch("apps.enrichment.pre_enrichment.create_places_extractor", return_value=None):
            processor = PreEnrichmentProcessor(mock_db_pool, mock_config)

        assert processor.stage_name == "pre_enrichment"

    def test_final_status_property(self, mock_db_pool, mock_config):
        """Verify _get_final_status returns correct value."""
        with patch("apps.enrichment.pre_enrichment.create_places_extractor", return_value=None):
            processor = PreEnrichmentProcessor(mock_db_pool, mock_config)

        assert processor._get_final_status() == "pending_enrichment"

    def test_create_error_result(self, mock_db_pool, mock_config):
        """Verify _create_error_result creates proper error result."""
        with patch("apps.enrichment.pre_enrichment.create_places_extractor", return_value=None):
            processor = PreEnrichmentProcessor(mock_db_pool, mock_config)

        result = processor._create_error_result(
            poster_id="test-id",
            error="Test error",
            processing_time=1.5,
        )

        assert result.success is False
        assert result.poster_id == "test-id"
        assert result.error == "Test error"
        assert result.processing_time == 1.5

    @pytest.mark.asyncio
    async def test_process_calls_execute(self, mock_db_pool, mock_config):
        """Verify process() delegates to _execute() via template method."""
        with patch("apps.enrichment.pre_enrichment.create_places_extractor", return_value=None):
            processor = PreEnrichmentProcessor(mock_db_pool, mock_config)

        # Mock _execute to track if it's called
        from apps.enrichment.pre_enrichment import PreEnrichmentResult

        mock_result = PreEnrichmentResult(
            success=True,
            poster_id="test-id",
            vision_result={},
            venue_data={},
            context_doc="test",
        )

        with patch.object(processor, "_execute", new_callable=AsyncMock) as mock_execute:
            mock_execute.return_value = mock_result

            result = await processor.process("test-id")

            mock_execute.assert_called_once()
            call_args = mock_execute.call_args
            assert call_args[0][0] == "test-id"  # poster_id
            # run_id is second positional arg - verify it's a valid UUID string
            run_id = call_args[0][1]
            assert isinstance(run_id, str)
            assert len(run_id) == 36  # UUID format

    @pytest.mark.asyncio
    async def test_process_tracks_processing_time(self, mock_db_pool, mock_config):
        """Verify process() sets processing_time on result."""
        with patch("apps.enrichment.pre_enrichment.create_places_extractor", return_value=None):
            processor = PreEnrichmentProcessor(mock_db_pool, mock_config)

        from apps.enrichment.pre_enrichment import PreEnrichmentResult

        mock_result = PreEnrichmentResult(
            success=True,
            poster_id="test-id",
            processing_time=0.0,  # Initially zero
        )

        with patch.object(processor, "_execute", new_callable=AsyncMock) as mock_execute:
            mock_execute.return_value = mock_result

            result = await processor.process("test-id")

            # Processing time should be set by base class
            assert result.processing_time > 0

    @pytest.mark.asyncio
    async def test_process_handles_exception(self, mock_db_pool, mock_config):
        """Verify process() catches exceptions and returns error result."""
        with patch("apps.enrichment.pre_enrichment.create_places_extractor", return_value=None):
            processor = PreEnrichmentProcessor(mock_db_pool, mock_config)

        with patch.object(processor, "_execute", new_callable=AsyncMock) as mock_execute:
            mock_execute.side_effect = ValueError("Test exception")

            result = await processor.process("test-id")

            assert result.success is False
            assert "Test exception" in result.error
            assert result.processing_time > 0


class TestDeepEnrichmentProcessorIntegration:
    """Integration tests for DeepEnrichmentProcessor with base class."""

    def test_extends_base_processor(self, mock_db_pool, mock_config):
        """Verify DeepEnrichmentProcessor properly extends BaseEnrichmentProcessor."""
        processor = DeepEnrichmentProcessor(mock_db_pool, mock_config)

        assert isinstance(processor, BaseEnrichmentProcessor)
        assert hasattr(processor, "db_pool")
        assert hasattr(processor, "config")
        assert hasattr(processor, "poster_repo")
        assert hasattr(processor, "event_repo")

    def test_stage_name_property(self, mock_db_pool, mock_config):
        """Verify stage_name property returns correct value."""
        processor = DeepEnrichmentProcessor(mock_db_pool, mock_config)

        assert processor.stage_name == "deep_enrichment"

    def test_final_status_property(self, mock_db_pool, mock_config):
        """Verify _get_final_status returns correct value."""
        processor = DeepEnrichmentProcessor(mock_db_pool, mock_config)

        assert processor._get_final_status() == "enriched"

    def test_create_error_result(self, mock_db_pool, mock_config):
        """Verify _create_error_result creates proper error result."""
        processor = DeepEnrichmentProcessor(mock_db_pool, mock_config)

        result = processor._create_error_result(
            poster_id="test-id",
            error="Test error",
            processing_time=2.5,
        )

        assert result.success is False
        assert result.poster_id == "test-id"
        assert result.error == "Test error"
        assert result.processing_time == 2.5

    @pytest.mark.asyncio
    async def test_process_calls_execute(self, mock_db_pool, mock_config):
        """Verify process() delegates to _execute() via template method."""
        processor = DeepEnrichmentProcessor(mock_db_pool, mock_config)

        from apps.enrichment.deep_enrichment import DeepEnrichmentResult

        mock_result = DeepEnrichmentResult(
            success=True,
            poster_id="test-id",
            entities_enriched=0,
            cache_hits=0,
            cache_misses=0,
        )

        with patch.object(processor, "_execute", new_callable=AsyncMock) as mock_execute:
            mock_execute.return_value = mock_result

            result = await processor.process("test-id")

            mock_execute.assert_called_once()
            call_kwargs = mock_execute.call_args
            assert call_kwargs[0][0] == "test-id"

    @pytest.mark.asyncio
    async def test_process_tracks_processing_time(self, mock_db_pool, mock_config):
        """Verify process() sets processing_time on result."""
        processor = DeepEnrichmentProcessor(mock_db_pool, mock_config)

        from apps.enrichment.deep_enrichment import DeepEnrichmentResult

        mock_result = DeepEnrichmentResult(
            success=True,
            poster_id="test-id",
            entities_enriched=0,
            cache_hits=0,
            cache_misses=0,
            processing_time=0.0,
        )

        with patch.object(processor, "_execute", new_callable=AsyncMock) as mock_execute:
            mock_execute.return_value = mock_result

            result = await processor.process("test-id")

            assert result.processing_time > 0

    @pytest.mark.asyncio
    async def test_process_handles_exception(self, mock_db_pool, mock_config):
        """Verify process() catches exceptions and returns error result."""
        processor = DeepEnrichmentProcessor(mock_db_pool, mock_config)

        with patch.object(processor, "_execute", new_callable=AsyncMock) as mock_execute:
            mock_execute.side_effect = RuntimeError("Database connection lost")

            result = await processor.process("test-id")

            assert result.success is False
            assert result.error is not None
            assert "Database connection lost" in result.error
            assert result.processing_time > 0


class TestCostFlushingIntegration:
    """Tests for cost metric flushing in template method."""

    @pytest.mark.asyncio
    async def test_cost_flushed_on_success(self, mock_db_pool, mock_config):
        """Verify cost metrics are flushed when processing succeeds."""
        processor = DeepEnrichmentProcessor(mock_db_pool, mock_config)

        from apps.enrichment.deep_enrichment import DeepEnrichmentResult

        mock_result = DeepEnrichmentResult(
            success=True,
            poster_id="test-id",
            entities_enriched=5,
            cache_hits=2,
            cache_misses=3,
        )

        with patch.object(processor, "_execute", new_callable=AsyncMock) as mock_execute:
            mock_execute.return_value = mock_result

            with patch.object(
                processor.poster_repo, "flush_cost_metrics", new_callable=AsyncMock
            ) as mock_flush:
                await processor.process("test-id")

                mock_flush.assert_called_once()
                call_args = mock_flush.call_args
                assert call_args[0][0] == "test-id"  # poster_id
                assert call_args[0][2] == "deep_enrichment"  # stage

    @pytest.mark.asyncio
    async def test_cost_not_flushed_on_failure(self, mock_db_pool, mock_config):
        """Verify cost metrics are NOT flushed when processing fails."""
        processor = DeepEnrichmentProcessor(mock_db_pool, mock_config)

        from apps.enrichment.deep_enrichment import DeepEnrichmentResult

        mock_result = DeepEnrichmentResult(
            success=False,
            poster_id="test-id",
            entities_enriched=0,
            cache_hits=0,
            cache_misses=0,
            error="Something went wrong",
        )

        with patch.object(processor, "_execute", new_callable=AsyncMock) as mock_execute:
            mock_execute.return_value = mock_result

            with patch.object(
                processor.poster_repo, "flush_cost_metrics", new_callable=AsyncMock
            ) as mock_flush:
                await processor.process("test-id")

                mock_flush.assert_not_called()

    @pytest.mark.asyncio
    async def test_cost_not_flushed_on_exception(self, mock_db_pool, mock_config):
        """Verify cost metrics are NOT flushed when exception occurs."""
        processor = DeepEnrichmentProcessor(mock_db_pool, mock_config)

        with patch.object(processor, "_execute", new_callable=AsyncMock) as mock_execute:
            mock_execute.side_effect = Exception("Kaboom!")

            with patch.object(
                processor.poster_repo, "flush_cost_metrics", new_callable=AsyncMock
            ) as mock_flush:
                await processor.process("test-id")

                mock_flush.assert_not_called()


class TestForceMode:
    """Tests for force mode parameter propagation."""

    @pytest.mark.asyncio
    async def test_force_mode_propagated_to_execute(self, mock_db_pool, mock_config):
        """Verify force parameter is passed to _execute."""
        processor = DeepEnrichmentProcessor(mock_db_pool, mock_config)

        from apps.enrichment.deep_enrichment import DeepEnrichmentResult

        mock_result = DeepEnrichmentResult(
            success=True,
            poster_id="test-id",
            entities_enriched=0,
            cache_hits=0,
            cache_misses=0,
        )

        with patch.object(processor, "_execute", new_callable=AsyncMock) as mock_execute:
            mock_execute.return_value = mock_result

            await processor.process("test-id", force=True)

            mock_execute.assert_called_once()
            call_kwargs = mock_execute.call_args.kwargs
            assert call_kwargs.get("force") is True

    @pytest.mark.asyncio
    async def test_force_default_is_false(self, mock_db_pool, mock_config):
        """Verify force defaults to False when not specified."""
        processor = DeepEnrichmentProcessor(mock_db_pool, mock_config)

        from apps.enrichment.deep_enrichment import DeepEnrichmentResult

        mock_result = DeepEnrichmentResult(
            success=True,
            poster_id="test-id",
            entities_enriched=0,
            cache_hits=0,
            cache_misses=0,
        )

        with patch.object(processor, "_execute", new_callable=AsyncMock) as mock_execute:
            mock_execute.return_value = mock_result

            await processor.process("test-id")

            call_kwargs = mock_execute.call_args.kwargs
            assert call_kwargs.get("force") is False


class TestRepositoryInitialization:
    """Tests for shared repository initialization."""

    def test_pre_enrichment_has_repositories(self, mock_db_pool, mock_config):
        """Verify PreEnrichmentProcessor has initialized repositories."""
        with patch("apps.enrichment.pre_enrichment.create_places_extractor", return_value=None):
            processor = PreEnrichmentProcessor(mock_db_pool, mock_config)

        assert processor.poster_repo is not None
        assert processor.event_repo is not None

    def test_deep_enrichment_has_repositories(self, mock_db_pool, mock_config):
        """Verify DeepEnrichmentProcessor has initialized repositories."""
        processor = DeepEnrichmentProcessor(mock_db_pool, mock_config)

        assert processor.poster_repo is not None
        assert processor.event_repo is not None

    def test_repositories_share_db_pool(self, mock_db_pool, mock_config):
        """Verify repositories use the same db_pool as processor."""
        processor = DeepEnrichmentProcessor(mock_db_pool, mock_config)

        assert processor.poster_repo.db_pool is mock_db_pool
        assert processor.event_repo.db_pool is mock_db_pool
