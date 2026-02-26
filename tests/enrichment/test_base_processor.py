"""
Unit Tests for BaseEnrichmentProcessor Template Method Pattern

Purpose:
    Tests the BaseEnrichmentProcessor abstract base class that provides
    common initialization, process flow, and cleanup for all enrichment stages.

Test Coverage:
    - Template method pattern (process() delegates to _execute())
    - Common initialization (db_pool, config, repositories)
    - Error handling and result creation
    - Cost flushing integration
    - Processing time tracking
    - Abstract method enforcement

Design:
    Uses a concrete MockProcessor implementation to test the abstract base class.
    Tests focus on the template method behavior, not stage-specific logic.
"""

import time
from dataclasses import dataclass
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from local_pulse.pipeline.enrichment.config import WorkerConfig
from local_pulse.pipeline.enrichment.core.base_processor import (
    BaseEnrichmentProcessor,
    CostMetricsFlushRequest,
    EnrichmentResult,
    EventRepositoryProtocol,
    PosterRepositoryProtocol,
)


@dataclass
class MockResult(EnrichmentResult):
    """Mock result for testing."""

    custom_field: str = ""


class MockProcessor(BaseEnrichmentProcessor[MockResult]):
    """
    Concrete implementation of BaseEnrichmentProcessor for testing.

    Allows injection of mock behavior to test the base class template method.
    """

    def __init__(
        self,
        db_pool,
        config,
        execute_result=None,
        execute_error=None,
        *,
        poster_repo=None,
        event_repo=None,
    ):
        """
        Initialize mock processor.

        @param execute_result: Result to return from _execute
        @param execute_error: Exception to raise from _execute
        @param poster_repo: Injected poster repository (DIP) - defaults to mock
        @param event_repo: Injected event repository (DIP) - defaults to mock
        """
        # DIP: Create mock repositories if not provided (for tests only)
        if poster_repo is None:
            poster_repo = MagicMock()
            poster_repo.update_status = AsyncMock()
            poster_repo.mark_rejected = AsyncMock()
            poster_repo.load_metadata = AsyncMock(return_value=None)
            poster_repo.flush_cost_metrics = AsyncMock()
        if event_repo is None:
            event_repo = MagicMock()
            event_repo.store_events = AsyncMock(return_value=0)

        super().__init__(db_pool, config, poster_repo=poster_repo, event_repo=event_repo)
        self._execute_result = execute_result
        self._execute_error = execute_error
        self._execute_called = False
        self._execute_args = None

    @property
    def stage_name(self) -> str:
        return "mock_stage"

    def _get_final_status(self) -> str:
        return "mock_completed"

    def _create_error_result(
        self,
        poster_id: str,
        error: str,
        processing_time: float,
    ) -> MockResult:
        return MockResult(
            success=False,
            poster_id=poster_id,
            error=error,
            processing_time=processing_time,
        )

    async def _execute(
        self,
        poster_id: str,
        run_id: str,
        *,
        force: bool = False,
    ) -> MockResult:
        self._execute_called = True
        self._execute_args = {"poster_id": poster_id, "run_id": run_id, "force": force}

        if self._execute_error:
            raise self._execute_error

        if self._execute_result:
            return self._execute_result

        return MockResult(
            success=True,
            poster_id=poster_id,
            custom_field="executed",
        )


@pytest.fixture
def mock_db_pool():
    """Mock database connection pool."""
    pool = MagicMock()

    conn = MagicMock()
    conn.fetchrow = AsyncMock()
    conn.fetch = AsyncMock()
    conn.execute = AsyncMock()

    class AcquireContextManager:
        async def __aenter__(self):
            return conn

        async def __aexit__(self, exc_type, exc_val, exc_tb):
            return None

    pool.acquire.return_value = AcquireContextManager()
    pool._mock_conn = conn

    return pool


