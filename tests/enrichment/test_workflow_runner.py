from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from local_pulse.pipeline.enrichment.graph.models import EnrichmentLineage, LineageStatus
from local_pulse.pipeline.enrichment.workflow.planner import WorkflowPlan
from local_pulse.pipeline.enrichment.workflow.runner import WorkflowRunner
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
        absurd_task_id="task-1",
    )


def _make_plan() -> WorkflowPlan:
    target_spec = TargetSpec()
    return WorkflowPlan(
        lineage=_make_lineage(),
        target_spec=target_spec,
        target_spec_hash=target_spec.target_spec_hash(),
        spawn_idempotency_key="idem-1",
    )


def _make_artifact(*, artifact_id: str, payload_json: dict[str, object]) -> MagicMock:
    artifact = MagicMock()
    artifact.artifact_id = artifact_id
    artifact.payload_json = payload_json
    return artifact


@pytest.mark.asyncio
async def test_run_executes_all_workflow_stages_and_marks_lineage_succeeded() -> None:
    repository = MagicMock()
    repository.update_lineage_status = AsyncMock()
    planner = MagicMock()
    planner.ensure_lineage = AsyncMock(return_value=_make_plan())
    pre_artifacts = SimpleNamespace(
        source_snapshot=_make_artifact(artifact_id="source-1", payload_json={"venue_data": {"city": "Rome"}}),
        vision_result=_make_artifact(
            artifact_id="vision-1",
            payload_json={"vision_result": {"events": [{"title": "Live set"}]}},
        ),
        context_document=_make_artifact(
            artifact_id="context-1",
            payload_json={"context_document": "Poster context"},
        ),
        pre_enrichment_bundle=_make_artifact(
            artifact_id="pre-1",
            payload_json={"is_safe": True},
        ),
    )
    deep_artifacts = SimpleNamespace(
        entity_set=_make_artifact(
            artifact_id="entity-set-1",
            payload_json={"entities": [{"workflow_subject_key": "artist:1"}]},
        )
    )

    with (
        patch("local_pulse.pipeline.enrichment.workflow.runner.EnrichmentGraphRepository", return_value=repository),
        patch("local_pulse.pipeline.enrichment.workflow.runner.SelectionService"),
        patch("local_pulse.pipeline.enrichment.workflow.runner.PublicationService"),
        patch("local_pulse.pipeline.enrichment.workflow.runner.WorkflowPlanner", return_value=planner),
        patch("local_pulse.pipeline.enrichment.workflow.runner.PreEnrichmentWorkflow") as pre_cls,
        patch("local_pulse.pipeline.enrichment.workflow.runner.DeepEnrichmentWorkflow") as deep_cls,
        patch("local_pulse.pipeline.enrichment.workflow.runner.CompileWorkflow") as compile_cls,
    ):
        pre_cls.return_value.run = AsyncMock(return_value=pre_artifacts)
        deep_cls.return_value.run = AsyncMock(return_value=deep_artifacts)
        compile_cls.return_value.run = AsyncMock(return_value=_make_artifact(artifact_id="compile-1", payload_json={}))

        runner = WorkflowRunner(db_pool=MagicMock(), config=MagicMock())
        result = await runner.run("poster-1", reason="test")

    assert result.success is True
    assert result.rejected is False
    repository.update_lineage_status.assert_any_await(
        "lineage-1",
        status=LineageStatus.RUNNING,
    )
    repository.update_lineage_status.assert_any_await(
        "lineage-1",
        status=LineageStatus.SUCCEEDED,
    )
    pre_cls.return_value.run.assert_awaited_once_with("poster-1")
    deep_cls.return_value.run.assert_awaited_once()
    compile_cls.return_value.run.assert_awaited_once()


@pytest.mark.asyncio
async def test_run_returns_rejected_without_running_downstream_stages() -> None:
    repository = MagicMock()
    repository.update_lineage_status = AsyncMock()
    planner = MagicMock()
    planner.ensure_lineage = AsyncMock(return_value=_make_plan())
    pre_artifacts = SimpleNamespace(
        source_snapshot=_make_artifact(artifact_id="source-1", payload_json={}),
        vision_result=_make_artifact(artifact_id="vision-1", payload_json={"vision_result": {}}),
        context_document=None,
        pre_enrichment_bundle=_make_artifact(
            artifact_id="pre-1",
            payload_json={"is_safe": False},
        ),
    )

    with (
        patch("local_pulse.pipeline.enrichment.workflow.runner.EnrichmentGraphRepository", return_value=repository),
        patch("local_pulse.pipeline.enrichment.workflow.runner.SelectionService"),
        patch("local_pulse.pipeline.enrichment.workflow.runner.PublicationService"),
        patch("local_pulse.pipeline.enrichment.workflow.runner.WorkflowPlanner", return_value=planner),
        patch("local_pulse.pipeline.enrichment.workflow.runner.PreEnrichmentWorkflow") as pre_cls,
        patch("local_pulse.pipeline.enrichment.workflow.runner.DeepEnrichmentWorkflow") as deep_cls,
        patch("local_pulse.pipeline.enrichment.workflow.runner.CompileWorkflow") as compile_cls,
    ):
        pre_cls.return_value.run = AsyncMock(return_value=pre_artifacts)

        runner = WorkflowRunner(db_pool=MagicMock(), config=MagicMock())
        result = await runner.run("poster-1", reason="test")

    assert result.success is True
    assert result.rejected is True
    deep_cls.return_value.run.assert_not_called()
    compile_cls.return_value.run.assert_not_called()
    repository.update_lineage_status.assert_any_await(
        "lineage-1",
        status=LineageStatus.SUCCEEDED,
    )


