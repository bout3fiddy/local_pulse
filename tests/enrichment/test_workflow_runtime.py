from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest


@pytest.mark.asyncio
async def test_spawn_stringifies_absurd_task_id_before_persisting() -> None:
    from local_pulse.pipeline.enrichment.graph import LineageStatus
    from local_pulse.pipeline.enrichment.workflow.runtime import WorkflowRuntime

    runtime = WorkflowRuntime(
        db_pool=MagicMock(),
        config=SimpleNamespace(database_url="postgresql://example", batch_size=1),
    )
    runtime.initialize = AsyncMock()

    planner = MagicMock()
    planner.build_target_spec.return_value = SimpleNamespace(to_dict=lambda: {"branch_key": "default"})
    plan = SimpleNamespace(
        lineage=SimpleNamespace(
            lineage_id="lineage-1",
            status=LineageStatus.PENDING,
        ),
        spawn_idempotency_key="poster:default:hash",
    )
    planner.ensure_lineage = AsyncMock(return_value=plan)
    runtime._planner = planner

    repository = MagicMock()
    repository.update_lineage_status = AsyncMock()
    runtime._runner = SimpleNamespace(repository=repository, planner=planner)

    task_uuid = uuid4()
    runtime._absurd = SimpleNamespace(
        spawn=AsyncMock(return_value={"task_id": task_uuid, "run_id": uuid4(), "attempt": 1})
    )

    result = await runtime.spawn("poster-1", reason="test")

    repository.update_lineage_status.assert_awaited_once_with(
        "lineage-1",
        status=LineageStatus.PENDING,
        absurd_task_id=str(task_uuid),
    )
    assert result["task_id"] == str(task_uuid)
    assert result["lineage_id"] == "lineage-1"
    assert result["idempotency_key"] == "poster:default:hash"
