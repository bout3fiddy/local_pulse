"""
Tests for EnrichmentWorker lifecycle management.

Tests the database connection pool creation, connection testing,
shutdown behavior, and poster repository lazy initialization.
"""

from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, MagicMock, patch

import pytest


def create_mock_pool_with_connection(mock_conn: AsyncMock) -> MagicMock:
    """Create a mock pool that returns a connection via async context manager."""
    mock_pool = MagicMock()

    @asynccontextmanager
    async def mock_acquire():
        yield mock_conn

    mock_pool.acquire = mock_acquire
    mock_pool.close = AsyncMock()
    return mock_pool


class TestEnrichmentWorkerInitialize:
    """Tests for EnrichmentWorker.initialize() method."""

    @pytest.mark.asyncio
    async def test_initialize_creates_db_pool(self) -> None:
        """Verify initialize() calls asyncpg.create_pool with correct parameters."""
        from apps.enrichment.main import (
            DB_COMMAND_TIMEOUT_SECONDS,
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

        mock_conn = AsyncMock()
        mock_conn.fetchval = AsyncMock(return_value="PostgreSQL 15.0")
        mock_pool = create_mock_pool_with_connection(mock_conn)

        with patch(
            "apps.enrichment.main.asyncpg.create_pool", new_callable=AsyncMock
        ) as mock_create_pool:
            mock_create_pool.return_value = mock_pool
            worker = EnrichmentWorker(config=mock_config)

            # Act
            await worker.initialize()

            # Assert
            mock_create_pool.assert_called_once_with(
                mock_config.database_url,
                min_size=DB_POOL_MIN_SIZE,
                max_size=DB_POOL_MAX_SIZE,
                command_timeout=DB_COMMAND_TIMEOUT_SECONDS,
            )
            assert worker.db_pool is mock_pool

    @pytest.mark.asyncio
    async def test_initialize_tests_connection(self) -> None:
        """Verify initialize() runs a connection test query (SELECT version())."""
        from apps.enrichment.main import EnrichmentWorker

        # Arrange
        mock_config = MagicMock()
        mock_config.database_url = (
            "postgresql://test:test@localhost:5432/test"  # pragma: allowlist secret
        )
        mock_config.polling_interval = 10
        mock_config.batch_size = 5
        mock_config.storage_dir = "/tmp/storage"

        mock_conn = AsyncMock()
        mock_conn.fetchval = AsyncMock(return_value="PostgreSQL 15.0 on x86_64")
        mock_pool = create_mock_pool_with_connection(mock_conn)

        with patch(
            "apps.enrichment.main.asyncpg.create_pool", new_callable=AsyncMock
        ) as mock_create_pool:
            mock_create_pool.return_value = mock_pool
            worker = EnrichmentWorker(config=mock_config)

            # Act
            await worker.initialize()

            # Assert
            mock_conn.fetchval.assert_called_once_with("SELECT version()")


class TestEnrichmentWorkerShutdown:
    """Tests for EnrichmentWorker.shutdown() method."""

    @pytest.mark.asyncio
    async def test_shutdown_closes_pool(self) -> None:
        """Verify shutdown() calls pool.close() when pool exists."""
        from apps.enrichment.main import EnrichmentWorker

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

        # Act
        await worker.shutdown()

        # Assert
        mock_pool.close.assert_called_once()

    @pytest.mark.asyncio
    async def test_shutdown_resets_state(self) -> None:
        """Verify shutdown() clears the poster_repository reference."""
        from apps.enrichment.main import EnrichmentWorker
        from apps.enrichment.repositories.poster_repository import PosterRepository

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
        from apps.enrichment.main import EnrichmentWorker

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


class TestEnrichmentWorkerPosterRepository:
    """Tests for EnrichmentWorker.poster_repository property."""

    def test_poster_repository_lazy_init(self) -> None:
        """Verify poster_repository property creates repo on first access."""
        from apps.enrichment.main import EnrichmentWorker
        from apps.enrichment.repositories.poster_repository import PosterRepository

        # Arrange
        mock_config = MagicMock()
        mock_config.database_url = (
            "postgresql://test:test@localhost:5432/test"  # pragma: allowlist secret
        )
        mock_config.polling_interval = 10
        mock_config.batch_size = 5
        mock_config.storage_dir = "/tmp/storage"

        worker = EnrichmentWorker(config=mock_config)
        mock_pool = MagicMock()
        worker.db_pool = mock_pool
        assert worker._poster_repository is None

        # Act
        repo = worker.poster_repository

        # Assert
        assert isinstance(repo, PosterRepository)
        assert worker._poster_repository is repo

    def test_poster_repository_returns_same_instance(self) -> None:
        """Verify poster_repository property returns same instance on subsequent calls."""
        from apps.enrichment.main import EnrichmentWorker

        # Arrange
        mock_config = MagicMock()
        mock_config.database_url = (
            "postgresql://test:test@localhost:5432/test"  # pragma: allowlist secret
        )
        mock_config.polling_interval = 10
        mock_config.batch_size = 5
        mock_config.storage_dir = "/tmp/storage"

        worker = EnrichmentWorker(config=mock_config)
        mock_pool = MagicMock()
        worker.db_pool = mock_pool

        # Act
        repo1 = worker.poster_repository
        repo2 = worker.poster_repository

        # Assert
        assert repo1 is repo2

    def test_poster_repository_raises_when_not_initialized(self) -> None:
        """Verify poster_repository raises RuntimeError when worker not initialized."""
        from apps.enrichment.main import EnrichmentWorker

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
        from apps.enrichment.main import EnrichmentWorker
        from apps.enrichment.repositories.poster_repository import PosterRepository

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
        from apps.enrichment.main import EnrichmentWorker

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

    def test_init_sets_default_stats(self) -> None:
        """Verify __init__ initializes stats dictionary."""
        from apps.enrichment.main import EnrichmentWorker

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
        expected_stats = {
            "total_processed": 0,
            "successful": 0,
            "failed": 0,
            "total_processing_time": 0.0,
        }
        assert worker.stats == expected_stats

    def test_init_db_pool_is_none(self) -> None:
        """Verify __init__ sets db_pool to None before initialization."""
        from apps.enrichment.main import EnrichmentWorker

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
