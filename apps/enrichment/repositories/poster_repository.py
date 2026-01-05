"""
Poster Repository - Database operations for poster management.

Consolidates poster-related database operations that were duplicated
across pre_enrichment.py and deep_enrichment.py.
"""

import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime
from typing import Any

import asyncpg

from apps.enrichment.repositories.base_repository import StatusUpdater

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PosterProcessingState:
    status: str | None
    compiled_pulse_script: str | None
    compiled_at: datetime | None

    def is_compiled(self) -> bool:
        return bool(self.compiled_pulse_script)


class PosterRepository:
    """
    Repository for poster database operations.

    Handles:
    - Poster status updates
    - Poster metadata loading
    - Rejection handling

    Uses composition (HAS-A db_pool) rather than inheritance for database access.
    """

    def __init__(
        self,
        db_pool: asyncpg.Pool,
        status_updater: StatusUpdater | None = None,
    ) -> None:
        """
        Initialize repository with database pool and status updater.

        @param db_pool: Database connection pool
        @type db_pool: asyncpg.Pool
        @param status_updater: Optional status updater service (created if not provided)
        @type status_updater: StatusUpdater | None
        """
        self.db_pool = db_pool
        self._status_updater = status_updater or StatusUpdater(db_pool)

    # --- Private database helper methods (composition over inheritance) ---

    async def _execute(self, query: str, *args: Any) -> str:
        """Execute a query that doesn't return results."""
        async with self.db_pool.acquire() as conn:
            return await conn.execute(query, *args)

    async def _fetch_one(self, query: str, *args: Any) -> asyncpg.Record | None:
        """Execute a query and return a single row."""
        async with self.db_pool.acquire() as conn:
            return await conn.fetchrow(query, *args)

    @asynccontextmanager
    async def _connection(self) -> AsyncGenerator[asyncpg.Connection, None]:
        """Context manager for raw database connection access."""
        async with self.db_pool.acquire() as conn:
            yield conn

    @asynccontextmanager
    async def _transaction(self) -> AsyncGenerator[asyncpg.Connection, None]:
        """Context manager for database transactions."""
        async with self.db_pool.acquire() as conn, conn.transaction():
            yield conn

    async def update_status(self, poster_id: str, status: str) -> None:
        """
        Update poster status in database.

        @param poster_id: UUID of poster
        @type poster_id: str
        @param status: New status value (e.g., 'enriched', 'rejected', 'failed')
        @type status: str
        """
        await self._status_updater.update_poster_status(poster_id, status)

    async def mark_rejected(
        self, poster_id: str, rejection_reason: str, rejection_details: str = ""
    ) -> None:
        """
        Mark poster as rejected with reason.

        @param poster_id: UUID of poster
        @type poster_id: str
        @param rejection_reason: Category of rejection
        @type rejection_reason: str
        @param rejection_details: Human-readable details
        @type rejection_details: str
        """
        await self.update_status(poster_id, "rejected")
        detail_msg = f" - {rejection_details}" if rejection_details else ""
        logger.info(f"Poster {poster_id} marked as rejected: {rejection_reason}{detail_msg}")

    async def load_metadata(self, poster_id: str) -> dict[str, Any] | None:
        """
        Load poster metadata from database.

        @param poster_id: UUID of poster
        @type poster_id: str
        @return: Poster metadata dict or None if not found
        @rtype: Optional[dict[str, Any]]
        """
        query = """
            SELECT
                poster_id,
                file_path,
                website_url,
                status,
                user_provided_urls,
                location_hint,
                venue_data,
                extra_context,
                ticketing_url,
                region
            FROM posters
            WHERE poster_id = $1
            LIMIT 1
        """

        row = await self._fetch_one(query, poster_id)

        if not row:
            return None

        return dict(row)

    async def get_processing_state(self, poster_id: str) -> PosterProcessingState:
        """
        Fetch processing state for a poster.

        @param poster_id: Poster UUID
        @type poster_id: str
        @return: PosterProcessingState snapshot
        @rtype: PosterProcessingState
        """
        query = """
            SELECT status, compiled_pulse_script, compiled_at
            FROM posters
            WHERE poster_id = $1
            LIMIT 1
        """

        row = await self._fetch_one(query, poster_id)
        if not row:
            return PosterProcessingState(status=None, compiled_pulse_script=None, compiled_at=None)

        return PosterProcessingState(
            status=row.get("status"),
            compiled_pulse_script=row.get("compiled_pulse_script"),
            compiled_at=row.get("compiled_at"),
        )

    async def flush_cost_metrics(
        self,
        poster_id: str,
        run_id: str,
        stage: str,
        cost_tracker: Any,
    ) -> None:
        """
        Flush cost metrics to database.

        @param poster_id: UUID of poster
        @type poster_id: str
        @param run_id: UUID of current run
        @type run_id: str
        @param stage: Current processing stage name
        @type stage: str
        @param cost_tracker: Cost tracker instance
        @type cost_tracker: Any
        """
        try:
            async with self._connection() as conn:
                await cost_tracker.flush_to_db(poster_id, run_id, stage, conn)
            logger.info("Cost metrics flushed to database")
        except Exception as e:
            # Cost tracking failure shouldn't block enrichment - explicit business decision
            logger.error(f"Failed to flush cost metrics: {e}", exc_info=True)

    async def fetch_pending(self, batch_size: int) -> list[dict[str, Any]]:
        """
        Fetch pending posters from database using SKIP LOCKED.

        Uses FOR UPDATE SKIP LOCKED to allow multiple workers to
        process posters concurrently without conflicts.

        @param batch_size: Maximum number of posters to fetch
        @type batch_size: int
        @return: List of poster records with poster_id, file_path, processing_date
        @rtype: list[dict[str, Any]]
        """
        query = """
            SELECT poster_id, file_path, processing_date
            FROM posters
            WHERE status = 'pending_enrichment'
            ORDER BY processing_date ASC
            LIMIT $1
            FOR UPDATE SKIP LOCKED
        """

        async with self._transaction() as conn:
            rows = await conn.fetch(query, batch_size)
            return [dict(row) for row in rows]

    async def mark_failed(self, poster_id: str, error_message: str) -> None:
        """
        Mark poster as failed in database.

        Truncates error message to 500 characters to fit database column.

        @param poster_id: UUID of poster
        @type poster_id: str
        @param error_message: Error description (truncated to 500 chars)
        @type error_message: str
        """
        query = """
            UPDATE posters
            SET status = 'failed', failed_reason = $2, updated_at = NOW()
            WHERE poster_id = $1
        """

        await self._execute(query, poster_id, error_message[:500])
        logger.info(f"Marked poster_id={poster_id} as failed")
