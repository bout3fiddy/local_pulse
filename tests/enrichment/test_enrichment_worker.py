"""
Tests for EnrichmentWorker lifecycle management.

Tests the database connection pool creation, connection testing,
shutdown behavior, and poster repository lazy initialization.
"""

import asyncio

from unittest.mock import AsyncMock, MagicMock, patch

import pytest


class TestEnrichmentWorkerInitialize:
    """Tests for EnrichmentWorker.initialize() method."""

    @pytest.mark.asyncio
    async def test_initialize_creates_db_pool(self) -> None:
        """Verify initialize() configures DatabasePool with correct parameters."""
        from local_pulse.enrichment_worker.worker import (
            DB_COMMAND_TIMEOUT_SECONDS,
            DB_APPLICATION_NAME,
            DB_POOL_MAX_SIZE,
            DB_POOL_MIN_SIZE,
            EnrichmentWorker,
        )

        # Arrange
        mock_config = MagicMock()
        mock_config.database_url = (
            "postgresql://test:test@localhost:5432/test"  # pragma: allowlist secret
        )
        mock_config.polling_interval = 10
        mock_config.batch_size = 5
        mock_config.storage_dir = "/tmp/storage"

        mock_pool = MagicMock()
        mock_db_pool = MagicMock()
        mock_db_pool.initialize = AsyncMock()
        mock_db_pool.pool = mock_pool

        with patch("local_pulse.enrichment_worker.worker.DatabasePool", return_value=mock_db_pool) as mock_db_pool_cls:
            worker = EnrichmentWorker(config=mock_config)

            # Act
            await worker.initialize()

            # Assert
            mock_db_pool_cls.assert_called_once_with(
                database_url=mock_config.database_url,
                min_size=DB_POOL_MIN_SIZE,
                max_size=DB_POOL_MAX_SIZE,
                command_timeout=DB_COMMAND_TIMEOUT_SECONDS,
                application_name=DB_APPLICATION_NAME,
            )
            mock_db_pool.initialize.assert_called_once()
            assert worker.db_pool is mock_pool

    @pytest.mark.asyncio
    async def test_initialize_initializes_sentry(self) -> None:
        """Verify initialize() initializes Sentry for the worker."""
        from local_pulse.enrichment_worker.worker import EnrichmentWorker, QUEUE_WORKER_SERVICE_NAME

        # Arrange
        mock_config = MagicMock()
        mock_config.database_url = (
            "postgresql://test:test@localhost:5432/test"  # pragma: allowlist secret
        )
        mock_config.polling_interval = 10
        mock_config.batch_size = 5
        mock_config.storage_dir = "/tmp/storage"

        mock_pool = MagicMock()
        mock_db_pool = MagicMock()
        mock_db_pool.initialize = AsyncMock()
        mock_db_pool.pool = mock_pool

        with (
            patch("local_pulse.enrichment_worker.worker.DatabasePool", return_value=mock_db_pool),
            patch("local_pulse.enrichment_worker.worker._ensure_observability_initialized") as mock_obs,
        ):
            worker = EnrichmentWorker(config=mock_config)

            # Act
            await worker.initialize()

            # Assert
            mock_obs.assert_called_once_with(QUEUE_WORKER_SERVICE_NAME)

    @pytest.mark.asyncio
    async def test_initialize_sets_db_pool_manager(self) -> None:
        """Verify initialize() stores the DatabasePool manager instance."""
        from local_pulse.enrichment_worker.worker import EnrichmentWorker

        # Arrange
        mock_config = MagicMock()
        mock_config.database_url = (
            "postgresql://test:test@localhost:5432/test"  # pragma: allowlist secret
        )
        mock_config.polling_interval = 10
        mock_config.batch_size = 5
        mock_config.storage_dir = "/tmp/storage"

        mock_pool = MagicMock()
        mock_db_pool = MagicMock()
        mock_db_pool.initialize = AsyncMock()
        mock_db_pool.pool = mock_pool

        with patch("local_pulse.enrichment_worker.worker.DatabasePool", return_value=mock_db_pool):
            worker = EnrichmentWorker(config=mock_config)

            # Act
            await worker.initialize()

            # Assert
            assert worker._db_pool_manager is mock_db_pool