@pytest.fixture
def mock_config():
    """Mock worker configuration."""
    config = MagicMock(spec=WorkerConfig)
    config.openrouter_api_key = "test_api_key"
    config.multimodal_model = "test_model"
    config.text_model = "test_text_model"
    return config


class TestBaseProcessorInitialization:
    """Test base processor initialization."""

    def test_initializes_with_db_pool_and_config(self, mock_db_pool, mock_config):
        """Base processor stores db_pool and config."""
        processor = MockProcessor(mock_db_pool, mock_config)

        assert processor.db_pool is mock_db_pool
        assert processor.config is mock_config

    def test_initializes_repositories(self, mock_db_pool, mock_config):
        """Base processor initializes PosterRepository and EventRepository."""
        processor = MockProcessor(mock_db_pool, mock_config)

        assert processor.poster_repo is not None
        assert processor.event_repo is not None


class TestTemplateMethodPattern:
    """Test the template method pattern implementation."""

    @pytest.mark.asyncio
    async def test_process_calls_execute(self, mock_db_pool, mock_config):
        """process() delegates to _execute() with run_id."""
        processor = MockProcessor(mock_db_pool, mock_config)

        with patch.object(processor.poster_repo, "flush_cost_metrics", new_callable=AsyncMock):
            result = await processor.process("test-poster-id")

        assert processor._execute_called
        assert processor._execute_args["poster_id"] == "test-poster-id"
        assert processor._execute_args["run_id"] is not None  # Generated run_id
        assert processor._execute_args["force"] is False

    @pytest.mark.asyncio
    async def test_process_passes_force_flag(self, mock_db_pool, mock_config):
        """process() passes force flag to _execute()."""
        processor = MockProcessor(mock_db_pool, mock_config)

        with patch.object(processor.poster_repo, "flush_cost_metrics", new_callable=AsyncMock):
            await processor.process("test-poster-id", force=True)

        assert processor._execute_args["force"] is True

    @pytest.mark.asyncio
    async def test_process_updates_status_on_success(self, mock_db_pool, mock_config):
        """process() updates poster status using _get_final_status when successful."""
        processor = MockProcessor(mock_db_pool, mock_config)

        with patch.object(processor.poster_repo, "flush_cost_metrics", new_callable=AsyncMock):
            await processor.process("test-poster-id")

        assert processor.poster_repo.update_status.called
        assert processor.poster_repo.update_status.call_args[0] == (
            "test-poster-id",
            "mock_completed",
        )

    @pytest.mark.asyncio
    async def test_process_returns_execute_result(self, mock_db_pool, mock_config):
        """process() returns the result from _execute()."""
        expected_result = MockResult(
            success=True,
            poster_id="test-poster-id",
            custom_field="custom_value",
        )
        processor = MockProcessor(mock_db_pool, mock_config, execute_result=expected_result)

        with patch.object(processor.poster_repo, "flush_cost_metrics", new_callable=AsyncMock):
            result = await processor.process("test-poster-id")

        assert result.success is True
        assert result.custom_field == "custom_value"


class TestProcessingTimeTracking:
    """Test processing time tracking."""

    @pytest.mark.asyncio
    async def test_process_sets_processing_time(self, mock_db_pool, mock_config):
        """process() sets processing_time on the result."""
        processor = MockProcessor(mock_db_pool, mock_config)

        with patch.object(processor.poster_repo, "flush_cost_metrics", new_callable=AsyncMock):
            result = await processor.process("test-poster-id")

        assert result.processing_time > 0

    @pytest.mark.asyncio
    async def test_process_measures_actual_execution_time(self, mock_db_pool, mock_config):
        """process() accurately measures execution time."""
        sleep_duration = 0.05

        class SlowProcessor(MockProcessor):
            async def _execute(self, poster_id, run_id, *, force=False):
                await AsyncMock(side_effect=lambda: time.sleep(sleep_duration))()
                return MockResult(success=True, poster_id=poster_id)

        processor = SlowProcessor(mock_db_pool, mock_config)

        with patch.object(processor.poster_repo, "flush_cost_metrics", new_callable=AsyncMock):
            result = await processor.process("test-poster-id")

        # Processing time should be at least the sleep duration
        assert result.processing_time >= sleep_duration


