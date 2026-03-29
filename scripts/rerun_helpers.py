"""Shared helpers for rerun scripts."""

import asyncio

from local_pulse.pipeline.enrichment.workflow import TargetSpec
from local_pulse.pipeline.enrichment.workflow.runtime import WorkflowRuntime


async def rerun_one(
    runtime: WorkflowRuntime,
    spec: TargetSpec,
    poster_id: str,
    sem: asyncio.Semaphore,
    reason: str = "rerun",
) -> tuple[str, bool, str | None]:
    """Run a single poster through the workflow with concurrency control."""
    async with sem:
        print(f"  START  {poster_id}")
        result = await runtime.run_sync(poster_id, target_spec=spec, reason=reason)
        if result.success:
            print(f"  OK     {poster_id}")
            return poster_id, True, None
        print(f"  FAILED {poster_id}: {result.final_error}")
        return poster_id, False, result.final_error
