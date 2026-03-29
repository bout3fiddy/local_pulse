from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from local_pulse.pipeline.enrichment.workflow.executor import (
    ArtifactComputation,
    GraphStepExecutor,
)
from local_pulse.pipeline.enrichment.workflow import StepKey, TargetSpec


@pytest.mark.asyncio
async def test_execute_artifact_step_accepts_precomputed_artifact_computation() -> None:
    repository = MagicMock()
    repository.record_step_attempt_started = AsyncMock(
        return_value=SimpleNamespace(attempt_id="attempt-1")
    )
    repository.create_or_load_artifact = AsyncMock(
        return_value=SimpleNamespace(
            artifact_id="artifact-1",
            payload_json={"events": []},
        )
    )
    repository.complete_step_attempt = AsyncMock()

    executor = GraphStepExecutor(
        repository=repository,
        target_spec=TargetSpec(),
        lineage_id="lineage-1",
    )

    result = await executor.execute_artifact_step(
        step_key=StepKey.EXTRACT_EVENT_SET,
        subject_key="poster-1",
        dependency_artifacts=[],
        computer=lambda: ArtifactComputation(payload_json={"events": []}),
        allow_reuse=False,
    )

    assert result.artifact.artifact_id == "artifact-1"
    repository.create_or_load_artifact.assert_awaited_once()
    repository.complete_step_attempt.assert_awaited_once_with(
        "attempt-1",
        status="succeeded",
        artifact_id="artifact-1",
        source_kind="fresh",
        source_artifact_id=None,
        metadata_json={},
    )
