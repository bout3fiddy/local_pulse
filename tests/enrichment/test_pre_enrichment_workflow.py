from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
import inspect

import pytest

from local_pulse.pipeline.enrichment.workflow.pre_enrichment_steps import (
    PreEnrichmentWorkflow,
)
from local_pulse.pipeline.enrichment.workflow.types import StepKey


class _FakeStepExecutor:
    def __init__(self) -> None:
        self.calls: list[StepKey] = []
        self._lineage_id = "lineage-1"

    async def execute_artifact_step(self, **kwargs):
        self.calls.append(kwargs["step_key"])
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


class _DummyContentModerator:
    def __init__(self, *, is_safe: bool) -> None:
        self._is_safe = is_safe

    def check(self, _vision_result):
        return SimpleNamespace(
            is_safe=self._is_safe,
            rejection_reason=None if self._is_safe else "policy",
            rejection_details=None if self._is_safe else "unsafe",
        )


class _DummyPreProcessor:
    def __init__(self, *, is_safe: bool) -> None:
        self.stage_name = "pre"
        self.event_repo = MagicMock()
        self.venue_resolver = MagicMock()
        self.organizer_storage = MagicMock()
        self.content_moderator = _DummyContentModerator(is_safe=is_safe)

    async def _load_metadata(self, poster_id: str):
        return {
            "poster_id": poster_id,
            "website_url": "https://club.example.com",
            "user_provided_urls": ["https://tickets.example.com"],
            "extra_context": "Doors at 23:00",
            "location_hint": "Rome",
            "venue_data": {"name": "Warehouse"},
        }

    def _flatten_urls(self, value):
        return list(value or [])

    async def _run_initial_scrape_stage(self, *, context, poster_text):
        assert context.poster_id
        assert poster_text == "Doors at 23:00"
        return "scraped content", "event page"

    async def _run_organizer_agent_analysis(self, *, metadata, scraped_content, poster_id, run_id, stage):
        assert metadata["poster_id"] == poster_id
        assert scraped_content == "scraped content"
        assert run_id == f"vision:{poster_id}"
        assert stage == self.stage_name
        return (
            {
                "events": [{"title": "Night Shift", "schedule": ["Saturday"]}],
                "entities": [{"name": "Warehouse", "entity_type": "venue"}],
                "poster_text": "Night Shift",
                "vision_context": {"event_type": "club_night"},
            },
            None,
            1.5,
        )

    async def _retry_scrape_with_vision_text(self, **_kwargs):
        return "retry scraped", "retry event page"

    def _build_context_doc(self, **_kwargs):
        return "Context document"

    async def _resolve_venue_pipeline(self, **_kwargs):
        return {"name": "Warehouse"}, {"city": "Rome"}


@pytest.mark.asyncio
async def test_pre_enrichment_workflow_runs_safe_path_and_publishes_bundle() -> None:
    processor = _DummyPreProcessor(is_safe=True)
    executor = _FakeStepExecutor()
    publisher = MagicMock()
    publisher.publish = AsyncMock()
    config = MagicMock()
    config.multimodal_model = "vision-v1"

    with (
        patch(
            "local_pulse.pipeline.enrichment.workflow.pre_enrichment_steps.build_pre_enrichment_processor",
            return_value=processor,
        ),
        patch(
            "local_pulse.pipeline.enrichment.workflow.pre_enrichment_steps.GraphStepExecutor",
            return_value=executor,
        ),
        patch(
            "local_pulse.pipeline.enrichment.workflow.pre_enrichment_steps.PreEnrichmentPublisher",
            return_value=publisher,
        ),
    ):
        workflow = PreEnrichmentWorkflow(
            db_pool=MagicMock(),
            config=config,
            repository=MagicMock(),
            publication_service=MagicMock(),
            target_spec=MagicMock(),
            lineage_id="lineage-1",
        )
        result = await workflow.run("poster-1")

    assert result.pre_enrichment_bundle.payload_json["is_safe"] is True
    assert result.context_document.payload_json["context_document"] == "Context document"
    assert result.venue_resolution.payload_json["venue_data"]["city"] == "Rome"
    assert executor.calls == [
        StepKey.CAPTURE_SOURCE_SNAPSHOT,
        StepKey.BUILD_SCRAPE_BUNDLE,
        StepKey.RUN_ORGANIZER_AGENT,
        StepKey.RUN_MODERATION,
        StepKey.EXTRACT_EVENT_SET,
        StepKey.BUILD_CONTEXT_DOCUMENT,
        StepKey.RESOLVE_VENUE,
        StepKey.ASSEMBLE_PRE_ENRICHMENT_BUNDLE,
    ]
    publisher.publish.assert_awaited_once()
    publish_kwargs = publisher.publish.await_args.kwargs
    assert publish_kwargs["poster_id"] == "poster-1"
    assert publish_kwargs["bundle_artifact"].payload_json["events"][0]["title"] == "Night Shift"


@pytest.mark.asyncio
async def test_pre_enrichment_workflow_persists_rejected_bundle_without_safe_only_steps() -> None:
    processor = _DummyPreProcessor(is_safe=False)
    executor = _FakeStepExecutor()
    publisher = MagicMock()
    publisher.publish = AsyncMock()
    config = MagicMock()
    config.multimodal_model = "vision-v1"

    with (
        patch(
            "local_pulse.pipeline.enrichment.workflow.pre_enrichment_steps.build_pre_enrichment_processor",
            return_value=processor,
        ),
        patch(
            "local_pulse.pipeline.enrichment.workflow.pre_enrichment_steps.GraphStepExecutor",
            return_value=executor,
        ),
        patch(
            "local_pulse.pipeline.enrichment.workflow.pre_enrichment_steps.PreEnrichmentPublisher",
            return_value=publisher,
        ),
    ):
        workflow = PreEnrichmentWorkflow(
            db_pool=MagicMock(),
            config=config,
            repository=MagicMock(),
            publication_service=MagicMock(),
            target_spec=MagicMock(),
            lineage_id="lineage-1",
        )
        result = await workflow.run("poster-1")

    assert result.event_set is None
    assert result.context_document is None
    assert result.venue_resolution is None
    assert result.pre_enrichment_bundle.payload_json["is_safe"] is False
    assert executor.calls == [
        StepKey.CAPTURE_SOURCE_SNAPSHOT,
        StepKey.BUILD_SCRAPE_BUNDLE,
        StepKey.RUN_ORGANIZER_AGENT,
        StepKey.RUN_MODERATION,
        StepKey.ASSEMBLE_PRE_ENRICHMENT_BUNDLE,
    ]
    publisher.publish.assert_awaited_once()