@pytest.mark.asyncio
async def test_run_marks_lineage_failed_when_stage_raises() -> None:
    repository = MagicMock()
    repository.update_lineage_status = AsyncMock()
    planner = MagicMock()
    planner.ensure_lineage = AsyncMock(return_value=_make_plan())

    with (
        patch("local_pulse.pipeline.enrichment.workflow.runner.EnrichmentGraphRepository", return_value=repository),
        patch("local_pulse.pipeline.enrichment.workflow.runner.SelectionService"),
        patch("local_pulse.pipeline.enrichment.workflow.runner.PublicationService"),
        patch("local_pulse.pipeline.enrichment.workflow.runner.WorkflowPlanner", return_value=planner),
        patch("local_pulse.pipeline.enrichment.workflow.runner.PreEnrichmentWorkflow") as pre_cls,
    ):
        pre_cls.return_value.run = AsyncMock(side_effect=RuntimeError("vision failed"))

        runner = WorkflowRunner(db_pool=MagicMock(), config=MagicMock())
        result = await runner.run("poster-1", reason="test")

    assert result.success is False
    assert result.final_error == "vision failed"
    repository.update_lineage_status.assert_any_await(
        "lineage-1",
        status=LineageStatus.FAILED,
    )


@pytest.mark.asyncio
async def test_run_with_explicit_lineage_id_skips_ensure_lineage() -> None:
    """When lineage_id is provided, runner must skip ensure_lineage to avoid divergence."""
    repository = MagicMock()
    repository.update_lineage_status = AsyncMock()
    planner = MagicMock()
    planner.ensure_lineage = AsyncMock()
    pre_artifacts = SimpleNamespace(
        source_snapshot=_make_artifact(artifact_id="source-1", payload_json={"venue_data": {"city": "Rome"}}),
        vision_result=_make_artifact(
            artifact_id="vision-1",
            payload_json={"vision_result": {"events": [{"title": "Live set"}]}},
        ),
        context_document=_make_artifact(
            artifact_id="context-1",
            payload_json={"context_document": "Poster context"},
        ),
        pre_enrichment_bundle=_make_artifact(
            artifact_id="pre-1",
            payload_json={"is_safe": True},
        ),
    )
    deep_artifacts = SimpleNamespace(
        entity_set=_make_artifact(
            artifact_id="entity-set-1",
            payload_json={"entities": [{"workflow_subject_key": "artist:1"}]},
        )
    )

    with (
        patch("local_pulse.pipeline.enrichment.workflow.runner.EnrichmentGraphRepository", return_value=repository),
        patch("local_pulse.pipeline.enrichment.workflow.runner.SelectionService"),
        patch("local_pulse.pipeline.enrichment.workflow.runner.PublicationService"),
        patch("local_pulse.pipeline.enrichment.workflow.runner.WorkflowPlanner", return_value=planner),
        patch("local_pulse.pipeline.enrichment.workflow.runner.PreEnrichmentWorkflow") as pre_cls,
        patch("local_pulse.pipeline.enrichment.workflow.runner.DeepEnrichmentWorkflow") as deep_cls,
        patch("local_pulse.pipeline.enrichment.workflow.runner.CompileWorkflow") as compile_cls,
    ):
        pre_cls.return_value.run = AsyncMock(return_value=pre_artifacts)
        deep_cls.return_value.run = AsyncMock(return_value=deep_artifacts)
        compile_cls.return_value.run = AsyncMock(return_value=_make_artifact(artifact_id="compile-1", payload_json={}))

        runner = WorkflowRunner(db_pool=MagicMock(), config=MagicMock())
        result = await runner.run("poster-1", reason="test", lineage_id="explicit-lineage-42")

    assert result.success is True
    assert result.lineage_id == "explicit-lineage-42"
    planner.ensure_lineage.assert_not_awaited()
    repository.update_lineage_status.assert_any_await(
        "explicit-lineage-42",
        status=LineageStatus.RUNNING,
    )
