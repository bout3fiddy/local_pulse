from __future__ import annotations

import logging
from dataclasses import dataclass

import asyncpg

from local_pulse.pipeline.enrichment.config import WorkerConfig, load_config
from local_pulse.pipeline.enrichment.services.enrichment_service import (
    EnrichmentService,
    PipelineResult,
)

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class LocalEnrichmentRunner:
    """
    Canonical entrypoint for "run enrichment for poster_id".

    Used by:
      - ingestion service (sync fallback when Pub/Sub is disabled)
      - enrichment worker service (Pub/Sub push handler)

    Responsibilities:
      - run the full pipeline
      - mark failures consistently
    """

    db_pool: asyncpg.Pool
    config: WorkerConfig
    _service: EnrichmentService | None = None

    def __post_init__(self) -> None:
        if self._service is None:
            self._service = EnrichmentService(self.db_pool, self.config)

    async def run(self, poster_id: str) -> PipelineResult:
        assert self._service is not None
        result = await self._service.run_pipeline(poster_id)

        if not result.success:
            await self._service.mark_failed_from_result(result)

        return result


def build_default_runner(db_pool: asyncpg.Pool) -> LocalEnrichmentRunner:
    """
    Convenience factory for services that already have a db_pool
    and want env/secret-backed config.
    """
    return LocalEnrichmentRunner(db_pool=db_pool, config=load_config())
