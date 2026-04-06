"""Code-owned workflow step catalog for enrichment execution."""

from local_pulse.pipeline.enrichment.workflow.types import (
    ArtifactKind,
    MilestoneKey,
    ProjectionClassification,
    SourceOfTruth,
    StepKey,
    SubjectType,
    WorkflowStepDefinition,
)

WORKFLOW_STEP_SEQUENCE: tuple[WorkflowStepDefinition, ...] = (
    WorkflowStepDefinition(
        step_key=StepKey.CAPTURE_SOURCE_SNAPSHOT,
        artifact_kind=ArtifactKind.SOURCE_SNAPSHOT,
        subject_type=SubjectType.POSTER,
        milestone_key=MilestoneKey.PRE_ENRICHMENT,
        notes=("Projection tables are never source snapshots.",),
    ),
    WorkflowStepDefinition(
        step_key=StepKey.BUILD_SCRAPE_BUNDLE,
        artifact_kind=ArtifactKind.SCRAPE_BUNDLE,
        subject_type=SubjectType.POSTER,
        milestone_key=MilestoneKey.PRE_ENRICHMENT,
        dependency_steps=(StepKey.CAPTURE_SOURCE_SNAPSHOT,),
    ),
    WorkflowStepDefinition(
        step_key=StepKey.RUN_ORGANIZER_AGENT,
        artifact_kind=ArtifactKind.ORGANIZER_AGENT_RESULT,
        subject_type=SubjectType.POSTER,
        milestone_key=MilestoneKey.PRE_ENRICHMENT,
        dependency_steps=(StepKey.CAPTURE_SOURCE_SNAPSHOT, StepKey.BUILD_SCRAPE_BUNDLE),
    ),
    WorkflowStepDefinition(
        step_key=StepKey.RUN_MODERATION,
        artifact_kind=ArtifactKind.MODERATION_RESULT,
        subject_type=SubjectType.POSTER,
        milestone_key=MilestoneKey.PRE_ENRICHMENT,
        dependency_steps=(StepKey.RUN_ORGANIZER_AGENT,),
        notes=("Moderation rejections are durable but not reusable correctness inputs.",),
    ),
    WorkflowStepDefinition(
        step_key=StepKey.EXTRACT_EVENT_SET,
        artifact_kind=ArtifactKind.EVENT_SET,
        subject_type=SubjectType.POSTER,
        milestone_key=MilestoneKey.PRE_ENRICHMENT,
        dependency_steps=(StepKey.RUN_ORGANIZER_AGENT, StepKey.RUN_MODERATION),
    ),
    WorkflowStepDefinition(
        step_key=StepKey.BUILD_CONTEXT_DOCUMENT,
        artifact_kind=ArtifactKind.CONTEXT_DOCUMENT,
        subject_type=SubjectType.POSTER,
        milestone_key=MilestoneKey.PRE_ENRICHMENT,
        dependency_steps=(StepKey.RUN_ORGANIZER_AGENT, StepKey.BUILD_SCRAPE_BUNDLE),
    ),
    WorkflowStepDefinition(
        step_key=StepKey.ASSEMBLE_PRE_ENRICHMENT_BUNDLE,
        artifact_kind=ArtifactKind.PRE_ENRICHMENT_BUNDLE,
        subject_type=SubjectType.POSTER,
        milestone_key=MilestoneKey.PRE_ENRICHMENT,
        dependency_steps=(
            StepKey.RUN_ORGANIZER_AGENT,
            StepKey.RUN_MODERATION,
            StepKey.EXTRACT_EVENT_SET,
            StepKey.BUILD_CONTEXT_DOCUMENT,
        ),
    ),
    WorkflowStepDefinition(
        step_key=StepKey.RUN_COPYWRITER,
        artifact_kind=ArtifactKind.COPYWRITER_OUTPUT,
        subject_type=SubjectType.POSTER,
        milestone_key=MilestoneKey.COMPILED,
        dependency_steps=(StepKey.BUILD_CONTEXT_DOCUMENT,),
    ),
    WorkflowStepDefinition(
        step_key=StepKey.PUBLISH_PRE_ENRICHMENT,
        artifact_kind=ArtifactKind.PRE_ENRICHMENT_BUNDLE,
        subject_type=SubjectType.POSTER,
        milestone_key=MilestoneKey.PRE_ENRICHMENT,
        dependency_steps=(StepKey.ASSEMBLE_PRE_ENRICHMENT_BUNDLE,),
        source_of_truth=SourceOfTruth.PROJECTION_PUBLICATION,
        produces_artifact=False,
    ),
    WorkflowStepDefinition(
        step_key=StepKey.PUBLISH_COMPILED,
        artifact_kind=ArtifactKind.COPYWRITER_OUTPUT,
        subject_type=SubjectType.POSTER,
        milestone_key=MilestoneKey.COMPILED,
        dependency_steps=(StepKey.RUN_COPYWRITER,),
        source_of_truth=SourceOfTruth.PROJECTION_PUBLICATION,
        produces_artifact=False,
    ),
)

WORKFLOW_STEP_ORDER: tuple[str, ...] = tuple(step.step_key.value for step in WORKFLOW_STEP_SEQUENCE)
WORKFLOW_STEPS = {step.step_key.value: step for step in WORKFLOW_STEP_SEQUENCE}

PROJECTION_CLASSIFICATIONS: tuple[ProjectionClassification, ...] = (
    ProjectionClassification(
        table_name="vision_analysis", publication_step="publish_pre_enrichment"
    ),
    ProjectionClassification(table_name="events", publication_step="publish_compiled"),
    ProjectionClassification(table_name="posters", publication_step="publish_compiled"),
)


def get_step_definition(step_key: StepKey) -> WorkflowStepDefinition:
    return WORKFLOW_STEPS[step_key.value]
