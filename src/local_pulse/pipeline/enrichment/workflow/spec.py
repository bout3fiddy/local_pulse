"""Target spec model for graph-backed enrichment execution."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from hashlib import sha256
from typing import Any


def _stable_hash(payload: dict[str, Any]) -> str:
    return sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode()
    ).hexdigest()


@dataclass(frozen=True)
class TargetSpec:
    """Desired semantic execution shape for a lineage."""

    workflow_name: str = "local_pulse_enrichment"
    workflow_version: str = "absurd_v1"
    branch_key: str = "default"
    source_snapshot_revision: str = "source_snapshot_v1"
    scrape_revision: str = "scrape_bundle_v1"
    vision_revision: str = "vision_result_v1"
    moderation_revision: str = "moderation_result_v1"
    context_revision: str = "context_document_v1"
    venue_revision: str = "venue_resolution_v1"
    entity_candidate_revision: str = "entity_candidate_set_v1"
    provider_matcher_revision: str = "provider_matcher_v1"
    provider_scorer_revision: str = "provider_scorer_v1"
    merge_revision: str = "resolved_entity_v1"
    compile_revision: str = "copywriter_output_v1"
    copywriter_prompt_revision: str = "structured_copywriter_v1"
    provider_contracts: dict[str, str] = field(default_factory=dict)
    bypass_advisory_cache: bool = False
    recompute_from_step: str | None = None
    update_current_without_promoted: bool = False
    allow_auto_promotion: bool = True
    semantic_config: dict[str, Any] = field(default_factory=dict)
    cache_policy: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "workflow_name": self.workflow_name,
            "workflow_version": self.workflow_version,
            "branch_key": self.branch_key,
            "source_snapshot_revision": self.source_snapshot_revision,
            "scrape_revision": self.scrape_revision,
            "vision_revision": self.vision_revision,
            "moderation_revision": self.moderation_revision,
            "context_revision": self.context_revision,
            "venue_revision": self.venue_revision,
            "entity_candidate_revision": self.entity_candidate_revision,
            "provider_matcher_revision": self.provider_matcher_revision,
            "provider_scorer_revision": self.provider_scorer_revision,
            "merge_revision": self.merge_revision,
            "compile_revision": self.compile_revision,
            "copywriter_prompt_revision": self.copywriter_prompt_revision,
            "provider_contracts": dict(sorted(self.provider_contracts.items())),
            "bypass_advisory_cache": self.bypass_advisory_cache,
            "recompute_from_step": self.recompute_from_step,
            "update_current_without_promoted": self.update_current_without_promoted,
            "allow_auto_promotion": self.allow_auto_promotion,
            "semantic_config": self.semantic_config,
            "cache_policy": self.cache_policy,
        }

    def target_spec_hash(self) -> str:
        return _stable_hash(self.to_dict())

    def cache_namespace_hash(self) -> str:
        cache_payload = {
            "workflow_version": self.workflow_version,
            "provider_contracts": dict(sorted(self.provider_contracts.items())),
            "provider_matcher_revision": self.provider_matcher_revision,
            "provider_scorer_revision": self.provider_scorer_revision,
            "merge_revision": self.merge_revision,
            "compile_revision": self.compile_revision,
            "semantic_config": self.semantic_config,
            "cache_policy": self.cache_policy,
        }
        return _stable_hash(cache_payload)

    def as_dict(self) -> dict[str, Any]:
        return self.to_dict()


DEFAULT_TARGET_SPEC = TargetSpec()


def build_default_target_spec() -> TargetSpec:
    return TargetSpec()
