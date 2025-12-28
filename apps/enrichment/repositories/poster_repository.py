"""
Poster Repository - Database operations for poster management.

Consolidates poster-related database operations that were duplicated
across pre_enrichment.py and deep_enrichment.py.
"""

import logging
from typing import Any, Optional

import asyncpg

logger = logging.getLogger(__name__)


class PosterRepository:
    """
    Repository for poster database operations.

    Handles:
    - Poster status updates
    - Poster metadata loading
    - Rejection handling
    """

    def __init__(self, db_pool: asyncpg.Pool):
        """
        Initialize repository with database pool.

        @param db_pool: Database connection pool
        @type db_pool: asyncpg.Pool
        """
        self.db_pool = db_pool

    async def update_status(self, poster_id: str, status: str) -> None:
        """
        Update poster status in database.

        @param poster_id: UUID of poster
        @type poster_id: str
        @param status: New status value (e.g., 'enriched', 'rejected', 'failed')
        @type status: str
        """
        query = """
            UPDATE posters
            SET status = $1, updated_at = NOW()
            WHERE poster_id = $2
        """

        async with self.db_pool.acquire() as conn:
            await conn.execute(query, status, poster_id)

        logger.info(f"Poster status updated to: {status}")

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

    async def load_metadata(self, poster_id: str) -> Optional[dict[str, Any]]:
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
                extra_context,
                ticketing_url,
                region
            FROM posters
            WHERE poster_id = $1
        """

        async with self.db_pool.acquire() as conn:
            row = await conn.fetchrow(query, poster_id)

        if not row:
            return None

        return dict(row)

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
            async with self.db_pool.acquire() as conn:
                await cost_tracker.flush_to_db(poster_id, run_id, stage, conn)
            logger.info("Cost metrics flushed to database")
        except Exception as e:
            # Cost tracking failure shouldn't block enrichment
            logger.error(f"Failed to flush cost metrics: {e}", exc_info=True)
