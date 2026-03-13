"""Trigger enrichment pipeline for new posters.

Also contains shared poster-status query primitives for enrichment trigger
and polling (consolidated from enrichment_status.py).
"""

import logging
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Literal

import asyncpg

from local_pulse.pipeline.enrichment.job_queue import SQL_ENQUEUE
from local_pulse.shared.settings import settings

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Poster-status query primitives (formerly enrichment_status.py)
# ---------------------------------------------------------------------------

POSTER_STATUS_QUERY = "SELECT status FROM posters WHERE poster_id = $1 LIMIT 1"
ENRICHMENT_COMPLETION_STATUSES: frozenset[str] = frozenset(
    {"pending_enrichment", "enriched", "compiled"}
)


async def fetch_poster_status(conn: asyncpg.Connection, poster_id: str) -> str | None:
    row = await conn.fetchrow(POSTER_STATUS_QUERY, poster_id)
    if row is None:
        return None

    status = row.get("status") if isinstance(row, Mapping) else row["status"]
    return str(status) if status is not None else None


def is_enrichment_completion_status(status: str | None) -> bool:
    return status in ENRICHMENT_COMPLETION_STATUSES


# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class EnrichmentTrigger:
    """Trigger enrichment via Postgres job queue or synchronous local pipeline."""

    db_pool: asyncpg.Pool

    async def trigger(self, poster_id: str) -> bool:
        if self._resolve_execution_policy() == "queue":
            return await self._enqueue_job(poster_id)
        return await self._run_sync_enrichment(poster_id)

    def _resolve_execution_policy(self) -> Literal["sync", "queue"]:
        return "sync" if settings.local_mode else "queue"

    async def _enqueue_job(self, poster_id: str) -> bool:
        try:
            async with self.db_pool.acquire() as conn:
                await conn.fetchval(SQL_ENQUEUE, poster_id)
            logger.info("Enqueued enrichment job for poster %s", poster_id)
            return True
        except Exception as exc:
            logger.error("Failed to enqueue enrichment job for poster %s: %s", poster_id, exc)
            return False

    async def _run_sync_enrichment(self, poster_id: str) -> bool:
        logger.info("Running enrichment pipeline for poster %s", poster_id)
        from local_pulse.pipeline.enrichment.local_runner import build_default_runner
        from local_pulse.pipeline.enrichment.repositories.poster_repository import PosterRepository

        try:
            runner = build_default_runner(self.db_pool)
            result = await runner.run(poster_id)
            if not result.success:
                logger.error("Enrichment pipeline failed: %s", result.final_error)
                return False
            return True
        except Exception as exc:
            await self._report_sync_failure(
                poster_repo_class=PosterRepository,
                poster_id=poster_id,
                error_message=self._build_failure_message(exc),
                error=exc,
            )
            return False

    @staticmethod
    def _build_failure_message(error: Exception) -> str:
        return f"Enrichment pipeline failed: {error}"

    async def _report_sync_failure(
        self,
        poster_repo_class: type[Any],
        poster_id: str,
        error_message: str,
        error: Exception,
    ) -> None:
        current_status = await self._fetch_poster_status_for_failure(poster_id)
        logger.error(
            "Failed to run enrichment pipeline for poster %s (status=%s): %s",
            poster_id,
            current_status,
            error,
            exc_info=True,
        )
        await self._mark_poster_failed(
            poster_repo_class,
            poster_id,
            error_message,
        )

    async def _fetch_poster_status_for_failure(self, poster_id: str) -> str | None:
        try:
            async with self.db_pool.acquire() as conn:
                return await fetch_poster_status(conn, poster_id)
        except Exception as exc:
            logger.warning(
                "Failed to fetch poster status for failure report (poster_id=%s): %s",
                poster_id,
                exc,
                exc_info=True,
            )
            return None

    async def _mark_poster_failed(
        self,
        poster_repo_class: type,
        poster_id: str,
        error_message: str,
    ) -> None:
        try:
            repo = poster_repo_class(self.db_pool)
            await repo.mark_failed(poster_id, error_message)
        except Exception as exc:
            logger.warning(
                "Failed to mark poster_id=%s as failed: %s",
                poster_id,
                exc,
                exc_info=True,
            )
