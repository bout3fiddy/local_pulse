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
    - Database URL from env or GCP Secret Manager
    - Automatic pgbouncer detection for Supabase compatibility
"""

import logging
import os
from contextlib import asynccontextmanager
from typing import Optional

import asyncpg
from asyncpg import Pool

logger = logging.getLogger(__name__)


def _get_secret_from_gcp(secret_name: str) -> Optional[str]:
    """
    Fetch secret from Google Cloud Secret Manager.
    
    @type secret_name: str
    @param secret_name: Name of the secret
    
    @rtype: Optional[str]
    @return: Secret value or None
    """
    try:
        from google.cloud import secretmanager
        client = secretmanager.SecretManagerServiceClient()
        project_id = os.getenv("GCP_PROJECT") or os.getenv("GCLOUD_PROJECT") or "localpulse-469114"
        name = f"projects/{project_id}/secrets/{secret_name}/versions/latest"
        response = client.access_secret_version(request={"name": name})
        return response.payload.data.decode("UTF-8")
    except Exception as e:
        logger.debug(f"Secret '{secret_name}' not in Secret Manager: {e}")
        return None


def _get_database_url() -> str:
    """
    Get Supabase database URL from env or Secret Manager.
    
    @rtype: str
    @return: PostgreSQL connection string
    @raises ValueError: If not found
    """
    url = os.getenv('SUPABASE_DATABASE_URL')
    if not url:
        url = _get_secret_from_gcp('SUPABASE_DATABASE_URL')
    if not url:
        raise ValueError(
            "SUPABASE_DATABASE_URL not found. "
            "Set it in .env (local) or GCP Secret Manager (production)."
        )
    return url


class DatabaseManager:
    """
    Manages PostgreSQL connection pool lifecycle.
    """

    def __init__(self):
        self.pool: Optional[Pool] = None
        self.database_url = _get_database_url()

        # Sensible defaults - no environment variables needed
        self.pool_min = 1
        self.pool_max = 10
        self.statement_timeout_ms = 10000
        
        # Detect Supabase pooler (uses pgbouncer which doesn't support prepared statements)
        self.is_supabase = 'supabase' in self.database_url or 'pooler' in self.database_url

        logger.info(f"DatabaseManager initialized with URL: {self._mask_url(self.database_url)}")
        if self.is_supabase:
            logger.info("🔌 Supabase detected: will disable statement caching for pgbouncer")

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
            
            pool_kwargs = {
                'min_size': self.pool_min,
                'max_size': self.pool_max,
                'command_timeout': self.statement_timeout_ms / 1000,
                'server_settings': {
                    'application_name': 'local_pulse_ingestion'
                }
            }
            
            # Disable statement cache for pgbouncer compatibility (Supabase)
            if self.is_supabase:
                pool_kwargs['statement_cache_size'] = 0
            
            self.pool = await asyncpg.create_pool(self.database_url, **pool_kwargs)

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
