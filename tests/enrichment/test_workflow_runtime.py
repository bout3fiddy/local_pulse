from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest


@pytest.mark.asyncio
async def test_spawn_attaches_absurd_task_id_without_clobbering_status() -> None:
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
    repository.attach_absurd_task_id = AsyncMock()
    runtime._runner = SimpleNamespace(repository=repository, planner=planner)

    task_uuid = uuid4()
    runtime._absurd = SimpleNamespace(
        spawn=AsyncMock(return_value={"task_id": task_uuid, "run_id": uuid4(), "attempt": 1})
    )

    result = await runtime.spawn("poster-1", reason="test")

    repository.attach_absurd_task_id.assert_awaited_once_with(
        "lineage-1", str(task_uuid)
    )
    assert result["task_id"] == str(task_uuid)
    assert result["lineage_id"] == "lineage-1"
    assert result["idempotency_key"] == "poster:default:hash"


@pytest.mark.asyncio
async def test_handle_passes_lineage_id_to_runner() -> None:
    """Verify the Absurd task handler reuses the spawn-resolved lineage_id."""
    from local_pulse.pipeline.enrichment.workflow.runtime import WorkflowRuntime

    runtime = WorkflowRuntime(
        db_pool=MagicMock(),
        config=SimpleNamespace(database_url="postgresql://example", batch_size=1),
    )

    runner = MagicMock()
    run_result = MagicMock()
    run_result.success = True
    run_result.final_error = None
    run_result.to_dict.return_value = {"success": True}
    runner.run = AsyncMock(return_value=run_result)
    runtime._runner = runner

    planner = MagicMock()
    planner.build_target_spec.return_value = SimpleNamespace(to_dict=lambda: {"branch_key": "default"})
    runtime._planner = planner

    # Simulate registering the handler by calling initialize
    captured_handler = None
    absurd = MagicMock()

    def fake_register(task_name, **_kwargs):
        def decorator(fn):
            nonlocal captured_handler
            captured_handler = fn
            return fn
        return decorator

    absurd.register_task = fake_register
    absurd.create_queue = AsyncMock()
    runtime._absurd = absurd

    await runtime.initialize()
    assert captured_handler is not None

    params = {
        "poster_id": "poster-1",
        "lineage_id": "lineage-from-spawn",
        "target_spec": {"branch_key": "default"},
        "reason": "absurd",
    }
    await captured_handler(params, None)

    runner.run.assert_awaited_once()
    call_kwargs = runner.run.call_args
    assert call_kwargs.kwargs.get("lineage_id") == "lineage-from-spawn"
