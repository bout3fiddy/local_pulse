"""Typed row models for the additive enrichment graph."""

from dataclasses import dataclass
from enum import Enum
from typing import Any

from local_pulse.pipeline.enrichment.workflow.types import (
    ArtifactQuality,
    ArtifactSourceKind,
    MilestoneKey,
    SelectionRole,
)


class LineageStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class StepAttemptStatus(str, Enum):
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    REUSED = "reused"


@dataclass(frozen=True)
class EnrichmentLineage:
    lineage_id: str
    poster_id: str
    branch_key: str
    parent_lineage_id: str | None
    reason: str
    target_spec_hash: str
    target_spec_json: dict[str, Any]
    status: LineageStatus
    absurd_task_id: str | None


@dataclass(frozen=True)
class EnrichmentStepAttempt:
    attempt_id: str
    lineage_id: str
    step_key: str
    subject_type: str
    subject_key: str
    step_revision_hash: str
    dependency_fingerprint: str
    status: StepAttemptStatus
    source_kind: ArtifactSourceKind | None
    source_artifact_id: str | None
    artifact_id: str | None
    error_code: str | None
    error_message: str | None
    error_details: dict[str, Any] | None
    metadata_json: dict[str, Any]


@dataclass(frozen=True)
class EnrichmentArtifact:
    artifact_id: str
    producer_lineage_id: str
    step_key: str
    artifact_kind: str
    subject_type: str
    subject_key: str
    step_revision_hash: str
    dependency_fingerprint: str
    quality_state: ArtifactQuality
    source_kind: ArtifactSourceKind
    content_hash: str
    payload_json: dict[str, Any]
    metadata_json: dict[str, Any]


@dataclass(frozen=True)
class EnrichmentSelection:
    selection_id: str
    poster_id: str
    milestone_key: MilestoneKey
    role: SelectionRole
    lineage_id: str
    artifact_id: str
    is_active: bool


@dataclass(frozen=True)
class EnrichmentPublication:
    publication_id: str
    poster_id: str
    milestone_key: MilestoneKey
    selection_role: SelectionRole
    lineage_id: str
    source_artifact_id: str
    idempotency_key: str
    payload_json: dict[str, Any]
