"""
Poster Repository - Database operations for poster management.

Consolidates poster-related database operations that were duplicated
across pre_enrichment.py and deep_enrichment.py.
"""

import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Any

import asyncpg

from local_pulse.pipeline.enrichment.core.base_processor import CostMetricsFlushRequest
from local_pulse.pipeline.enrichment.repositories.base_repository import (
    BaseRepository,
    StatusUpdater,
)
from local_pulse.shared.status_constants import DRAFT_STATUS_FAILED

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PosterProcessingState:
    status: str | None
    compiled_pulse_script: str | None
    compiled_at: datetime | None

    def is_compiled(self) -> bool:
        return bool(self.compiled_pulse_script)


class PosterRepository(BaseRepository):
    """
    Repository for poster database operations.

    Handles:
    - Poster status updates
    - Poster metadata loading
    - Rejection handling

    Uses shared BaseRepository primitives for database access.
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
        super().__init__(db_pool)
        self._status_updater = status_updater or StatusUpdater(db_pool)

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

        row = await self.fetch_one(query, poster_id)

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

        row = await self.fetch_one(query, poster_id)
        if not row:
            return PosterProcessingState(status=None, compiled_pulse_script=None, compiled_at=None)

        return PosterProcessingState(
            status=row.get("status"),
            compiled_pulse_script=row.get("compiled_pulse_script"),
            compiled_at=row.get("compiled_at"),
        )

    async def flush_cost_metrics(
        self,
        request: CostMetricsFlushRequest | str,
        run_id: str | None = None,
        stage: str | None = None,
        cost_tracker: Any | None = None,
    ) -> None:
        """
        Flush cost metrics to database.

        Accepts either the typed request object (preferred) or the legacy
        positional argument contract (poster_id, run_id, stage, cost_tracker).
        """
        flush_request = self._coerce_flush_request(
            request,
            run_id=run_id,
            stage=stage,
            cost_tracker=cost_tracker,
        )
        try:
            async with self.connection() as conn:
                await flush_request.cost_tracker.flush_to_db(
                    flush_request.poster_id,
                    flush_request.run_id,
                    flush_request.stage,
                    conn,
                )
            logger.info("Cost metrics flushed to database")
        except Exception as e:
            # Cost tracking failure shouldn't block enrichment - explicit business decision
            logger.error(f"Failed to flush cost metrics: {e}", exc_info=True)

    def _coerce_flush_request(
        self,
        request: CostMetricsFlushRequest | str,
        *,
        run_id: str | None,
        stage: str | None,
        cost_tracker: Any | None,
    ) -> CostMetricsFlushRequest:
        if isinstance(request, CostMetricsFlushRequest):
            return request
        if run_id is None or stage is None or cost_tracker is None:
            raise ValueError(
                "Legacy flush_cost_metrics contract requires run_id, stage, and cost_tracker"
            )
        return CostMetricsFlushRequest(
            poster_id=request,
            run_id=run_id,
            stage=stage,
            cost_tracker=cost_tracker,
        )

    async def mark_failed(self, poster_id: str, error_message: str) -> None:
        """
        Mark poster as failed in database.

        Truncates error message to 500 characters to fit database column.

        @param poster_id: UUID of poster
        @type poster_id: str
        @param error_message: Error description (truncated to 500 chars)
        @type error_message: str
        """
        truncated_message = error_message[:500]
        poster_query = """
            UPDATE posters
            SET status = 'failed', failed_reason = $2, updated_at = NOW()
            WHERE poster_id = $1
        """
        draft_query = """
            UPDATE poster_drafts
            SET status = $2,
                error_message = $3,
                updated_at = NOW()
            WHERE metadata->>'poster_id' = $1
        """

        await self.execute(poster_query, poster_id, truncated_message)
        await self.execute(draft_query, poster_id, DRAFT_STATUS_FAILED, truncated_message)
        logger.info(f"Marked poster_id={poster_id} as failed")