class TestErrorHandling:
    """Test error handling in the template method."""

    @pytest.mark.asyncio
    async def test_process_catches_execute_exception(self, mock_db_pool, mock_config):
        """process() catches exceptions from _execute() and returns error result."""
        error = ValueError("Test error")
        processor = MockProcessor(mock_db_pool, mock_config, execute_error=error)

        result = await processor.process("test-poster-id")

        assert result.success is False
        assert "Test error" in result.error

    @pytest.mark.asyncio
    async def test_error_result_includes_processing_time(self, mock_db_pool, mock_config):
        """Error result includes processing time elapsed before failure."""
        error = ValueError("Test error")
        processor = MockProcessor(mock_db_pool, mock_config, execute_error=error)

        result = await processor.process("test-poster-id")

        assert result.processing_time >= 0

    @pytest.mark.asyncio
    async def test_error_result_created_via_factory(self, mock_db_pool, mock_config):
        """Error result is created via _create_error_result()."""
        error = ValueError("Test error")
        processor = MockProcessor(mock_db_pool, mock_config, execute_error=error)

        result = await processor.process("test-poster-id")

        # MockResult is the type returned by _create_error_result
        assert isinstance(result, MockResult)


class TestCostFlushing:
    """Test cost metric flushing integration."""

    @pytest.mark.asyncio
    async def test_process_flushes_cost_metrics_on_success(self, mock_db_pool, mock_config):
        """process() calls flush_cost_metrics on successful completion."""
        processor = MockProcessor(mock_db_pool, mock_config)

        with patch.object(
            processor.poster_repo, "flush_cost_metrics", new_callable=AsyncMock
        ) as mock_flush:
            await processor.process("test-poster-id")

            mock_flush.assert_called_once()
            call_args = mock_flush.call_args
            request = call_args.args[0]
            assert isinstance(request, CostMetricsFlushRequest)
            assert request.poster_id == "test-poster-id"
            assert request.stage == "mock_stage"

    @pytest.mark.asyncio
    async def test_process_does_not_flush_on_failure(self, mock_db_pool, mock_config):
        """process() does not flush cost metrics when _execute() fails."""
        error = ValueError("Test error")
        processor = MockProcessor(mock_db_pool, mock_config, execute_error=error)

        with patch.object(
            processor.poster_repo, "flush_cost_metrics", new_callable=AsyncMock
        ) as mock_flush:
            await processor.process("test-poster-id")

            mock_flush.assert_not_called()

    @pytest.mark.asyncio
    async def test_process_does_not_flush_on_unsuccessful_result(self, mock_db_pool, mock_config):
        """process() does not flush cost metrics when result.success is False."""
        failed_result = MockResult(
            success=False,
            poster_id="test-poster-id",
            error="Validation failed",
        )
        processor = MockProcessor(mock_db_pool, mock_config, execute_result=failed_result)

        with patch.object(
            processor.poster_repo, "flush_cost_metrics", new_callable=AsyncMock
        ) as mock_flush:
            await processor.process("test-poster-id")

            mock_flush.assert_not_called()


class TestAbstractMethods:
    """Test that abstract methods are enforced."""

    def test_cannot_instantiate_base_class(self, mock_db_pool, mock_config):
        """Cannot instantiate BaseEnrichmentProcessor directly."""
        mock_poster_repo = MagicMock()
        mock_event_repo = MagicMock()
        with pytest.raises(TypeError):
            BaseEnrichmentProcessor(
                mock_db_pool,
                mock_config,
                poster_repo=mock_poster_repo,
                event_repo=mock_event_repo,
            )

    def test_stage_name_is_abstract(self, mock_db_pool, mock_config):
        """stage_name property must be implemented."""
        mock_poster_repo = MagicMock()
        mock_event_repo = MagicMock()

        class IncompleteProcessor(BaseEnrichmentProcessor[MockResult]):
            def _get_final_status(self):
                return "status"

            def _create_error_result(self, poster_id, error, processing_time):
                return MockResult(success=False, poster_id=poster_id, error=error)

            async def _execute(self, poster_id, run_id, *, force=False):
                return MockResult(success=True, poster_id=poster_id)

        with pytest.raises(TypeError):
            IncompleteProcessor(
                mock_db_pool,
                mock_config,
                poster_repo=mock_poster_repo,
                event_repo=mock_event_repo,
            )


