"""Stable hashing helpers for workflow revisions and cache namespaces."""

from __future__ import annotations

import hashlib
import json
from typing import Any

from local_pulse.pipeline.enrichment.workflow.spec import TargetSpec

_STEP_SPEC_FIELDS: dict[str, tuple[str, ...]] = {
    "capture_source_snapshot": ("source_snapshot_revision", "ingestion_contract_revision"),
    "build_scrape_bundle": ("scraper_revision", "scraper_schema_revision", "scraper_model"),
    "run_vision": ("vision_prompt_revision", "vision_model_contract"),
    "run_moderation": ("moderation_policy_revision",),
    "extract_event_set": ("event_extraction_revision", "date_parser_revision"),
    "build_context_document": ("context_builder_revision",),
    "resolve_venue": ("venue_resolution_revision",),
    "assemble_pre_enrichment_bundle": ("pre_enrichment_bundle_revision",),
    "rank_entity_candidates": ("entity_ranker_revision", "title_filter_revision"),
    "run_provider_result": (
        "provider_matcher_revision",
        "provider_scorer_revision",
        "provider_contracts",
        "cache_policy",
    ),
    "merge_resolved_entity": ("entity_validator_revision", "entity_merge_revision"),
    "assemble_entity_set": ("entity_set_revision",),
    "run_copywriter": ("copywriter_prompt_revision", "copywriter_schema_revision"),
    "publish_compiled": ("publication_mapping_revision",),
}


def _normalize(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: _normalize(value[key]) for key in sorted(value)}
    if isinstance(value, tuple):
        return [_normalize(item) for item in value]
    if isinstance(value, list):
        return [_normalize(item) for item in value]
    return value


def step_revision_fingerprint(payload: dict[str, Any]) -> str:
    normalized = _normalize(payload)
    encoded = json.dumps(normalized, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def compute_cache_namespace_hash(
    target_spec: TargetSpec,
    *,
    provider_name: str | None = None,
) -> str:
    cache_payload = {
        "provider_name": provider_name,
        "cache_policy": target_spec.cache_policy,
        "provider_contract": (
            target_spec.provider_contracts.get(provider_name)
            if provider_name
            else target_spec.provider_contracts
        ),
        "provider_matcher_revision": target_spec.provider_matcher_revision,
        "provider_scorer_revision": target_spec.provider_scorer_revision,
        "semantic_config": target_spec.semantic_config,
    }
    return step_revision_fingerprint(cache_payload)


def compute_step_revision_hash(
    step_key: str,
    target_spec: TargetSpec,
    *,
    provider_name: str | None = None,
    semantic_inputs: dict[str, Any] | None = None,
) -> str:
    fields = _STEP_SPEC_FIELDS.get(step_key, ())
    payload = {
        "step_key": step_key,
        "target_spec": target_spec.semantic_subset(*fields),
        "semantic_inputs": semantic_inputs or {},
    }
    if step_key == "run_provider_result":
        payload["provider_name"] = provider_name
        payload["provider_contract_revision"] = target_spec.provider_contracts.get(
            provider_name or "", "provider_contract_v1"
        )
        payload["cache_namespace_hash"] = compute_cache_namespace_hash(
            target_spec,
            provider_name=provider_name,
        )
    return step_revision_fingerprint(payload)
