"""
Shared Database Connection and Pool Management

Provides unified database connection handling for all services.
Eliminates duplicated DatabaseManager classes across backend services.

Features:
- pgvector type registration
- Connection pool lifecycle management
- Health check utilities

@summary: Shared database connection utilities
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator, Callable, Mapping
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Protocol

import asyncpg
from asyncpg import Pool

try:
    from pgvector.asyncpg import register_vector
except ModuleNotFoundError:  # pragma: no cover - exercised via reload test
    register_vector = None  # type: ignore[assignment]

from local_pulse.shared.db_utils import mask_database_url
from local_pulse.shared.secrets import get_database_url

logger = logging.getLogger(__name__)

DEFAULT_POOL_MIN_SIZE = 1
DEFAULT_POOL_MAX_SIZE = 10
DEFAULT_COMMAND_TIMEOUT = 30.0
DEFAULT_APPLICATION_NAME = "local_pulse"
DEFAULT_SEARCH_PATH = "public,extensions"


@dataclass(frozen=True)
class PoolConfig:
    """Connection pool configuration for app-level facades."""

    database_url: str
    min_size: int = DEFAULT_POOL_MIN_SIZE
    max_size: int = DEFAULT_POOL_MAX_SIZE
    command_timeout: float = DEFAULT_COMMAND_TIMEOUT
    application_name: str = DEFAULT_APPLICATION_NAME


class DatabasePoolFactory(Protocol):
    """Factory protocol for creating DatabasePool instances."""

    def __call__(
        self,
        *,
        database_url: str | None = None,
        min_size: int = DEFAULT_POOL_MIN_SIZE,
        max_size: int = DEFAULT_POOL_MAX_SIZE,
        command_timeout: float = DEFAULT_COMMAND_TIMEOUT,
        application_name: str = DEFAULT_APPLICATION_NAME,
    ) -> DatabasePool: ...


ServiceFactory = Callable[[Pool], object]
ServiceRegistry = Mapping[str, ServiceFactory]


class DatabasePool:
    """
    Manages PostgreSQL connection pool lifecycle.

    Provides pgvector registration and consistent connection
    management across services.
    """

    def __init__(
        self,
        database_url: str | None = None,
        min_size: int = DEFAULT_POOL_MIN_SIZE,
        max_size: int = DEFAULT_POOL_MAX_SIZE,
        command_timeout: float = DEFAULT_COMMAND_TIMEOUT,
        application_name: str = DEFAULT_APPLICATION_NAME,
    ) -> None:
        """
        Initialize database pool manager.

        @param database_url: PostgreSQL connection URL (defaults to env)
        @param min_size: Minimum pool connections
        @param max_size: Maximum pool connections
        @param command_timeout: Query timeout in seconds
        @param application_name: Application name for connection tracking
        """
        self.database_url = database_url or get_database_url()
        self.min_size = min_size
        self.max_size = max_size
        self.command_timeout = command_timeout
        self.application_name = application_name

        self._pool: Pool | None = None

        logger.info("DatabasePool configured: %s", mask_database_url(self.database_url))

    @property
    def pool(self) -> Pool:
        """Get the connection pool (must be initialized first)."""
        if self._pool is None:
            raise RuntimeError("Database pool not initialized. Call initialize() first.")
        return self._pool

    async def initialize(self) -> Pool:
        """
        Initialize database connection pool.

        @return: Initialized connection pool
        @raises: Exception if connection fails
        """
        if self._pool is not None:
            logger.warning("Database pool already initialized")
            return self._pool

        logger.info("Initializing database connection pool...")

        pool_kwargs = {
            "dsn": self.database_url,
            "min_size": self.min_size,
            "max_size": self.max_size,
            "command_timeout": self.command_timeout,
            "server_settings": {
                "application_name": self.application_name,
                "search_path": DEFAULT_SEARCH_PATH,
            },
        }

        self._pool = await asyncpg.create_pool(**pool_kwargs)

        # Test connection
        async with self._pool.acquire() as conn:
            version = await conn.fetchval("SELECT version()")
            logger.info(f"Database connected: {version.split()[0:2]}")

        logger.info(f"Database pool initialized: {self.min_size}-{self.max_size} connections")
        return self._pool

    async def close(self) -> None:
        """Close database connection pool."""
        if self._pool:
            logger.info("Closing database connection pool...")
            await self._pool.close()
            self._pool = None
            logger.info("Database pool closed")

    async def health_check(self) -> bool:
        """
        Check database connectivity.

        @return: True if database is reachable
        """
        if self._pool is None:
            return False

        try:
            async with self._pool.acquire() as conn:
                await conn.fetchval("SELECT 1")
            return True
        except Exception as e:
            logger.error(f"Database health check failed: {e}")
            return False


class AsyncDatabaseFacade:
    """Shared async pool lifecycle + typed service-registry primitives."""

    def __init__(self) -> None:
        self.pool: Pool | None = None
        self._db_pool_manager: DatabasePool | None = None

    async def _connect_pool(
        self,
        *,
        config: PoolConfig,
        pool_factory: DatabasePoolFactory = DatabasePool,
    ) -> Pool:
        if not config.database_url:
            raise ValueError("DATABASE_URL not configured")

        self._db_pool_manager = pool_factory(
            database_url=config.database_url,
            min_size=config.min_size,
            max_size=config.max_size,
            command_timeout=config.command_timeout,
            application_name=config.application_name,
        )
        await self._db_pool_manager.initialize()
        self.pool = self._db_pool_manager.pool
        return self.pool

    async def _disconnect_pool(self) -> None:
        if self._db_pool_manager:
            await self._db_pool_manager.close()
            self._db_pool_manager = None
        elif self.pool:
            await self.pool.close()
        self.pool = None

    def _build_services(self, registry: ServiceRegistry) -> dict[str, object]:
        if self.pool is None:
            raise RuntimeError("Database pool not initialized. Call connect() first.")
        return {name: factory(self.pool) for name, factory in registry.items()}


async def register_pgvector(conn: asyncpg.Connection) -> None:
    """
    Register pgvector type adapter for a connection.

    @param conn: asyncpg connection
    """
    vector_type_exists = await conn.fetchval(
        "SELECT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'vector')"
    )
    if not vector_type_exists:
        logger.info("Skipping pgvector adapter registration: vector type is not installed")
        return

    if register_vector is None:
        raise ModuleNotFoundError(
            "pgvector is not installed. Install pgvector to enable vector type support."
        )
    try:
        await register_vector(conn)
    except Exception as e:
        logger.error(f"Failed to register pgvector adapter: {e}")
        raise


@asynccontextmanager
async def database_transaction(pool: Pool) -> AsyncIterator[asyncpg.Connection]:
    """
    Context manager for database transactions.

    @param pool: Connection pool
    @yields: Connection with active transaction
    """
    async with pool.acquire() as conn, conn.transaction():
        yield conn


# Convenience function for simple use cases
async def create_database_pool(
    application_name: str = DEFAULT_APPLICATION_NAME,
    min_size: int = DEFAULT_POOL_MIN_SIZE,
    max_size: int = DEFAULT_POOL_MAX_SIZE,
) -> DatabasePool:
    """
    Create and initialize a database pool.

    Convenience function for simple initialization.

    @param application_name: Application name for connection tracking
    @param min_size: Minimum pool connections
    @param max_size: Maximum pool connections
    @return: Initialized DatabasePool instance
    """
    pool = DatabasePool(
        application_name=application_name,
        min_size=min_size,
        max_size=max_size,
    )
    await pool.initialize()
    return pool