class TestEnrichmentWorkerShutdown:
    """Tests for EnrichmentWorker.shutdown() method."""

    @pytest.mark.asyncio
    async def test_shutdown_closes_pool_manager(self) -> None:
        """Verify shutdown() calls DatabasePool.close() when manager exists."""
        from local_pulse.enrichment_worker.worker import EnrichmentWorker

        # Arrange
        mock_config = MagicMock()
        mock_config.database_url = (
            "postgresql://test:test@localhost:5432/test"  # pragma: allowlist secret
        )
        mock_config.polling_interval = 10
        mock_config.batch_size = 5
        mock_config.storage_dir = "/tmp/storage"

        worker = EnrichmentWorker(config=mock_config)
        mock_db_pool = MagicMock()
        mock_db_pool.close = AsyncMock()
        worker._db_pool_manager = mock_db_pool

        # Act
        await worker.shutdown()

        # Assert
        mock_db_pool.close.assert_called_once()

    @pytest.mark.asyncio
    async def test_shutdown_resets_state(self) -> None:
        """Verify shutdown() clears the poster_repository reference."""
        from local_pulse.enrichment_worker.worker import EnrichmentWorker
        from local_pulse.pipeline.enrichment.repositories.poster_repository import PosterRepository

        # Arrange
        mock_config = MagicMock()
        mock_config.database_url = (
            "postgresql://test:test@localhost:5432/test"  # pragma: allowlist secret
        )
        mock_config.polling_interval = 10
        mock_config.batch_size = 5
        mock_config.storage_dir = "/tmp/storage"

        worker = EnrichmentWorker(config=mock_config)
        mock_pool = AsyncMock()
        worker.db_pool = mock_pool
        worker._poster_repository = MagicMock(spec=PosterRepository)

        # Act
        await worker.shutdown()

        # Assert
        assert worker._poster_repository is None

    @pytest.mark.asyncio
    async def test_shutdown_without_pool_does_not_error(self) -> None:
        """Verify shutdown() handles case when pool was never created."""
        from local_pulse.enrichment_worker.worker import EnrichmentWorker

        # Arrange
        mock_config = MagicMock()
        mock_config.database_url = (
            "postgresql://test:test@localhost:5432/test"  # pragma: allowlist secret
        )
        mock_config.polling_interval = 10
        mock_config.batch_size = 5
        mock_config.storage_dir = "/tmp/storage"

        worker = EnrichmentWorker(config=mock_config)
        assert worker.db_pool is None

        # Act & Assert - should not raise
        await worker.shutdown()


class TestEnrichmentWorkerSchemaLifecycle:
    @pytest.mark.asyncio
    async def test_run_startup_migrations_delegates_to_shared_runner(self) -> None:
        from local_pulse.enrichment_worker.worker import EnrichmentWorker, QUEUE_WORKER_SERVICE_NAME

        mock_config = MagicMock()
        mock_config.database_url = "postgresql://test:test@localhost:5432/test"  # pragma: allowlist secret
        mock_config.polling_interval = 10
        mock_config.batch_size = 5
        mock_config.storage_dir = "/tmp/storage"

        worker = EnrichmentWorker(config=mock_config)
        worker.db_pool = MagicMock()

        with patch(
            "local_pulse.enrichment_worker.worker.run_startup_migrations",
            new=AsyncMock(return_value=("0001.sql",)),
        ) as mock_run:
            result = await worker.run_startup_migrations()

        assert result == ("0001.sql",)
        mock_run.assert_awaited_once_with(worker.db_pool, applied_by=QUEUE_WORKER_SERVICE_NAME)

    @pytest.mark.asyncio
    async def test_verify_schema_current_delegates_to_shared_verifier(self) -> None:
        from local_pulse.enrichment_worker.worker import EnrichmentWorker

        mock_config = MagicMock()
        mock_config.database_url = "postgresql://test:test@localhost:5432/test"  # pragma: allowlist secret
        mock_config.polling_interval = 10
        mock_config.batch_size = 5
        mock_config.storage_dir = "/tmp/storage"

        worker = EnrichmentWorker(config=mock_config)
        worker.db_pool = MagicMock()

        with patch(
            "local_pulse.enrichment_worker.worker.verify_schema_current",
            new=AsyncMock(),
        ) as mock_verify:
            await worker.verify_schema_current(service_name="queue-worker")

        mock_verify.assert_awaited_once_with(worker.db_pool, service_name="queue-worker")


