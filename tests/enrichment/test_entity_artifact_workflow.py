from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
import inspect

import pytest

from local_pulse.pipeline.enrichment.workflow.deep_enrichment_steps import (
    DeepEnrichmentWorkflow,
)
from local_pulse.pipeline.enrichment.workflow.executor import ArtifactComputation
from local_pulse.pipeline.enrichment.workflow.types import ArtifactSourceKind, StepKey


class _FakeDeepExecutor:
    def __init__(self) -> None:
        self.calls: list[tuple[StepKey, str, str | None]] = []

    async def execute_artifact_step(self, **kwargs):
        self.calls.append(
            (
                kwargs["step_key"],
                kwargs["subject_key"],
                kwargs.get("provider_name"),
            )
        )
        if kwargs["step_key"] == StepKey.RUN_PROVIDER_RESULT and kwargs.get("provider_name") == "soundcloud":
            raise RuntimeError("provider failed")
        computation = kwargs["computer"]()
        if inspect.isawaitable(computation):
            computation = await computation
        artifact = SimpleNamespace(
            artifact_id=f"{kwargs['step_key'].value}:{kwargs['subject_key']}",
            payload_json=computation.payload_json,
        )
        return SimpleNamespace(
            artifact=artifact,
            reused=False,
            step_revision_hash="rev-1",
            dependency_fingerprint="deps-1",
        )


class _DummyProviderRegistry:
    def get_providers_for(self, _entity_type: str):
        return [
            SimpleNamespace(provider_name="spotify"),
            SimpleNamespace(provider_name="soundcloud"),
        ]


class _DummyDeepProcessor:
    def __init__(self) -> None:
        self._provider_registry = _DummyProviderRegistry()
        self.stage_name = "deep"


@pytest.mark.asyncio
async def test_deep_enrichment_workflow_publishes_entity_set_and_tolerates_provider_failure() -> None:
    processor = _DummyDeepProcessor()
    executor = _FakeDeepExecutor()
    config = MagicMock()
    target_spec = MagicMock()
    target_spec.bypass_advisory_cache = False
    target_spec.update_current_without_promoted = False

    with (
        patch(
            "local_pulse.pipeline.enrichment.workflow.deep_enrichment_steps.build_deep_enrichment_processor",
            return_value=processor,
        ),
        patch(
            "local_pulse.pipeline.enrichment.workflow.deep_enrichment_steps.GraphStepExecutor",
            return_value=executor,
        ),
    ):
        workflow = DeepEnrichmentWorkflow(
            db_pool=MagicMock(),
            config=config,
            repository=MagicMock(),
            publication_service=MagicMock(),
            target_spec=target_spec,
            lineage_id="lineage-1",
        )
        workflow._rank_candidates = AsyncMock(
            return_value=ArtifactComputation(
                payload_json={
                    "entities": [
                        {
                            "name": "Artist",
                            "entity_type": "musical_performer",
                            "event_role": "headline",
                            "workflow_subject_key": "artist:1",
                        }
                    ]
                }
            )
        )
        workflow._build_provider_payload = MagicMock(return_value={"query": "Artist"})
        workflow._run_provider = AsyncMock(
            return_value=ArtifactComputation(
                payload_json={
                    "provider_name": "spotify",
                    "provider_data": {"followers": 10},
                    "description": "Artist bio",
                    "has_useful_content": True,
                }
            )
        )
        workflow._merge_entity = AsyncMock(
            return_value=ArtifactComputation(
                payload_json={
                    "entity": {
                        "name": "Artist",
                        "entity_type": "musical_performer",
                        "workflow_subject_key": "artist:1",
                    },
                    "has_usable_entity": True,
                }
            )
        )
        workflow._publish = AsyncMock()

        result = await workflow.run(
            poster_id="poster-1",
            source_snapshot=SimpleNamespace(payload_json={"poster_id": "poster-1", "location_hint": "Rome", "user_urls": []}),
            vision_result=SimpleNamespace(payload_json={"vision_result": {"entities": []}}),
            pre_bundle=SimpleNamespace(artifact_id="pre-1", payload_json={}),
    )

    assert result.entity_set.payload_json["entities"][0]["workflow_subject_key"] == "artist:1"
    workflow._publish.assert_awaited_once()
    assert executor.calls == [
        (StepKey.RANK_ENTITY_CANDIDATES, "poster-1", None),
        (StepKey.RUN_PROVIDER_RESULT, "artist:1:spotify", "spotify"),
        (StepKey.RUN_PROVIDER_RESULT, "artist:1:soundcloud", "soundcloud"),
        (StepKey.MERGE_RESOLVED_ENTITY, "artist:1", None),
        (StepKey.ASSEMBLE_ENTITY_SET, "poster-1", None),
    ]


@pytest.mark.asyncio
async def test_merge_entity_marks_payload_as_from_cache_when_all_provider_artifacts_are_reused() -> None:
    processor = _DummyDeepProcessor()
    processor._enrichment_runner = MagicMock()
    processor._enrichment_runner._initialize_enriched_state.return_value = (
        {
            "description": "",
            "soundcloud": {},
            "social_media": {},
            "google_places": {},
            "known_urls": {},
        },
        {},
    )
    processor._enrichment_runner._select_description.return_value = "Artist bio"
    processor._enrichment_runner._build_enriched_entity_payload.return_value = {
        "name": "Artist",
        "entity_type": "musical_performer",
        "workflow_subject_key": "artist:1",
        "from_cache": True,
    }
    processor._enrichment_runner._apply_provider_result = MagicMock()
    processor.entity_validator = MagicMock()
    processor.entity_validator.has_useful_content.return_value = True

    with patch(
        "local_pulse.pipeline.enrichment.workflow.deep_enrichment_steps.build_deep_enrichment_processor",
        return_value=processor,
    ):
        workflow = DeepEnrichmentWorkflow(
            db_pool=MagicMock(),
            config=MagicMock(),
            repository=MagicMock(),
            publication_service=MagicMock(),
            target_spec=MagicMock(),
            lineage_id="lineage-1",
        )

    candidate = {
        "name": "Artist",
        "entity_type": "musical_performer",
        "workflow_subject_key": "artist:1",
        "importance_score": 0.9,
    }
    provider_artifacts = [
        SimpleNamespace(
            source_kind=ArtifactSourceKind.REUSED_ARTIFACT,
            payload_json={
                "provider_name": "spotify",
                "provider_data": {"followers": 10},
                "description": "Artist bio",
            },
        )
    ]

    result = await workflow._merge_entity(candidate, provider_artifacts)

    assert result.payload_json["has_usable_entity"] is True
    assert result.payload_json["entity"]["from_cache"] is True
