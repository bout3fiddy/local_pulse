"""
Database Connection and Pool Management

Purpose:
    Provides async PostgreSQL connection pooling and database utilities.
    Handles connection lifecycle, error handling, and pool configuration.

Critical Components:
    - DatabaseManager: Main connection pool manager
    - get_database_pool: Connection pool factory
    - Database utilities for common operations

Navigation:
    - DatabaseManager.initialize(): Set up connection pool
    - DatabaseManager.close(): Clean shutdown
    - get_database_pool(): Get shared pool instance

Design Decisions:
    - Uses asyncpg for high-performance async PostgreSQL operations
    - Connection pooling for efficient resource management
    - Environment-based configuration with sensible defaults
    - Comprehensive error handling and logging
"""

import logging
import os
from contextlib import asynccontextmanager
from typing import Optional

import asyncpg
from asyncpg import Pool

logger = logging.getLogger(__name__)

class DatabaseManager:
    """
    Manages PostgreSQL connection pool lifecycle.
    """

    def __init__(self):
        self.pool: Optional[Pool] = None
        # Use DATABASE_URL_LOCAL if LOCAL_MODE is enabled, otherwise use DATABASE_URL
        if os.getenv('LOCAL_MODE') == 'true':
            self.database_url = os.getenv('DATABASE_URL_LOCAL') or os.getenv('DATABASE_URL')
        else:
            self.database_url = os.getenv('DATABASE_URL')
        if not self.database_url:
            raise ValueError("DATABASE_URL or DATABASE_URL_LOCAL environment variable is required")

        # Sensible defaults - no environment variables needed
        self.pool_min = 1
        self.pool_max = 10
        self.statement_timeout_ms = 10000

        logger.info(f"DatabaseManager initialized with URL: {self._mask_url(self.database_url)}")

    def _mask_url(self, url: str) -> str:
        """Mask password in database URL for logging."""
        if '://' in url and '@' in url:
            protocol, rest = url.split('://', 1)
            if ':' in rest.split('@')[0]:
                user_pass, host_db = rest.split('@', 1)
                user = user_pass.split(':')[0]
                return f"{protocol}://{user}:***@{host_db}"
        return url

    async def initialize(self) -> Pool:
        """Initialize database connection pool."""
        if self.pool:
            logger.warning("Database pool already initialized")
            return self.pool

        try:
            logger.info("Initializing database connection pool...")
            self.pool = await asyncpg.create_pool(
                self.database_url,
                min_size=self.pool_min,
                max_size=self.pool_max,
                command_timeout=self.statement_timeout_ms / 1000,
                server_settings={
                    'application_name': 'de_onderbuik_extraction_pipeline'
                }
            )

            # Test connection
            async with self.pool.acquire() as conn:
                version = await conn.fetchval('SELECT version()')
                logger.info(f"Database connection successful: {version.split()[0:2]}")

            logger.info(f"Database pool initialized: {self.pool_min}-{self.pool_max} connections")
            return self.pool

        except Exception as e:
            logger.error(f"Failed to initialize database pool: {e}")
            raise

    async def close(self):
        """Close database connection pool."""
        if self.pool:
            logger.info("Closing database connection pool...")
            await self.pool.close()
            self.pool = None
            logger.info("Database pool closed")

# Global database manager instance
_db_manager: Optional[DatabaseManager] = None

async def get_database_pool() -> Pool:
    """Get or create the global database pool."""
    global _db_manager

    if not _db_manager:
        _db_manager = DatabaseManager()
        await _db_manager.initialize()

    if not _db_manager.pool:
        await _db_manager.initialize()

    return _db_manager.pool

async def close_database_pool():
    """Close the global database pool."""
    global _db_manager

    if _db_manager:
        await _db_manager.close()
        _db_manager = None

@asynccontextmanager
async def database_transaction(pool: Pool):
    """Context manager for database transactions."""
    async with pool.acquire() as conn, conn.transaction():
        yield conn
