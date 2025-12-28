"""
Database Connection and Pool Management for Ingestion Service

Uses shared database utilities for connection pooling.
"""

from contextlib import asynccontextmanager
from typing import Optional

from asyncpg import Pool

from apps.shared.database import DatabasePool

_db_pool: Optional[DatabasePool] = None


async def get_database_pool() -> Pool:
    """Get or create the global database pool."""
    global _db_pool

    if not _db_pool:
        _db_pool = DatabasePool(application_name="local_pulse_ingestion")
        await _db_pool.initialize()

    return _db_pool.pool


async def close_database_pool() -> None:
    """Close the global database pool."""
    global _db_pool

    if _db_pool:
        await _db_pool.close()
        _db_pool = None


@asynccontextmanager
async def database_transaction(pool: Pool):
    """Context manager for database transactions."""
    async with pool.acquire() as conn, conn.transaction():
        yield conn
