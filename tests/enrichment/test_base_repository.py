"""
Tests for BaseRepository.

These tests verify the core database operation helpers work correctly
and properly handle connection acquisition and transactions.
"""

from unittest.mock import AsyncMock, MagicMock

import pytest

from local_pulse.pipeline.enrichment.repositories.base_repository import BaseRepository, StatusUpdater


class TestBaseRepository:
    """Tests for BaseRepository helper methods."""

    @pytest.fixture
    def mock_pool(self) -> MagicMock:
        """Create a mock database pool with connection context manager."""
        pool = MagicMock()
        conn = AsyncMock()

        # Setup context manager for pool.acquire()
        acquire_cm = AsyncMock()
        acquire_cm.__aenter__.return_value = conn
        acquire_cm.__aexit__.return_value = None
        pool.acquire.return_value = acquire_cm

        return pool

    @pytest.fixture
    def repository(self, mock_pool: MagicMock) -> BaseRepository:
        """Create a BaseRepository instance with mock pool."""
        return BaseRepository(mock_pool)

    @pytest.mark.asyncio
    async def test_execute_acquires_connection_and_runs_query(
        self, repository: BaseRepository, mock_pool: MagicMock
    ) -> None:
        """Execute should acquire connection and run query with parameters."""
        # Arrange
        query = "UPDATE posters SET status = $1 WHERE poster_id = $2"
        conn = mock_pool.acquire.return_value.__aenter__.return_value
        conn.execute.return_value = "UPDATE 1"

        # Act
        result = await repository.execute(query, "enriched", "test-id")

        # Assert
        mock_pool.acquire.assert_called_once()
        conn.execute.assert_awaited_once_with(query, "enriched", "test-id")
        assert result == "UPDATE 1"

    @pytest.mark.asyncio
    async def test_fetch_one_returns_single_row(
        self, repository: BaseRepository, mock_pool: MagicMock
    ) -> None:
        """Fetch_one should return a single row from the query."""
        # Arrange
        query = "SELECT * FROM posters WHERE poster_id = $1"
        mock_row = {"poster_id": "test-id", "status": "pending"}
        conn = mock_pool.acquire.return_value.__aenter__.return_value
        conn.fetchrow.return_value = mock_row

        # Act
        result = await repository.fetch_one(query, "test-id")

        # Assert
        mock_pool.acquire.assert_called_once()
        conn.fetchrow.assert_awaited_once_with(query, "test-id")
        assert result == mock_row

    @pytest.mark.asyncio
    async def test_fetch_one_returns_none_when_no_row(
        self, repository: BaseRepository, mock_pool: MagicMock
    ) -> None:
        """Fetch_one should return None when no row matches."""
        # Arrange
        query = "SELECT * FROM posters WHERE poster_id = $1"
        conn = mock_pool.acquire.return_value.__aenter__.return_value
        conn.fetchrow.return_value = None

        # Act
        result = await repository.fetch_one(query, "nonexistent-id")

        # Assert
        assert result is None

    @pytest.mark.asyncio
    async def test_fetch_all_returns_list_of_rows(
        self, repository: BaseRepository, mock_pool: MagicMock
    ) -> None:
        """Fetch_all should return all matching rows."""
        # Arrange
        query = "SELECT * FROM posters WHERE status = $1 LIMIT 10"
        mock_rows = [
            {"poster_id": "id-1", "status": "pending"},
            {"poster_id": "id-2", "status": "pending"},
        ]
        conn = mock_pool.acquire.return_value.__aenter__.return_value
        conn.fetch.return_value = mock_rows

        # Act
        result = await repository.fetch_all(query, "pending")

        # Assert
        mock_pool.acquire.assert_called_once()
        conn.fetch.assert_awaited_once_with(query, "pending")
        assert result == mock_rows
        assert len(result) == 2

    @pytest.mark.asyncio
    async def test_fetch_value_returns_single_value(
        self, repository: BaseRepository, mock_pool: MagicMock
    ) -> None:
        """Fetch_value should return a single scalar value."""
        # Arrange
        query = "SELECT COUNT(*) FROM posters WHERE status = $1"
        conn = mock_pool.acquire.return_value.__aenter__.return_value
        conn.fetchval.return_value = 42

        # Act
        result = await repository.fetch_value(query, "enriched")

        # Assert
        mock_pool.acquire.assert_called_once()
        conn.fetchval.assert_awaited_once_with(query, "enriched")
        assert result == 42

    def test_transaction_method_exists(self, repository: BaseRepository) -> None:
        """Transaction method should exist and be an async context manager generator."""
        # The transaction method exists and is a generator (asynccontextmanager)
        import inspect

        assert hasattr(repository, "transaction")
        # asynccontextmanager wraps the function
        assert callable(repository.transaction)

    @pytest.mark.asyncio
    async def test_transaction_requires_db_pool(self) -> None:
        """Transaction should use the db_pool's acquire method."""
        import inspect

        source = inspect.getsource(BaseRepository.transaction)
        assert "self.db_pool.acquire()" in source
        assert "conn.transaction()" in source
        assert "yield conn" in source

    def test_connection_method_exists(self, repository: BaseRepository) -> None:
        """Connection method should exist for raw connection access."""
        assert hasattr(repository, "connection")
        assert callable(repository.connection)

    @pytest.mark.asyncio
    async def test_connection_yields_raw_connection(
        self, repository: BaseRepository, mock_pool: MagicMock
    ) -> None:
        """Connection should yield a raw database connection."""
        conn = mock_pool.acquire.return_value.__aenter__.return_value

        async with repository.connection() as yielded_conn:
            assert yielded_conn is conn

        mock_pool.acquire.assert_called_once()


