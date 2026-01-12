"""Tests for shared database utilities."""

import builtins
import importlib
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from apps.shared.db_utils import mask_database_url
from apps.shared.database import (
    DatabasePool,
    create_database_pool,
    database_transaction,
    register_pgvector,
)

DATABASE_URL = "postgresql://user:pass@host/db"
SUPABASE_URL = "postgresql://user:pass@pooler.supabase.com:6543/db"
MIN_POOL_SIZE = 2
MAX_POOL_SIZE = 4
COMMAND_TIMEOUT = 30.0
APPLICATION_NAME = "test-app"
VERSION_VALUE = "PostgreSQL 15"


@pytest.mark.asyncio
async def test_register_pgvector_detects_extensions_schema() -> None:
    conn = MagicMock()
    conn.fetchval = AsyncMock(return_value="extensions")

    with patch("apps.shared.database.register_vector", new=AsyncMock()) as mock_register:
        await register_pgvector(conn)

    mock_register.assert_awaited_once_with(conn, schema="extensions")


@pytest.mark.asyncio
async def test_register_pgvector_uses_default_schema_when_missing() -> None:
    conn = MagicMock()
    conn.fetchval = AsyncMock(return_value=None)

    with patch("apps.shared.database.register_vector", new=AsyncMock()) as mock_register:
        await register_pgvector(conn)

    mock_register.assert_awaited_once_with(conn)


@pytest.mark.asyncio
async def test_register_pgvector_raises_on_error() -> None:
    conn = MagicMock()
    conn.fetchval = AsyncMock(return_value="extensions")

    with patch(
        "apps.shared.database.register_vector",
        new=AsyncMock(side_effect=RuntimeError("adapter failure")),
    ):
        with pytest.raises(RuntimeError, match="adapter failure"):
            await register_pgvector(conn)


def test_database_pool_property_requires_initialization() -> None:
    pool = DatabasePool(database_url=DATABASE_URL)

    with pytest.raises(RuntimeError, match="not initialized"):
        _ = pool.pool


def test_mask_database_url_redacts_passwords() -> None:
    masked = mask_database_url(DATABASE_URL)

    assert "pass" not in masked
    assert masked == "postgresql://user:***@host/db"


def test_database_module_imports_without_pgvector(monkeypatch: pytest.MonkeyPatch) -> None:
    original_import = builtins.__import__

    def blocked_import(name: str, *args: object, **kwargs: object) -> object:
        if name.startswith("pgvector"):
            raise ModuleNotFoundError("No module named 'pgvector'")
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", blocked_import)

    import apps.shared.database as shared_database

    reloaded = importlib.reload(shared_database)

    assert reloaded.register_vector is None

    restored = importlib.reload(shared_database)
    globals()["DatabasePool"] = restored.DatabasePool
    globals()["create_database_pool"] = restored.create_database_pool
    globals()["register_pgvector"] = restored.register_pgvector


@pytest.mark.asyncio
async def test_database_pool_initialize_returns_existing_pool() -> None:
    pool = DatabasePool(database_url=DATABASE_URL)
    existing_pool = MagicMock()
    pool._pool = existing_pool

    with patch("apps.shared.database.asyncpg.create_pool", new=AsyncMock()) as mock_create:
        result = await pool.initialize()

    assert result == existing_pool
    mock_create.assert_not_awaited()


@pytest.mark.asyncio
async def test_database_pool_initialize_configures_supabase_pool() -> None:
    pool = DatabasePool(
        database_url=SUPABASE_URL,
        min_size=MIN_POOL_SIZE,
        max_size=MAX_POOL_SIZE,
        command_timeout=COMMAND_TIMEOUT,
        application_name=APPLICATION_NAME,
    )

    conn = AsyncMock()
    conn.fetchval.return_value = VERSION_VALUE

    class AcquireContextManager:
        async def __aenter__(self) -> AsyncMock:
            return conn

        async def __aexit__(
            self, exc_type: object | None, exc: BaseException | None, tb: object | None
        ) -> bool:
            return False

    async_pool = MagicMock()
    async_pool.acquire.return_value = AcquireContextManager()

    with patch(
        "apps.shared.database.asyncpg.create_pool",
        new=AsyncMock(return_value=async_pool),
    ) as mock_create:
        await pool.initialize()

    assert pool._pool == async_pool
    call_kwargs = mock_create.await_args.kwargs
    assert call_kwargs["statement_cache_size"] == 0
    assert call_kwargs["min_size"] == MIN_POOL_SIZE
    assert call_kwargs["max_size"] == MAX_POOL_SIZE
    assert call_kwargs["command_timeout"] == COMMAND_TIMEOUT
    assert call_kwargs["server_settings"]["application_name"] == APPLICATION_NAME


@pytest.mark.asyncio
async def test_database_pool_close_clears_pool() -> None:
    pool = DatabasePool(database_url=DATABASE_URL)
    mock_pool = AsyncMock()
    pool._pool = mock_pool

    await pool.close()

    mock_pool.close.assert_awaited_once()
    assert pool._pool is None


@pytest.mark.asyncio
async def test_database_pool_health_check_handles_states() -> None:
    pool = DatabasePool(database_url=DATABASE_URL)

    assert await pool.health_check() is False

    conn = AsyncMock()
    conn.fetchval.return_value = 1

    class AcquireContextManager:
        async def __aenter__(self) -> AsyncMock:
            return conn

        async def __aexit__(
            self, exc_type: object | None, exc: BaseException | None, tb: object | None
        ) -> bool:
            return False

    async_pool = MagicMock()
    async_pool.acquire.return_value = AcquireContextManager()
    pool._pool = async_pool

    assert await pool.health_check() is True

    conn.fetchval.side_effect = RuntimeError("boom")
    assert await pool.health_check() is False


@pytest.mark.asyncio
async def test_database_transaction_yields_connection() -> None:
    conn = MagicMock()

    class TransactionContext:
        async def __aenter__(self) -> None:
            return None

        async def __aexit__(
            self, exc_type: object | None, exc: BaseException | None, tb: object | None
        ) -> bool:
            return False

    class AcquireContextManager:
        async def __aenter__(self) -> AsyncMock:
            return conn

        async def __aexit__(
            self, exc_type: object | None, exc: BaseException | None, tb: object | None
        ) -> bool:
            return False

    conn.transaction.return_value = TransactionContext()

    pool = MagicMock()
    pool.acquire.return_value = AcquireContextManager()

    async with database_transaction(pool) as connection:
        assert connection is conn


@pytest.mark.asyncio
async def test_create_database_pool_initializes() -> None:
    with patch("apps.shared.database.get_database_url", return_value=DATABASE_URL):
        with patch.object(DatabasePool, "initialize", new=AsyncMock()) as mock_init:
            pool = await create_database_pool(
                application_name=APPLICATION_NAME,
                min_size=MIN_POOL_SIZE,
                max_size=MAX_POOL_SIZE,
            )

    assert isinstance(pool, DatabasePool)
    mock_init.assert_awaited_once()
