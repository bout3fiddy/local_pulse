"""Workflow contract types for enrichment graph execution."""

from dataclasses import dataclass, field
from enum import Enum


class SubjectType(str, Enum):
    POSTER = "poster"


class MilestoneKey(str, Enum):
    PRE_ENRICHMENT = "pre_enrichment"
    COMPILED = "compiled"


class ArtifactKind(str, Enum):
    SOURCE_SNAPSHOT = "source_snapshot"
    SCRAPE_BUNDLE = "scrape_bundle"
    ORGANIZER_AGENT_RESULT = "organizer_agent_result"
    MODERATION_RESULT = "moderation_result"
    EVENT_SET = "event_set"
    CONTEXT_DOCUMENT = "context_document"
    PRE_ENRICHMENT_BUNDLE = "pre_enrichment_bundle"
    COPYWRITER_OUTPUT = "copywriter_output"


class CacheScope(str, Enum):
    NONE = "none"
    POSTER = "poster"


class SourceOfTruth(str, Enum):
    ARTIFACT_GRAPH = "artifact_graph"
    PROJECTION_PUBLICATION = "projection_publication"
    ADVISORY_CACHE = "advisory_cache"


class ArtifactQuality(str, Enum):
    SUCCESS = "success"
    FILTERED = "filtered"
    EMPTY = "empty"
    LOW_QUALITY = "low_quality"
    FAILED = "failed"
    REJECTED = "rejected"


class ArtifactSourceKind(str, Enum):
    FRESH = "fresh"
    REUSED_ARTIFACT = "reused_artifact"
    CACHE_SEED = "cache_seed"


class SelectionRole(str, Enum):
    CURRENT = "current"
    PROMOTED = "promoted"


class StepKey(str, Enum):
    CAPTURE_SOURCE_SNAPSHOT = "capture_source_snapshot"
    BUILD_SCRAPE_BUNDLE = "build_scrape_bundle"
    RUN_ORGANIZER_AGENT = "run_organizer_agent"
    RUN_MODERATION = "run_moderation"
    EXTRACT_EVENT_SET = "extract_event_set"
    BUILD_CONTEXT_DOCUMENT = "build_context_document"
    ASSEMBLE_PRE_ENRICHMENT_BUNDLE = "assemble_pre_enrichment_bundle"
    RUN_COPYWRITER = "run_copywriter"
    PUBLISH_PRE_ENRICHMENT = "publish_pre_enrichment"
    PUBLISH_COMPILED = "publish_compiled"


@dataclass(frozen=True)
class WorkflowStepDefinition:
    """Code-owned semantic contract for a workflow step."""

    step_key: StepKey
    artifact_kind: ArtifactKind
    subject_type: SubjectType
    milestone_key: MilestoneKey
    dependency_steps: tuple[StepKey, ...] = ()
    source_of_truth: SourceOfTruth = SourceOfTruth.ARTIFACT_GRAPH
    advisory_cache_allowed: bool = False
    cache_scope: CacheScope = CacheScope.NONE
    negative_cache_allowed: bool = False
    produces_artifact: bool = True
    notes: tuple[str, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class ProjectionClassification:
    """Explicit mapping of mutable table writes to workflow boundaries."""

    table_name: str
    publication_step: str
    semantic_source_of_truth: bool = False
