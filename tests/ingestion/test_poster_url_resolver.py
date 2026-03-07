"""Tests for PosterUrlResolver public URL resolution."""

from unittest.mock import AsyncMock, MagicMock

import pytest

from local_pulse.ingestion.core.poster_url_resolver import PosterUrlResolver


@pytest.fixture
def mock_db_pool() -> MagicMock:
    """Mock database connection pool."""
    pool = MagicMock()
    conn = MagicMock()
    conn.fetchval = AsyncMock()

    class AcquireContextManager:
        async def __aenter__(self):
            return conn

        async def __aexit__(self, exc_type, exc_val, exc_tb):
            return None

    pool.acquire.return_value = AcquireContextManager()
    pool._mock_conn = conn
    return pool


@pytest.fixture
def mock_storage_backend() -> MagicMock:
    backend = MagicMock()
    backend.get_public_url.return_value = "https://cdn.example.com/poster.jpg"
    return backend


@pytest.mark.asyncio
async def test_returns_none_when_poster_not_found(
    mock_db_pool: MagicMock,
    mock_storage_backend: MagicMock,
) -> None:
    """Should return None when poster_id does not exist."""
    mock_db_pool._mock_conn.fetchval.return_value = None
    resolver = PosterUrlResolver(mock_db_pool, mock_storage_backend)

    result = await resolver.get_public_url("nonexistent")

    assert result is None
    mock_storage_backend.get_public_url.assert_not_called()


@pytest.mark.asyncio
async def test_returns_http_url_directly(
    mock_db_pool: MagicMock,
    mock_storage_backend: MagicMock,
) -> None:
    """HTTP file paths should be returned as-is without storage lookup."""
    mock_db_pool._mock_conn.fetchval.return_value = "https://storage.example.com/poster.jpg"
    resolver = PosterUrlResolver(mock_db_pool, mock_storage_backend)

    result = await resolver.get_public_url("poster-123")

    assert result == "https://storage.example.com/poster.jpg"
    mock_storage_backend.get_public_url.assert_not_called()


@pytest.mark.asyncio
async def test_resolves_storage_path_via_backend(
    mock_db_pool: MagicMock,
    mock_storage_backend: MagicMock,
) -> None:
    """Non-HTTP file paths should be resolved via the storage backend."""
    mock_db_pool._mock_conn.fetchval.return_value = "posters/abc123.jpg"
    resolver = PosterUrlResolver(mock_db_pool, mock_storage_backend)

    result = await resolver.get_public_url("poster-456")

    assert result == "https://cdn.example.com/poster.jpg"
    mock_storage_backend.get_public_url.assert_called_once_with("posters/abc123.jpg")
