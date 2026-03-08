"""Tests for PosterUrlResolver public URL resolution."""

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from local_pulse.ingestion.core.local_storage import LocalStorageBackend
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
async def test_returns_allowlisted_r2_url_directly(
    mock_db_pool: MagicMock,
    mock_storage_backend: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Allowlisted hosted URLs should be returned as-is without storage lookup."""
    monkeypatch.setenv("R2_PUBLIC_URL", "https://cdn.localpulse.nl")
    monkeypatch.delenv("POSTER_CDN_PUBLIC_URL", raising=False)
    mock_db_pool._mock_conn.fetchval.return_value = "https://cdn.localpulse.nl/poster.jpg"
    resolver = PosterUrlResolver(mock_db_pool, mock_storage_backend)

    result = await resolver.get_public_url("poster-123")

    assert result == "https://cdn.localpulse.nl/poster.jpg"
    mock_storage_backend.get_public_url.assert_not_called()


@pytest.mark.asyncio
async def test_rejects_foreign_http_url(
    mock_db_pool: MagicMock,
    mock_storage_backend: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("R2_PUBLIC_URL", "https://cdn.localpulse.nl")
    monkeypatch.delenv("POSTER_CDN_PUBLIC_URL", raising=False)
    mock_db_pool._mock_conn.fetchval.return_value = "https://example.com/poster.jpg"
    resolver = PosterUrlResolver(mock_db_pool, mock_storage_backend)

    result = await resolver.get_public_url("poster-foreign")

    assert result is None
    mock_storage_backend.get_public_url.assert_not_called()


@pytest.mark.asyncio
async def test_resolves_local_storage_path_via_runtime_route(
    mock_db_pool: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    base_dir = tmp_path / "storage" / "posters"
    file_path = base_dir / "accepted" / "poster.jpg"
    file_path.parent.mkdir(parents=True)
    file_path.write_bytes(b"poster")
    monkeypatch.setenv("POSTER_STORAGE_DIR", str(base_dir))
    monkeypatch.setenv("R2_PUBLIC_URL", "")
    monkeypatch.delenv("POSTER_CDN_PUBLIC_URL", raising=False)
    mock_db_pool._mock_conn.fetchval.return_value = str(file_path)
    resolver = PosterUrlResolver(mock_db_pool, LocalStorageBackend(str(base_dir)))

    result = await resolver.get_public_url("poster-local")

    assert result == "/api/posters/accepted/poster.jpg"


@pytest.mark.asyncio
async def test_resolves_remote_storage_path_via_backend(
    mock_db_pool: MagicMock,
    mock_storage_backend: MagicMock,
) -> None:
    """Non-HTTP hosted file paths should be resolved via the storage backend."""
    mock_db_pool._mock_conn.fetchval.return_value = "posters/abc123.jpg"
    resolver = PosterUrlResolver(mock_db_pool, mock_storage_backend)

    result = await resolver.get_public_url("poster-456")

    assert result == "https://cdn.example.com/poster.jpg"
    mock_storage_backend.get_public_url.assert_called_once_with("posters/abc123.jpg")
