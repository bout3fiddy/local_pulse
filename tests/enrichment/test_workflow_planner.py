from unittest.mock import AsyncMock, MagicMock

import pytest

from local_pulse.pipeline.enrichment.graph.models import EnrichmentLineage, LineageStatus
from local_pulse.pipeline.enrichment.workflow.planner import WorkflowPlanner
from local_pulse.pipeline.enrichment.workflow.spec import TargetSpec


def _make_lineage() -> EnrichmentLineage:
    return EnrichmentLineage(
        lineage_id="lineage-1",
        poster_id="poster-1",
        branch_key="default",
        parent_lineage_id=None,
        reason="spawn",
        target_spec_hash="hash-1",
        target_spec_json={"branch_key": "default"},
        status=LineageStatus.PENDING,
        absurd_task_id=None,
    )


def test_build_target_spec_defaults_when_payload_missing() -> None:
    planner = WorkflowPlanner(MagicMock())

    spec = planner.build_target_spec()

    assert isinstance(spec, TargetSpec)
    assert spec.branch_key == "default"


@pytest.mark.asyncio
async def test_ensure_lineage_returns_plan_with_spawn_identity() -> None:
    repository = MagicMock()
    repository.create_or_load_lineage = AsyncMock(return_value=_make_lineage())
    planner = WorkflowPlanner(repository)
    target_spec = TargetSpec()

    plan = await planner.ensure_lineage(
        poster_id="poster-1",
        target_spec=target_spec,
        reason="spawn",
    )

    assert plan.lineage.lineage_id == "lineage-1"
    assert plan.target_spec_hash == target_spec.target_spec_hash()
    assert len(plan.spawn_idempotency_key) == 64
    repository.create_or_load_lineage.assert_awaited_once_with(
        poster_id="poster-1",
        branch_key=target_spec.branch_key,
        parent_lineage_id=None,
        reason="spawn",
        target_spec_hash=target_spec.target_spec_hash(),
        target_spec_json=target_spec.to_dict(),
        status=LineageStatus.PENDING,
    )
