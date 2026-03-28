"""Workflow step catalog and mutable-projection classifications."""

from __future__ import annotations

from local_pulse.pipeline.enrichment.workflow.types import (
    ArtifactKind,
    CacheScope,
    MilestoneKey,
    ProjectionClassification,
    QualityState,
    SourceOfTruth,
    SubjectType,
    WorkflowStep,
)

WORKFLOW_STEP_ORDER: tuple[str, ...] = (
    "capture_source_snapshot",
    "build_scrape_bundle",
    "run_vision",
    "run_moderation",
    "extract_event_set",
    "build_context_document",
    "resolve_venue",
    "assemble_pre_enrichment_bundle",
    "publish_pre_enrichment",
    "rank_entity_candidates",
    "run_provider_result",
    "merge_resolved_entity",
    "assemble_entity_set",
    "publish_deep_enrichment",
    "run_copywriter",
    "publish_compiled",
)

WORKFLOW_STEPS: dict[str, WorkflowStep] = {
    "capture_source_snapshot": WorkflowStep(
        step_key="capture_source_snapshot",
        artifact_kind=ArtifactKind.SOURCE_SNAPSHOT,
        subject_type=SubjectType.POSTER,
        milestone_key=MilestoneKey.PRE_ENRICHMENT,
        source_tables=("posters",),
        notes=(
            "Captures mutable poster metadata as the immutable lineage root.",
            "Projection tables are not semantic sources of truth.",
        ),
        semantic_inputs=("source_snapshot_revision", "ingestion_contract_revision"),
    ),
    "build_scrape_bundle": WorkflowStep(
        step_key="build_scrape_bundle",
        artifact_kind=ArtifactKind.SCRAPE_BUNDLE,
        subject_type=SubjectType.POSTER,
        milestone_key=MilestoneKey.PRE_ENRICHMENT,
        dependency_step_keys=("capture_source_snapshot",),
        semantic_inputs=("scraper_revision", "scraper_model", "scraper_schema_revision"),
        source_tables=("posters",),
    ),
    "run_vision": WorkflowStep(
        step_key="run_vision",
        artifact_kind=ArtifactKind.VISION_RESULT,
        subject_type=SubjectType.POSTER,
        milestone_key=MilestoneKey.PRE_ENRICHMENT,
        dependency_step_keys=("capture_source_snapshot", "build_scrape_bundle"),
        semantic_inputs=("vision_prompt_revision", "vision_model_contract"),
        source_tables=("posters",),
    ),
    "run_moderation": WorkflowStep(
        step_key="run_moderation",
        artifact_kind=ArtifactKind.MODERATION_RESULT,
        subject_type=SubjectType.POSTER,
        milestone_key=MilestoneKey.PRE_ENRICHMENT,
        dependency_step_keys=("run_vision",),
        semantic_inputs=("moderation_policy_revision",),
        reusable_quality_states=(QualityState.SUCCESS, QualityState.REJECTED),
    ),
    "extract_event_set": WorkflowStep(
        step_key="extract_event_set",
        artifact_kind=ArtifactKind.EVENT_SET,
        subject_type=SubjectType.POSTER,
        milestone_key=MilestoneKey.PRE_ENRICHMENT,
        dependency_step_keys=("run_vision",),
        semantic_inputs=("event_extraction_revision", "date_parser_revision"),
    ),
    "build_context_document": WorkflowStep(
        step_key="build_context_document",
        artifact_kind=ArtifactKind.CONTEXT_DOCUMENT,
        subject_type=SubjectType.POSTER,
        milestone_key=MilestoneKey.PRE_ENRICHMENT,
        dependency_step_keys=("run_vision", "build_scrape_bundle", "extract_event_set"),
        semantic_inputs=("context_builder_revision",),
    ),
    "resolve_venue": WorkflowStep(
        step_key="resolve_venue",
        artifact_kind=ArtifactKind.VENUE_RESOLUTION,
        subject_type=SubjectType.POSTER,
        milestone_key=MilestoneKey.PRE_ENRICHMENT,
        dependency_step_keys=("run_vision", "capture_source_snapshot"),
        semantic_inputs=("venue_resolution_revision",),
        advisory_cache_allowed=False,
    ),
    "assemble_pre_enrichment_bundle": WorkflowStep(
        step_key="assemble_pre_enrichment_bundle",
        artifact_kind=ArtifactKind.PRE_ENRICHMENT_BUNDLE,
        subject_type=SubjectType.POSTER,
        milestone_key=MilestoneKey.PRE_ENRICHMENT,
        dependency_step_keys=(
            "run_vision",
            "run_moderation",
            "extract_event_set",
            "build_context_document",
            "resolve_venue",
        ),
        semantic_inputs=("pre_enrichment_bundle_revision",),
    ),
    "publish_pre_enrichment": WorkflowStep(
        step_key="publish_pre_enrichment",
        artifact_kind=None,
        subject_type=SubjectType.POSTER,
        milestone_key=MilestoneKey.PRE_ENRICHMENT,
        dependency_step_keys=("assemble_pre_enrichment_bundle",),
        source_of_truth=SourceOfTruth.PROJECTION,
        projection_tables=("vision_analysis", "events", "entities", "posters"),
        notes=("Projection writes are replay-safe and idempotent.",),
    ),
    "rank_entity_candidates": WorkflowStep(
        step_key="rank_entity_candidates",
        artifact_kind=ArtifactKind.ENTITY_CANDIDATE_SET,
        subject_type=SubjectType.POSTER,
        milestone_key=MilestoneKey.DEEP_ENRICHMENT,
        dependency_step_keys=("assemble_pre_enrichment_bundle",),
        semantic_inputs=("entity_ranker_revision", "title_filter_revision"),
    ),
    "run_provider_result": WorkflowStep(
        step_key="run_provider_result",
        artifact_kind=ArtifactKind.PROVIDER_RESULT,
        subject_type=SubjectType.POSTER_ENTITY_PROVIDER,
        milestone_key=MilestoneKey.DEEP_ENRICHMENT,
        dependency_step_keys=("rank_entity_candidates", "build_context_document"),
        advisory_cache_allowed=True,
        cache_scope=CacheScope.PROVIDER,
        negative_cache_allowed=False,
        semantic_inputs=(
            "provider_contract_revision",
            "provider_matcher_revision",
            "provider_scorer_revision",
            "cache_namespace_hash",
        ),
        reusable_quality_states=(QualityState.SUCCESS,),
    ),
    "merge_resolved_entity": WorkflowStep(
        step_key="merge_resolved_entity",
        artifact_kind=ArtifactKind.RESOLVED_ENTITY,
        subject_type=SubjectType.POSTER_ENTITY,
        milestone_key=MilestoneKey.DEEP_ENRICHMENT,
        dependency_step_keys=("rank_entity_candidates", "run_provider_result"),
        semantic_inputs=("entity_validator_revision", "entity_merge_revision"),
        reusable_quality_states=(QualityState.SUCCESS,),
    ),
    "assemble_entity_set": WorkflowStep(
        step_key="assemble_entity_set",
        artifact_kind=ArtifactKind.ENTITY_SET,
        subject_type=SubjectType.POSTER,
        milestone_key=MilestoneKey.DEEP_ENRICHMENT,
        dependency_step_keys=("merge_resolved_entity",),
        semantic_inputs=("entity_set_revision",),
    ),
    "publish_deep_enrichment": WorkflowStep(
        step_key="publish_deep_enrichment",
        artifact_kind=None,
        subject_type=SubjectType.POSTER,
        milestone_key=MilestoneKey.DEEP_ENRICHMENT,
        dependency_step_keys=("assemble_entity_set",),
        source_of_truth=SourceOfTruth.PROJECTION,
        projection_tables=("entities", "posters"),
    ),
    "run_copywriter": WorkflowStep(
        step_key="run_copywriter",
        artifact_kind=ArtifactKind.COPYWRITER_OUTPUT,
        subject_type=SubjectType.POSTER,
        milestone_key=MilestoneKey.COMPILED,
        dependency_step_keys=("build_context_document", "assemble_entity_set"),
        semantic_inputs=("copywriter_prompt_revision", "copywriter_schema_revision"),
    ),
    "publish_compiled": WorkflowStep(
        step_key="publish_compiled",
        artifact_kind=None,
        subject_type=SubjectType.POSTER,
        milestone_key=MilestoneKey.COMPILED,
        dependency_step_keys=("run_copywriter",),
        source_of_truth=SourceOfTruth.PROJECTION,
        projection_tables=("events", "entities", "posters"),
        notes=("Compiled publication is replay-safe and guarded against unsafe auto-promotion.",),
    ),
}

PROJECTION_CLASSIFICATIONS: tuple[ProjectionClassification, ...] = (
    ProjectionClassification(
        table_name="vision_analysis",
        publication_step="publish_pre_enrichment",
        description="Current pre-enrichment projection published from the pre-enrichment bundle.",
    ),
    ProjectionClassification(
        table_name="events",
        publication_step="publish_compiled",
        description="Mutable event surface derived from event_set and copywriter_output artifacts.",
    ),
    ProjectionClassification(
        table_name="entities",
        publication_step="publish_compiled",
        description="Mutable entity surface derived from venue, entity_set, and compiled publication.",
    ),
    ProjectionClassification(
        table_name="posters",
        publication_step="publish_compiled",
        description="Poster status, search blob, and timestamps remain mutable projections only.",
    ),
    ProjectionClassification(
        table_name="entity_cache",
        publication_step="run_provider_result",
        description="Entity cache is advisory seed data only, never the semantic source of truth.",
    ),
)


def get_workflow_step(step_key: str) -> WorkflowStep:
    try:
        return WORKFLOW_STEPS[step_key]
    except KeyError as exc:  # pragma: no cover - defensive guard
        raise ValueError(f"Unknown workflow step: {step_key}") from exc
