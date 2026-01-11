"""
Shared Database Connection and Pool Management

Provides unified database connection handling for all services.
Eliminates duplicated DatabaseManager classes across ingestion and model_service.

Features:
- Automatic Supabase/pgbouncer detection
- pgvector type registration
- Connection pool lifecycle management
- Health check utilities

@summary: Shared database connection utilities
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import asyncpg
from asyncpg import Pool
from pgvector.asyncpg import register_vector

from apps.shared.gcp_secrets import get_database_url

logger = logging.getLogger(__name__)

DEFAULT_POOL_MIN_SIZE = 1
DEFAULT_POOL_MAX_SIZE = 10
DEFAULT_COMMAND_TIMEOUT = 30.0
DEFAULT_APPLICATION_NAME = "local_pulse"


def _is_supabase_url(url: str) -> bool:
    """
    Detect if URL points to Supabase (uses pgbouncer).

    @param url: Database connection URL
    @return: True if Supabase pooler detected
    """
    url_lower = url.lower()
    return "supabase" in url_lower or "pooler" in url_lower


def _mask_url(url: str) -> str:
    """
    Mask password in database URL for safe logging.

    @param url: Database connection URL
    @return: URL with password masked
    """
    if "://" in url and "@" in url:
        protocol, rest = url.split("://", 1)
        if ":" in rest.split("@")[0]:
            user_pass, host_db = rest.split("@", 1)
            user = user_pass.split(":")[0]
            return f"{protocol}://{user}:***@{host_db}"
    return url


def mask_database_url(url: str | None) -> str:
    """Return a redacted database URL safe for logging."""
    if not url:
        return ""
    return _mask_url(url)


class DatabasePool:
    """
    Manages PostgreSQL connection pool lifecycle.

    Handles Supabase compatibility, pgvector registration,
    and provides consistent connection management across services.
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

        @param database_url: PostgreSQL connection URL (defaults to env/Secret Manager)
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

        # Detect Supabase pooler (uses pgbouncer which doesn't support prepared statements)
        self.is_supabase = _is_supabase_url(self.database_url)

        self._pool: Pool | None = None

        logger.info("DatabasePool configured: %s", mask_database_url(self.database_url))
        if self.is_supabase:
            logger.info("Supabase detected: statement caching disabled for pgbouncer")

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
            "server_settings": {"application_name": self.application_name},
        }

        # Disable statement cache for pgbouncer compatibility (Supabase)
        if self.is_supabase:
            pool_kwargs["statement_cache_size"] = 0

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


async def register_pgvector(conn: asyncpg.Connection) -> None:
    """
    Register pgvector type adapter for a connection.

    Automatically detects the schema where vector type is installed
    (Supabase uses 'extensions' schema).

    @param conn: asyncpg connection
    """
    try:
        # Find which schema the vector type is in (Supabase uses 'extensions')
        vector_schema = await conn.fetchval(
            """
            SELECT n.nspname
            FROM pg_type t
            JOIN pg_namespace n ON n.oid = t.typnamespace
            WHERE t.typname = 'vector'
            LIMIT 1
        """
        )

        if vector_schema:
            await register_vector(conn, schema=vector_schema)
        else:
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
