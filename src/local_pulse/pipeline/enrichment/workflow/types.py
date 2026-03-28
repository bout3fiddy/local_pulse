"""Typed workflow vocabulary shared by the graph, planner, and runtime."""

from __future__ import annotations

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


class SourceOfTruth(str, Enum):
    ARTIFACT = "artifact"
    PROJECTION = "projection"


class CacheScope(str, Enum):
    NONE = "none"
    POSTER = "poster"
    POSTER_ENTITY = "poster_entity"
    PROVIDER = "provider"


class ArtifactSourceKind(str, Enum):
    FRESH = "fresh"
    REUSED_ARTIFACT = "reused_artifact"
    CACHE_SEED = "cache_seed"


class QualityState(str, Enum):
    SUCCESS = "success"
    FILTERED = "filtered"
    EMPTY = "empty"
    LOW_QUALITY = "low_quality"
    REJECTED = "rejected"


class SelectionRole(str, Enum):
    CURRENT = "current"
    PROMOTED = "promoted"


@dataclass(frozen=True)
class ProjectionClassification:
    """Maps mutable tables to explicit publication steps."""

    table_name: str
    publication_step: str
    description: str


@dataclass(frozen=True)
class WorkflowStep:
    """Single workflow step definition."""

    step_key: str
    artifact_kind: ArtifactKind | None
    subject_type: SubjectType
    milestone_key: MilestoneKey
    dependency_step_keys: tuple[str, ...] = ()
    source_of_truth: SourceOfTruth = SourceOfTruth.ARTIFACT
    advisory_cache_allowed: bool = False
    cache_scope: CacheScope = CacheScope.NONE
    negative_cache_allowed: bool = False
    source_tables: tuple[str, ...] = ()
    projection_tables: tuple[str, ...] = ()
    notes: tuple[str, ...] = ()
    semantic_inputs: tuple[str, ...] = ()
    reusable_quality_states: tuple[QualityState, ...] = field(
        default_factory=lambda: (QualityState.SUCCESS,)
    )

    @property
    def produces_artifact(self) -> bool:
        return self.artifact_kind is not None
