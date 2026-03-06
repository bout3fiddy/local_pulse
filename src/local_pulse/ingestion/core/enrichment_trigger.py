"""Trigger enrichment pipeline for new posters."""

import logging
from dataclasses import dataclass
from typing import Any

import asyncpg

from local_pulse.ingestion.core.cost_formatter import CostSummaryFormatter
from local_pulse.ingestion.core.enrichment_status import fetch_poster_status
from local_pulse.shared.settings import settings

logger = logging.getLogger(__name__)

MAX_COST_SUMMARY_ROWS = 200


@dataclass(frozen=True)
class EnrichmentTrigger:
    """Trigger enrichment via Postgres job queue or synchronous local pipeline."""

    db_pool: asyncpg.Pool
    cost_formatter: CostSummaryFormatter

    async def trigger(self, poster_id: str) -> bool:
        if self._resolve_execution_policy() == "queue":
            return await self._enqueue_job(poster_id)
        return await self._run_sync_enrichment(poster_id)

    def _resolve_execution_policy(self) -> str:
        return "sync" if settings.local_mode else "queue"

    async def _enqueue_job(self, poster_id: str) -> bool:
        try:
            async with self.db_pool.acquire() as conn:
                await conn.execute(
                    """
                    INSERT INTO enrichment_jobs (poster_id)
                    VALUES ($1)
                    """,
                    poster_id,
                )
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
            await self._log_cost_summary(poster_id)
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

    async def _log_cost_summary(self, poster_id: str) -> None:
        try:
            async with self.db_pool.acquire() as conn:
                rows = await conn.fetch(
                    """
                    SELECT provider, model, operation, tokens_input, tokens_output, cost_usd, stage
                    FROM api_call_metrics
                    WHERE poster_id = $1
                    ORDER BY created_at
                    LIMIT $2
                    """,
                    poster_id,
                    MAX_COST_SUMMARY_ROWS,
                )

            if not rows:
                logger.info("No cost data found for poster %s", poster_id[:8])
                return

            for line in self.cost_formatter.format(rows):
                logger.info(line)
        except Exception as exc:
            # Cost summary logging should not fail the main pipeline.
            logger.warning("Failed to log cost summary: %s", exc)
