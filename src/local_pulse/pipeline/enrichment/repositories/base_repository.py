"""
Base Repository - Common Database Operations for Enrichment Repositories.

Purpose:
    Provides reusable database operation methods to eliminate duplicated
    connection handling code across repositories.

Design Principles:
    - DRY: Single implementation of connection handling
    - SRP: Single responsibility - database connection abstraction only
    - DIP: Repositories depend on this abstraction for DB access
"""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import asyncpg

from local_pulse.shared.status_constants import DRAFT_READY_POSTER_STATUSES, DRAFT_STATUS_READY

logger = logging.getLogger(__name__)


class BaseRepository:
    """
    Base repository providing common database operation helpers.

    Eliminates the repeated `async with self.db_pool.acquire() as conn:`
    pattern across repositories by providing simple execute/fetch methods.
    """

    def __init__(self, db_pool: asyncpg.Pool) -> None:
        """
        Initialize repository with database pool.

        @param db_pool: Database connection pool
        @type db_pool: asyncpg.Pool
        """
        self.db_pool = db_pool

    async def execute(self, query: str, *args: Any) -> str:
        """
        Execute a query that doesn't return results (INSERT, UPDATE, DELETE).

        @param query: SQL query with positional parameters ($1, $2, etc.)
        @type query: str
        @param args: Query parameters
        @type args: Any
        @return: Command status string (e.g., 'UPDATE 1')
        @rtype: str
        """
        async with self.db_pool.acquire() as conn:
            return await conn.execute(query, *args)

    async def fetch_one(self, query: str, *args: Any) -> asyncpg.Record | None:
        """
        Execute a query and return a single row.

        @param query: SQL query with positional parameters
        @type query: str
        @param args: Query parameters
        @type args: Any
        @return: Single record or None
        @rtype: Optional[asyncpg.Record]
        """
        async with self.db_pool.acquire() as conn:
            return await conn.fetchrow(query, *args)

    async def fetch_all(self, query: str, *args: Any) -> list[asyncpg.Record]:
        """
        Execute a query and return all rows.

        @param query: SQL query with positional parameters
        @type query: str
        @param args: Query parameters
        @type args: Any
        @return: List of records
        @rtype: list[asyncpg.Record]
        """
        async with self.db_pool.acquire() as conn:
            return await conn.fetch(query, *args)

    async def fetch_value(self, query: str, *args: Any) -> Any:
        """
        Execute a query and return a single value.

        @param query: SQL query with positional parameters
        @type query: str
        @param args: Query parameters
        @type args: Any
        @return: Single value from first column of first row
        @rtype: Any
        """
        async with self.db_pool.acquire() as conn:
            return await conn.fetchval(query, *args)

    @asynccontextmanager
    async def transaction(self) -> AsyncIterator[asyncpg.Connection]:
        """
        Context manager for database transactions.

        Yields a connection with an active transaction. The transaction
        is committed on successful exit, rolled back on exception.

        @yields: asyncpg.Connection with active transaction
        @rtype: AsyncGenerator[asyncpg.Connection, None]

        @example:
            async with self.transaction() as conn:
                await conn.execute("INSERT INTO ...", ...)
                await conn.execute("UPDATE ...", ...)
                # Auto-commits on exit, rolls back on exception
        """
        async with self.db_pool.acquire() as conn, conn.transaction():
            yield conn

    @asynccontextmanager
    async def connection(self) -> AsyncIterator[asyncpg.Connection]:
        """
        Context manager for raw database connection access.

        Use this when you need to pass a connection to another function
        that expects a connection object (e.g., for batch operations).

        For simple queries, prefer execute(), fetch_one(), fetch_all().

        @yields: asyncpg.Connection
        @rtype: AsyncGenerator[asyncpg.Connection, None]

        @example:
            async with self.connection() as conn:
                await some_function_needing_conn(conn)
        """
        async with self.db_pool.acquire() as conn:
            yield conn


class StatusUpdater:
    """
    Service for updating poster status in database.

    Provides status update functionality via composition rather than inheritance.
    Injected into repositories that need status update capability.
    """

    def __init__(self, db_pool: asyncpg.Pool) -> None:
        """
        Initialize status updater with database pool.

        @param db_pool: Database connection pool
        @type db_pool: asyncpg.Pool
        """
        self.db_pool = db_pool

    async def update_poster_status(self, poster_id: str, status: str) -> None:
        """
        Update poster status in database.

        This is a common operation used by multiple repositories.

        @param poster_id: UUID of poster
        @type poster_id: str
        @param status: New status value (e.g., 'enriched', 'rejected', 'compiled')
        @type status: str
        """
        async with self.db_pool.acquire() as conn:
            await self.update_poster_status_with_conn(conn, poster_id, status)

        logger.info(f"Poster status updated to: {status}")

    async def update_poster_status_with_conn(
        self,
        conn: asyncpg.Connection,
        poster_id: str,
        status: str,
    ) -> None:
        """
        Update poster status using an existing connection.

        @param conn: Active database connection
        @param poster_id: UUID of poster
        @param status: New status value
        """
        await conn.execute(
            """
            UPDATE posters
            SET status = $1, updated_at = NOW()
            WHERE poster_id = $2
            """,
            status,
            poster_id,
        )
        await self._update_draft_status(conn, poster_id, status)

    async def _update_draft_status(
        self, conn: asyncpg.Connection, poster_id: str, status: str
    ) -> None:
        if status not in DRAFT_READY_POSTER_STATUSES:
            return

        await conn.execute(
            """
            UPDATE poster_drafts
            SET status = $1,
                updated_at = NOW()
            WHERE metadata->>'poster_id' = $2
            """,
            DRAFT_STATUS_READY,
            poster_id,
        )
