"""Trigger enrichment pipeline for new posters."""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from typing import Any

import asyncpg

from apps.enrichment.utils.cost_calculator import get_global_cost_tracker
from apps.ingestion.core.cost_formatter import CostSummaryFormatter
from apps.ingestion.core.pubsub_publisher import publish_to_pubsub
from apps.shared.settings import settings

logger = logging.getLogger(__name__)

MAX_COST_SUMMARY_ROWS = 200


@dataclass(frozen=True)
class EnrichmentTrigger:
    """Trigger enrichment via Pub/Sub or synchronous local pipeline."""

    db_pool: asyncpg.Pool
    cost_formatter: CostSummaryFormatter
    pubsub_timeout: float

    async def trigger(self, poster_id: str) -> bool:
        if self._use_pubsub():
            return self._publish_to_pubsub(poster_id)
        return await self._run_sync_enrichment(poster_id)

    def _use_pubsub(self) -> bool:
        if not settings.gcp_project_id_raw:
            return False
        return bool(settings.enrichment_topic)

    def _publish_to_pubsub(self, poster_id: str) -> bool:
        message_id = publish_to_pubsub(poster_id, timeout_seconds=self.pubsub_timeout)
        if message_id:
            logger.info("Published to Pub/Sub: message_id=%s", message_id)
            return True
        logger.error("Failed to publish to Pub/Sub for poster %s", poster_id)
        return False

    async def _run_sync_enrichment(self, poster_id: str) -> bool:
        logger.info("Running enrichment pipeline for poster %s", poster_id)
        from apps.enrichment.compiler.pulse_compiler import PulseScriptCompiler
        from apps.enrichment.config import load_config
        from apps.enrichment.pre_enrichment import PreEnrichmentProcessor
        from apps.enrichment.repositories.poster_repository import PosterRepository

        try:
            enrichment_config = load_config()
            pre_processor = PreEnrichmentProcessor(self.db_pool, enrichment_config)
            pre_result = await pre_processor.process(poster_id)
            if not pre_result.success:
                logger.error("Pre-enrichment failed: %s", pre_result.error)
                await self._mark_poster_failed(
                    PosterRepository,
                    poster_id,
                    f"Pre-enrichment failed: {pre_result.error or 'unknown error'}",
                )
                return False

            logger.info("Pre-enrichment completed (%.2fs)", pre_result.processing_time)

            return await self._run_deep_enrichment(
                poster_id,
                enrichment_config,
                PulseScriptCompiler,
            )
        except Exception as exc:
            logger.error("Failed to run enrichment pipeline: %s", exc, exc_info=True)
            await self._mark_poster_failed(
                PosterRepository,
                poster_id,
                f"Enrichment pipeline failed: {exc}",
            )
            return False

    async def _run_deep_enrichment(
        self,
        poster_id: str,
        enrichment_config: Any,
        pulse_compiler_class: type,
    ) -> bool:
        from apps.enrichment.deep_enrichment import DeepEnrichmentProcessor
        from apps.enrichment.repositories.poster_repository import PosterRepository

        try:
            deep_processor = DeepEnrichmentProcessor(self.db_pool, enrichment_config)
            deep_result = await deep_processor.process(poster_id)
            if not deep_result.success:
                logger.error("Deep enrichment failed: %s", deep_result.error)
                await self._mark_poster_failed(
                    PosterRepository,
                    poster_id,
                    f"Deep enrichment failed: {deep_result.error or 'unknown error'}",
                )
                return False

            logger.info("Deep enrichment completed (%.2fs)", deep_result.processing_time)

            if not await self._run_pulse_compilation(
                poster_id,
                enrichment_config,
                pulse_compiler_class,
            ):
                await self._mark_poster_failed(
                    PosterRepository,
                    poster_id,
                    "Pulse compilation failed",
                )
                return False

            await self._log_cost_summary(poster_id)
            return True
        except Exception as exc:
            logger.error("Deep enrichment error: %s", exc, exc_info=True)
            await self._mark_poster_failed(
                PosterRepository,
                poster_id,
                f"Deep enrichment error: {exc}",
            )
            return False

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

    async def _run_pulse_compilation(
        self,
        poster_id: str,
        enrichment_config: Any,
        pulse_compiler_class: type,
    ) -> bool:
        try:
            compiler = pulse_compiler_class(self.db_pool, enrichment_config)
            compile_run_id = str(uuid.uuid4())
            compile_result = await compiler.compile(poster_id, run_id=compile_run_id)
            if compile_result.success:
                logger.info("Pulse compilation completed (%.2fs)", compile_result.processing_time)
                await self._flush_compile_costs(poster_id, compile_run_id)
                return True
            logger.error("Pulse compilation failed: %s", compile_result.error)
            return False
        except Exception as exc:
            logger.error("Pulse compilation error: %s", exc, exc_info=True)
            return False

    async def _flush_compile_costs(self, poster_id: str, run_id: str) -> None:
        try:
            cost_tracker = get_global_cost_tracker()
            async with self.db_pool.acquire() as conn:
                await cost_tracker.flush_to_db(poster_id, run_id, "compile", conn)
        except Exception as exc:
            # Cost metrics are non-critical; pipeline should continue even if metrics fail.
            logger.warning("Failed to flush compile cost metrics: %s", exc)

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