class TestEnrichmentWorkerWorkflowRuntime:
    @pytest.mark.asyncio
    async def test_start_workflow_runtime_initializes_and_starts_worker_task(self) -> None:
        from local_pulse.enrichment_worker.worker import EnrichmentWorker

        mock_config = MagicMock()
        mock_config.database_url = "postgresql://test:test@localhost:5432/test"  # pragma: allowlist secret
        mock_config.polling_interval = 10
        mock_config.batch_size = 5
        mock_config.storage_dir = "/tmp/storage"

        worker = EnrichmentWorker(config=mock_config)
        worker.db_pool = MagicMock()

        runtime = MagicMock()
        runtime.initialize = AsyncMock()
        runtime.start_worker = AsyncMock()

        task = MagicMock()

        def _capture_task(coro):
            coro.close()
            return task

        with patch(
            "local_pulse.enrichment_worker.worker.asyncio.create_task",
            side_effect=_capture_task,
        ) as mock_create_task:
            await worker.start_workflow_runtime(runtime)

        runtime.initialize.assert_awaited_once()
        mock_create_task.assert_called_once()
        assert worker._workflow_runtime is runtime
        assert worker._workflow_runtime_task is task

    @pytest.mark.asyncio
    async def test_start_workflow_runtime_raises_when_not_initialized(self) -> None:
        from local_pulse.enrichment_worker.worker import EnrichmentWorker

        mock_config = MagicMock()
        mock_config.database_url = "postgresql://test:test@localhost:5432/test"  # pragma: allowlist secret
        mock_config.polling_interval = 10
        mock_config.batch_size = 5
        mock_config.storage_dir = "/tmp/storage"

        worker = EnrichmentWorker(config=mock_config)

        with pytest.raises(RuntimeError, match="Worker not initialized"):
            await worker.start_workflow_runtime(MagicMock())

    @pytest.mark.asyncio
    async def test_shutdown_stops_workflow_runtime_before_closing_pool(self) -> None:
        from local_pulse.enrichment_worker.worker import EnrichmentWorker

        class PoolManagerStub:
            def __init__(self) -> None:
                self.closed = False

            async def close(self) -> None:
                self.closed = True

        class RuntimeStub:
            def __init__(self) -> None:
                self.stop_calls = 0
                self.closed = False

            def stop_worker(self) -> None:
                self.stop_calls += 1

            async def close(self) -> None:
                self.closed = True

        mock_config = MagicMock()
        mock_config.database_url = "postgresql://test:test@localhost:5432/test"  # pragma: allowlist secret
        mock_config.polling_interval = 10
        mock_config.batch_size = 5
        mock_config.storage_dir = "/tmp/storage"

        worker = EnrichmentWorker(config=mock_config)
        pool_manager = PoolManagerStub()
        worker._db_pool_manager = pool_manager

        runtime = RuntimeStub()
        worker._workflow_runtime = runtime

        task = asyncio.get_running_loop().create_future()
        task.set_result(None)
        worker._workflow_runtime_task = task

        await worker.shutdown()

        assert runtime.stop_calls == 1
        assert runtime.closed is True
        assert pool_manager.closed is True
        assert worker._workflow_runtime is None
        assert worker._workflow_runtime_task is None


