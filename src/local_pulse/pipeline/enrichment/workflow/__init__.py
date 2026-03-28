"""Workflow contract and runtime primitives for graph-backed enrichment."""

from local_pulse.pipeline.enrichment.workflow.catalog import (
    PROJECTION_CLASSIFICATIONS,
    WORKFLOW_STEP_ORDER,
    WORKFLOW_STEPS,
    get_workflow_step,
)
from local_pulse.pipeline.enrichment.workflow.revisions import (
    compute_cache_namespace_hash,
    compute_step_revision_hash,
    step_revision_fingerprint,
)
from local_pulse.pipeline.enrichment.workflow.spec import (
    DEFAULT_BRANCH_KEY,
    TargetSpec,
    build_default_target_spec,
)
from local_pulse.pipeline.enrichment.workflow.types import (
    ArtifactKind,
    ArtifactSourceKind,
    CacheScope,
    MilestoneKey,
    ProjectionClassification,
    QualityState,
    SelectionRole,
    SourceOfTruth,
    SubjectType,
    WorkflowStep,
)

__all__ = [
    "ArtifactKind",
    "ArtifactSourceKind",
    "CacheScope",
    "DEFAULT_BRANCH_KEY",
    "MilestoneKey",
    "PROJECTION_CLASSIFICATIONS",
    "ProjectionClassification",
    "QualityState",
    "SelectionRole",
    "SourceOfTruth",
    "SubjectType",
    "TargetSpec",
    "WORKFLOW_STEP_ORDER",
    "WORKFLOW_STEPS",
    "WorkflowStep",
    "build_default_target_spec",
    "compute_cache_namespace_hash",
    "compute_step_revision_hash",
    "get_workflow_step",
    "step_revision_fingerprint",
]
