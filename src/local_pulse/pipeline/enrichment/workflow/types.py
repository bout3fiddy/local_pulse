"""Workflow contract types for enrichment graph execution."""

from dataclasses import dataclass, field
from enum import Enum


class SubjectType(str, Enum):
    POSTER = "poster"
    POSTER_ENTITY = "poster_entity"
    POSTER_ENTITY_PROVIDER = "poster_entity_provider"


class MilestoneKey(str, Enum):
    PRE_ENRICHMENT = "pre_enrichment"
    DEEP_ENRICHMENT = "deep_enrichment"
    COMPILED = "compiled"


class ArtifactKind(str, Enum):
    SOURCE_SNAPSHOT = "source_snapshot"
    SCRAPE_BUNDLE = "scrape_bundle"
    VISION_RESULT = "vision_result"
    MODERATION_RESULT = "moderation_result"
    EVENT_SET = "event_set"
    CONTEXT_DOCUMENT = "context_document"
    VENUE_RESOLUTION = "venue_resolution"
    PRE_ENRICHMENT_BUNDLE = "pre_enrichment_bundle"
    ENTITY_CANDIDATE_SET = "entity_candidate_set"
    PROVIDER_RESULT = "provider_result"
    RESOLVED_ENTITY = "resolved_entity"
    ENTITY_SET = "entity_set"
    COPYWRITER_OUTPUT = "copywriter_output"


class CacheScope(str, Enum):
    NONE = "none"
    POSTER = "poster"
    ENTITY = "entity"
    PROVIDER = "provider"


class SourceOfTruth(str, Enum):
    ARTIFACT_GRAPH = "artifact_graph"
    ARTIFACT = "artifact_graph"
    PROJECTION_PUBLICATION = "projection_publication"
    PROJECTION = "projection_publication"
    ADVISORY_CACHE = "advisory_cache"


class ArtifactQuality(str, Enum):
    SUCCESS = "success"
    FILTERED = "filtered"
    EMPTY = "empty"
    LOW_QUALITY = "low_quality"
    FAILED = "failed"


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
    RUN_VISION = "run_vision"
    RUN_MODERATION = "run_moderation"
    EXTRACT_EVENT_SET = "extract_event_set"
    BUILD_CONTEXT_DOCUMENT = "build_context_document"
    RESOLVE_VENUE = "resolve_venue"
    ASSEMBLE_PRE_ENRICHMENT_BUNDLE = "assemble_pre_enrichment_bundle"
    RANK_ENTITY_CANDIDATES = "rank_entity_candidates"
    RUN_PROVIDER_RESULT = "run_provider_result"
    MERGE_RESOLVED_ENTITY = "merge_resolved_entity"
    ASSEMBLE_ENTITY_SET = "assemble_entity_set"
    RUN_COPYWRITER = "run_copywriter"
    PUBLISH_PRE_ENRICHMENT = "publish_pre_enrichment"
    PUBLISH_DEEP_ENRICHMENT = "publish_deep_enrichment"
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
