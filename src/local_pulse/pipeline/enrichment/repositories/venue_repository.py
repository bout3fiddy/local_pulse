"""
Venue Repository - Database access helpers for venue resolution.

Purpose:
    Encapsulates database execution helpers for the VenueResolver to keep
    orchestration logic separate from connection handling.
"""

from typing import Any

import asyncpg

from local_pulse.pipeline.enrichment.repositories.base_repository import BaseRepository


class VenueRepository:
    """Repository for venue-related database operations."""

    def __init__(self, db_pool: asyncpg.Pool) -> None:
        """
        Initialize with database pool.

        @param db_pool: Database connection pool
        @type db_pool: asyncpg.Pool
        """
        self._base = BaseRepository(db_pool)
        self._db_pool = db_pool

    async def execute(
        self,
        query: str,
        *args: Any,
        conn: asyncpg.Connection | None = None,
    ) -> str:
        """
        Execute a query and return status.

        @param query: SQL query with positional parameters
        @param args: Query parameters
        @return: Status string from execute
        """
        if conn is not None:
            return await conn.execute(query, *args)
        return await self._base.execute(query, *args)

    async def fetch_one(
        self,
        query: str,
        *args: Any,
        conn: asyncpg.Connection | None = None,
    ) -> asyncpg.Record | None:
        """
        Fetch a single row from the database.

        @param query: SQL query with positional parameters
        @param args: Query parameters
        @return: Single record or None
        """
        if conn is not None:
            return await conn.fetchrow(query, *args)
        return await self._base.fetch_one(query, *args)
