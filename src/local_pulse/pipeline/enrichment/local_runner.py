import logging
from dataclasses import dataclass

import asyncpg

from local_pulse.pipeline.enrichment.config import WorkerConfig, load_config
from local_pulse.pipeline.enrichment.repositories.poster_repository import PosterRepository
from local_pulse.pipeline.enrichment.workflow.runner import WorkflowRunResult
from local_pulse.pipeline.enrichment.workflow.runtime import WorkflowRuntime

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class LocalEnrichmentRunner:
    """
    Canonical entrypoint for "run enrichment for poster_id".

    Used by:
      - ingestion service (sync fallback when Pub/Sub is disabled)
      - enrichment worker service (Pub/Sub push handler)

    Responsibilities:
      - run the graph-backed workflow locally
      - spawn Absurd tasks with stable idempotency
      - mark failures consistently for sync execution
    """

    db_pool: asyncpg.Pool
    config: WorkerConfig
    _runtime: WorkflowRuntime | None = None

    def __post_init__(self) -> None:
        if self._runtime is None:
            self._runtime = WorkflowRuntime(db_pool=self.db_pool, config=self.config)

    @property
    def runtime(self) -> WorkflowRuntime:
        assert self._runtime is not None
        return self._runtime

    async def run(self, poster_id: str) -> WorkflowRunResult:
        result = await self.runtime.run_sync(poster_id, reason="local_runner")

        if not result.success:
            await PosterRepository(self.db_pool).mark_failed(
                poster_id,
                result.final_error or "workflow execution failed",
            )

        return result

    async def spawn(self, poster_id: str, *, reason: str = "enqueue") -> dict[str, str]:
        result = await self.runtime.spawn(poster_id, reason=reason)
        return {
            "task_id": str(result["task_id"]),
            "lineage_id": str(result["lineage_id"]),
        }


def build_default_runner(db_pool: asyncpg.Pool) -> LocalEnrichmentRunner:
    """
    Convenience factory for services that already have a db_pool
    and want env/secret-backed config.
    """
    return LocalEnrichmentRunner(db_pool=db_pool, config=load_config())
