"""Absurd-backed runtime integration for graph-backed enrichment workflow execution."""

from __future__ import annotations

import asyncio
from typing import Any

from local_pulse.pipeline.enrichment.graph.models import LineageStatus
from local_pulse.pipeline.enrichment.workflow import TargetSpec
from local_pulse.pipeline.enrichment.workflow.planner import WorkflowPlanner
from local_pulse.pipeline.enrichment.workflow.runner import WorkflowRunner, WorkflowRunResult
from local_pulse.vendor.absurd_sdk import AsyncAbsurd

DEFAULT_ABSURD_QUEUE = "local_pulse_enrichment"
DEFAULT_CLAIM_TIMEOUT_SECONDS = 600


class WorkflowRuntime:
    """Spawn and execute graph-backed enrichment lineages through Absurd."""

    def __init__(
        self, *, db_pool: Any, config: Any, queue_name: str = DEFAULT_ABSURD_QUEUE
    ) -> None:
        self._runner = WorkflowRunner(db_pool=db_pool, config=config)
        self._planner: WorkflowPlanner = self._runner.planner
        self._absurd = AsyncAbsurd(config.database_url, queue_name=queue_name)
        self._queue_name = queue_name
        self._registered = False
        self._config = config
        self._init_lock = asyncio.Lock()

    @property
    def queue_name(self) -> str:
        return self._queue_name

    @property
    def runner(self) -> WorkflowRunner:
        return self._runner

    async def initialize(self) -> None:
        if self._registered:
            return
        async with self._init_lock:
            if self._registered:
                return
            await self._absurd.create_queue(self._queue_name)

            @self._absurd.register_task("run_poster_enrichment")
            async def _handle(params: dict[str, Any], _ctx: Any) -> dict[str, Any]:
                target_spec = self._planner.build_target_spec(params.get("target_spec"))
                result = await self._runner.run(
                    params["poster_id"],
                    target_spec=target_spec,
                    reason=params.get("reason", "absurd"),
                    lineage_id=params.get("lineage_id"),
                )
                if not result.success:
                    raise RuntimeError(result.final_error or "workflow execution failed")
                return result.to_dict()

            self._registered = True

    async def spawn(
        self,
        poster_id: str,
        *,
        target_spec: TargetSpec | None = None,
        reason: str = "enqueue",
    ) -> dict[str, Any]:
        await self.initialize()
        resolved_spec = target_spec or self._planner.build_target_spec()
        plan = await self._planner.ensure_lineage(
            poster_id=poster_id,
            target_spec=resolved_spec,
            reason=reason,
        )
        spawn = await self._absurd.spawn(
            "run_poster_enrichment",
            {
                "poster_id": poster_id,
                "lineage_id": plan.lineage.lineage_id,
                "target_spec": resolved_spec.to_dict(),
                "reason": reason,
            },
            idempotency_key=plan.spawn_idempotency_key,
        )
        task_id = str(spawn["task_id"])
        if plan.lineage.status not in (LineageStatus.SUCCEEDED, LineageStatus.FAILED):
            await self._runner.repository.update_lineage_status(
                plan.lineage.lineage_id,
                status=plan.lineage.status,
                absurd_task_id=task_id,
            )
        return {
            "task_id": task_id,
            "lineage_id": plan.lineage.lineage_id,
            "idempotency_key": plan.spawn_idempotency_key,
        }

    async def run_sync(
        self,
        poster_id: str,
        *,
        target_spec: TargetSpec | None = None,
        reason: str = "sync",
    ) -> WorkflowRunResult:
        await self.initialize()
        return await self._runner.run(poster_id, target_spec=target_spec, reason=reason)

    async def start_worker(self) -> None:
        await self.initialize()
        await self._absurd.start_worker(
            claim_timeout=DEFAULT_CLAIM_TIMEOUT_SECONDS,
            concurrency=max(1, int(self._config.batch_size)),
            batch_size=max(1, int(self._config.batch_size)),
            poll_interval=0.25,
        )

    def stop_worker(self) -> None:
        self._absurd.stop_worker()

    async def close(self) -> None:
        await self._absurd.close()
