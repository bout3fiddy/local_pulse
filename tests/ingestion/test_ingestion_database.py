"""
Tests for ingestion database pool management.

Tests the database connection lifecycle for the ingestion service:
- get_database_pool: singleton pool creation and retrieval
- close_database_pool: proper pool cleanup
"""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest


@pytest.fixture(autouse=True)
def reset_global_pool():
    """Reset the global _db_pool before each test."""
    import local_pulse.ingestion.core.database as db_module

    db_module._db_pool = None
    yield
    db_module._db_pool = None


@pytest.mark.asyncio
async def test_get_database_pool_creates_pool():
    """Test that get_database_pool creates a new pool on first call."""
    mock_pool = MagicMock()
    mock_db_pool_instance = AsyncMock()
    mock_db_pool_instance.pool = mock_pool
    mock_db_pool_instance.initialize = AsyncMock()

    with patch(
        "local_pulse.ingestion.core.database.DatabasePool", return_value=mock_db_pool_instance
    ) as mock_db_pool_class:
        from local_pulse.ingestion.core.database import get_database_pool

        pool = await get_database_pool()

        # Verify DatabasePool was instantiated with correct application_name
        mock_db_pool_class.assert_called_once_with(application_name="local_pulse_ingestion")
        # Verify initialize was called
        mock_db_pool_instance.initialize.assert_called_once()
        # Verify we get the pool back
        assert pool == mock_pool


@pytest.mark.asyncio
async def test_get_database_pool_returns_existing():
    """Test that get_database_pool returns the same pool on subsequent calls."""

    mock_pool = MagicMock()
    mock_db_pool_instance = AsyncMock()
    mock_db_pool_instance.pool = mock_pool
    mock_db_pool_instance.initialize = AsyncMock()

    with patch(
        "local_pulse.ingestion.core.database.DatabasePool", return_value=mock_db_pool_instance
    ) as mock_db_pool_class:
        from local_pulse.ingestion.core.database import get_database_pool

        # First call creates the pool
        pool1 = await get_database_pool()

        # Second call should return the same pool without re-creating
        pool2 = await get_database_pool()

        # DatabasePool should only be instantiated once
        mock_db_pool_class.assert_called_once()
        # Initialize should only be called once
        mock_db_pool_instance.initialize.assert_called_once()
        # Both calls return the same pool
        assert pool1 == pool2
        assert pool1 == mock_pool


@pytest.mark.asyncio
async def test_close_database_pool_closes_pool():
    """Test that close_database_pool properly closes the pool."""
    import local_pulse.ingestion.core.database as db_module

    mock_pool = MagicMock()
    mock_db_pool_instance = AsyncMock()
    mock_db_pool_instance.pool = mock_pool
    mock_db_pool_instance.close = AsyncMock()

    # Pre-set the global pool
    db_module._db_pool = mock_db_pool_instance

    from local_pulse.ingestion.core.database import close_database_pool

    await close_database_pool()

    # Verify close was called
    mock_db_pool_instance.close.assert_called_once()
    # Verify global pool is reset to None
    assert db_module._db_pool is None


@pytest.mark.asyncio
async def test_close_database_pool_when_none():
    """Test that close_database_pool handles None pool gracefully."""
    import local_pulse.ingestion.core.database as db_module

    # Ensure pool is None
    db_module._db_pool = None

    from local_pulse.ingestion.core.database import close_database_pool

    # Should not raise any exception
    await close_database_pool()

    # Pool should still be None
    assert db_module._db_pool is None
