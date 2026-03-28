from local_pulse.pipeline.enrichment.workflow.catalog import (
    PROJECTION_CLASSIFICATIONS,
    WORKFLOW_STEP_ORDER,
    WORKFLOW_STEPS,
    get_workflow_step,
)
from local_pulse.pipeline.enrichment.workflow.types import (
    ArtifactKind,
    CacheScope,
    MilestoneKey,
    SourceOfTruth,
    SubjectType,
)


def test_catalog_contains_expected_steps_in_order() -> None:
    assert WORKFLOW_STEP_ORDER[0] == "capture_source_snapshot"
    assert WORKFLOW_STEP_ORDER[-1] == "publish_compiled"
    assert tuple(WORKFLOW_STEPS) == WORKFLOW_STEP_ORDER


def test_run_provider_result_contract_is_explicit() -> None:
    step = get_workflow_step("run_provider_result")

    assert step.artifact_kind == ArtifactKind.PROVIDER_RESULT
    assert step.subject_type == SubjectType.POSTER_ENTITY_PROVIDER
    assert step.milestone_key == MilestoneKey.DEEP_ENRICHMENT
    assert step.advisory_cache_allowed is True
    assert step.cache_scope == CacheScope.PROVIDER
    assert step.negative_cache_allowed is False


def test_projection_writes_are_explicitly_classified() -> None:
    publication_steps = {step.step_key for step in WORKFLOW_STEPS.values() if not step.produces_artifact}
    assert publication_steps == {
        "publish_pre_enrichment",
        "publish_deep_enrichment",
        "publish_compiled",
    }

    table_map = {item.table_name: item.publication_step for item in PROJECTION_CLASSIFICATIONS}
    assert table_map["vision_analysis"] == "publish_pre_enrichment"
    assert table_map["events"] == "publish_compiled"
    assert table_map["entities"] == "publish_compiled"
    assert table_map["posters"] == "publish_compiled"
    assert table_map["entity_cache"] == "run_provider_result"


def test_projection_steps_are_not_semantic_sources_of_truth() -> None:
    for step_key in ("publish_pre_enrichment", "publish_deep_enrichment", "publish_compiled"):
        step = get_workflow_step(step_key)
        assert step.source_of_truth == SourceOfTruth.PROJECTION_PUBLICATION
        assert step.produces_artifact is False


def test_current_enrichment_writes_are_fully_classified() -> None:
    classified_tables = {item.table_name for item in PROJECTION_CLASSIFICATIONS}
    assert {"vision_analysis", "events", "entities", "posters", "entity_cache"} <= classified_tables