class TestEnrichmentResultDataclass:
    """Test EnrichmentResult base dataclass."""

    def test_creates_success_result(self):
        """Can create successful result."""
        result = EnrichmentResult(
            success=True,
            poster_id="test-id",
            processing_time=1.5,
        )

        assert result.success is True
        assert result.poster_id == "test-id"
        assert result.processing_time == 1.5
        assert result.error is None

    def test_creates_error_result(self):
        """Can create error result."""
        result = EnrichmentResult(
            success=False,
            poster_id="test-id",
            error="Something went wrong",
        )

        assert result.success is False
        assert result.error == "Something went wrong"

    def test_defaults_processing_time_to_zero(self):
        """processing_time defaults to 0."""
        result = EnrichmentResult(
            success=True,
            poster_id="test-id",
        )

        assert result.processing_time == 0.0


class TestDependencyInjection:
    """Test Dependency Inversion Principle (DIP) - repository injection."""

    def test_uses_default_repositories_when_not_injected(self, mock_db_pool, mock_config):
        """Creates default repositories when none are injected (backward compatibility)."""
        processor = MockProcessor(mock_db_pool, mock_config)

        # Should have repositories (default implementations)
        assert processor.poster_repo is not None
        assert processor.event_repo is not None

    def test_accepts_injected_poster_repository(self, mock_db_pool, mock_config):
        """Uses injected PosterRepository when provided (DIP)."""
        mock_poster_repo = MagicMock(spec=PosterRepositoryProtocol)

        processor = MockProcessor(mock_db_pool, mock_config, poster_repo=mock_poster_repo)

        assert processor.poster_repo is mock_poster_repo

    def test_accepts_injected_event_repository(self, mock_db_pool, mock_config):
        """Uses injected EventRepository when provided (DIP)."""
        mock_event_repo = MagicMock(spec=EventRepositoryProtocol)

        processor = MockProcessor(mock_db_pool, mock_config, event_repo=mock_event_repo)

        assert processor.event_repo is mock_event_repo

    def test_accepts_both_injected_repositories(self, mock_db_pool, mock_config):
        """Uses both injected repositories when provided (DIP)."""
        mock_poster_repo = MagicMock(spec=PosterRepositoryProtocol)
        mock_event_repo = MagicMock(spec=EventRepositoryProtocol)

        processor = MockProcessor(
            mock_db_pool,
            mock_config,
            poster_repo=mock_poster_repo,
            event_repo=mock_event_repo,
        )

        assert processor.poster_repo is mock_poster_repo
        assert processor.event_repo is mock_event_repo

    @pytest.mark.asyncio
    async def test_process_uses_injected_poster_repo_for_cost_flushing(
        self, mock_db_pool, mock_config
    ):
        """process() uses the injected poster_repo for cost flushing."""
        mock_poster_repo = MagicMock(spec=PosterRepositoryProtocol)
        mock_poster_repo.flush_cost_metrics = AsyncMock()

        processor = MockProcessor(mock_db_pool, mock_config, poster_repo=mock_poster_repo)

        await processor.process("test-poster-id")

        # Verify the injected repository was used
        mock_poster_repo.flush_cost_metrics.assert_called_once()
        call_args = mock_poster_repo.flush_cost_metrics.call_args
        request = call_args.args[0]
        assert isinstance(request, CostMetricsFlushRequest)
        assert request.poster_id == "test-poster-id"