class TestRepositoryIntegration:
    """Integration tests verifying inheritance works correctly."""

    @pytest.fixture
    def mock_pool(self) -> MagicMock:
        """Create a mock database pool."""
        pool = MagicMock()
        conn = AsyncMock()

        acquire_cm = AsyncMock()
        acquire_cm.__aenter__.return_value = conn
        acquire_cm.__aexit__.return_value = None
        pool.acquire.return_value = acquire_cm

        return pool

    @pytest.mark.asyncio
    async def test_poster_repository_uses_base_methods(
        self, mock_pool: MagicMock
    ) -> None:
        """PosterRepository should use BaseRepository methods."""
        from local_pulse.pipeline.enrichment.repositories.poster_repository import PosterRepository

        # Arrange
        repo = PosterRepository(mock_pool)
        conn = mock_pool.acquire.return_value.__aenter__.return_value
        conn.fetchrow.return_value = {
            "poster_id": "test-id",
            "file_path": "/path/to/file",
            "website_url": None,
            "status": "pending",
            "user_provided_urls": [],
            "location_hint": None,
            "extra_context": None,
            "ticketing_url": None,
            "region": None,
        }

        # Act
        result = await repo.load_metadata("test-id")

        # Assert - uses fetch_one from BaseRepository
        assert result is not None
        assert result["poster_id"] == "test-id"
        conn.fetchrow.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_copywriter_repository_uses_base_methods(
        self, mock_pool: MagicMock
    ) -> None:
        """CopywriterRepository should use BaseRepository methods."""
        from local_pulse.pipeline.enrichment.repositories.copywriter_repository import CopywriterRepository

        # Arrange
        repo = CopywriterRepository(mock_pool)
        conn = mock_pool.acquire.return_value.__aenter__.return_value
        conn.execute.return_value = "UPDATE 1"

        # Act
        await repo.store_output("test-id", "# Event Copy")

        # Assert - uses execute from BaseRepository
        conn.execute.assert_awaited_once()
        call_args = conn.execute.call_args
        assert "UPDATE posters" in call_args[0][0]
        assert "compiled_pulse_script" in call_args[0][0]


class TestStatusUpdater:
    """Tests for StatusUpdater draft status side effects."""

    @pytest.fixture
    def mock_pool(self) -> MagicMock:
        """Create a mock database pool with connection context manager."""
        pool = MagicMock()
        conn = AsyncMock()

        acquire_cm = AsyncMock()
        acquire_cm.__aenter__.return_value = conn
        acquire_cm.__aexit__.return_value = None
        pool.acquire.return_value = acquire_cm

        return pool

    @pytest.mark.asyncio
    async def test_update_poster_status_updates_draft_when_enriched(
        self, mock_pool: MagicMock
    ) -> None:
        """Enriched posters should mark draft status as ready."""
        conn = mock_pool.acquire.return_value.__aenter__.return_value
        updater = StatusUpdater(mock_pool)

        await updater.update_poster_status("poster-123", "enriched")

        assert conn.execute.await_count == 2
        poster_call = conn.execute.call_args_list[0]
        draft_call = conn.execute.call_args_list[1]
        assert "UPDATE posters" in poster_call.args[0]
        assert "UPDATE poster_drafts" in draft_call.args[0]
        assert draft_call.args[1] == "ready"
        assert draft_call.args[2] == "poster-123"

    @pytest.mark.asyncio
    async def test_update_poster_status_skips_draft_for_pending(
        self, mock_pool: MagicMock
    ) -> None:
        """Pending statuses should not change draft status."""
        conn = mock_pool.acquire.return_value.__aenter__.return_value
        updater = StatusUpdater(mock_pool)

        await updater.update_poster_status("poster-123", "pending_enrichment")

        assert conn.execute.await_count == 1