class TestEnrichmentWorkerPosterRepository:
    """Tests for EnrichmentWorker.poster_repository property."""

    def test_poster_repository_lazy_init(self) -> None:
        """Verify poster_repository property creates repo on first access."""
        from local_pulse.enrichment_worker.worker import EnrichmentWorker
        from local_pulse.pipeline.enrichment.repositories.poster_repository import PosterRepository

        # Arrange
        mock_config = MagicMock()
        mock_config.database_url = (
            "postgresql://test:test@localhost:5432/test"  # pragma: allowlist secret
        )
        mock_config.polling_interval = 10
        mock_config.batch_size = 5
        mock_config.storage_dir = "/tmp/storage"

        worker = EnrichmentWorker(config=mock_config)
        mock_pool = object()
        worker.db_pool = mock_pool
        assert worker._poster_repository is None

        # Act
        repo = worker.poster_repository

        # Assert
        assert isinstance(repo, PosterRepository)
        assert worker._poster_repository is repo

    def test_poster_repository_returns_same_instance(self) -> None:
        """Verify poster_repository property returns same instance on subsequent calls."""
        from local_pulse.enrichment_worker.worker import EnrichmentWorker

        # Arrange
        mock_config = MagicMock()
        mock_config.database_url = (
            "postgresql://test:test@localhost:5432/test"  # pragma: allowlist secret
        )
        mock_config.polling_interval = 10
        mock_config.batch_size = 5
        mock_config.storage_dir = "/tmp/storage"

        worker = EnrichmentWorker(config=mock_config)
        mock_pool = object()
        worker.db_pool = mock_pool

        # Act
        repo1 = worker.poster_repository
        repo2 = worker.poster_repository

        # Assert
        assert repo1 is repo2

    def test_poster_repository_raises_when_not_initialized(self) -> None:
        """Verify poster_repository raises RuntimeError when worker not initialized."""
        from local_pulse.enrichment_worker.worker import EnrichmentWorker

        # Arrange
        mock_config = MagicMock()
        mock_config.database_url = (
            "postgresql://test:test@localhost:5432/test"  # pragma: allowlist secret
        )
        mock_config.polling_interval = 10
        mock_config.batch_size = 5
        mock_config.storage_dir = "/tmp/storage"

        worker = EnrichmentWorker(config=mock_config)
        assert worker.db_pool is None

        # Act & Assert
        with pytest.raises(RuntimeError, match="Worker not initialized"):
            _ = worker.poster_repository

    def test_poster_repository_uses_injected_repository(self) -> None:
        """Verify worker uses injected PosterRepository when provided."""
        from local_pulse.enrichment_worker.worker import EnrichmentWorker
        from local_pulse.pipeline.enrichment.repositories.poster_repository import PosterRepository

        # Arrange
        mock_config = MagicMock()
        mock_config.database_url = (
            "postgresql://test:test@localhost:5432/test"  # pragma: allowlist secret
        )
        mock_config.polling_interval = 10
        mock_config.batch_size = 5
        mock_config.storage_dir = "/tmp/storage"

        mock_repo = MagicMock(spec=PosterRepository)
        worker = EnrichmentWorker(config=mock_config, poster_repository=mock_repo)
        mock_pool = MagicMock()
        worker.db_pool = mock_pool

        # Act
        repo = worker.poster_repository

        # Assert
        assert repo is mock_repo


class TestEnrichmentWorkerInit:
    """Tests for EnrichmentWorker.__init__() method."""

    def test_init_sets_config(self) -> None:
        """Verify __init__ stores the provided config."""
        from local_pulse.enrichment_worker.worker import EnrichmentWorker

        # Arrange
        mock_config = MagicMock()
        mock_config.database_url = (
            "postgresql://test:test@localhost:5432/test"  # pragma: allowlist secret
        )
        mock_config.polling_interval = 10
        mock_config.batch_size = 5
        mock_config.storage_dir = "/tmp/storage"

        # Act
        worker = EnrichmentWorker(config=mock_config)

        # Assert
        assert worker.config is mock_config

    def test_init_sets_default_state(self) -> None:
        """Verify __init__ initializes worker state correctly."""
        from local_pulse.enrichment_worker.worker import EnrichmentWorker

        # Arrange
        mock_config = MagicMock()
        mock_config.database_url = (
            "postgresql://test:test@localhost:5432/test"  # pragma: allowlist secret
        )
        mock_config.polling_interval = 10
        mock_config.batch_size = 5
        mock_config.storage_dir = "/tmp/storage"

        # Act
        worker = EnrichmentWorker(config=mock_config)

        # Assert
        assert worker.db_pool is None
        assert worker._db_pool_manager is None
        assert worker._poster_repository is None
        assert worker._workflow_runtime is None
        assert worker._workflow_runtime_task is None

    def test_init_db_pool_is_none(self) -> None:
        """Verify __init__ sets db_pool to None before initialization."""
        from local_pulse.enrichment_worker.worker import EnrichmentWorker

        # Arrange
        mock_config = MagicMock()
        mock_config.database_url = (
            "postgresql://test:test@localhost:5432/test"  # pragma: allowlist secret
        )
        mock_config.polling_interval = 10
        mock_config.batch_size = 5
        mock_config.storage_dir = "/tmp/storage"

        # Act
        worker = EnrichmentWorker(config=mock_config)

        # Assert
        assert worker.db_pool is None
