"""Revision and reusability helpers for graph-backed enrichment."""

from __future__ import annotations

from typing import Any

from local_pulse.pipeline.enrichment.workflow._hashing import stable_hash
from local_pulse.pipeline.enrichment.workflow.catalog import get_step_definition
from local_pulse.pipeline.enrichment.workflow.spec import TargetSpec
from local_pulse.pipeline.enrichment.workflow.types import StepKey

_STEP_SPEC_FIELDS: dict[StepKey, tuple[str, ...]] = {
    StepKey.CAPTURE_SOURCE_SNAPSHOT: ("workflow_version", "source_snapshot_revision"),
    StepKey.BUILD_SCRAPE_BUNDLE: ("workflow_version", "scrape_revision"),
    StepKey.RUN_VISION: ("workflow_version", "vision_revision"),
    StepKey.RUN_MODERATION: ("workflow_version", "moderation_revision"),
    StepKey.EXTRACT_EVENT_SET: ("workflow_version", "vision_revision", "moderation_revision"),
    StepKey.BUILD_CONTEXT_DOCUMENT: ("workflow_version", "context_revision"),
    StepKey.RESOLVE_VENUE: ("workflow_version", "venue_revision"),
    StepKey.ASSEMBLE_PRE_ENRICHMENT_BUNDLE: (
        "workflow_version",
        "vision_revision",
        "moderation_revision",
        "context_revision",
        "venue_revision",
    ),
    StepKey.RANK_ENTITY_CANDIDATES: (
        "workflow_version",
        "entity_candidate_revision",
    ),
    StepKey.RUN_PROVIDER_RESULT: (
        "workflow_version",
        "provider_matcher_revision",
        "provider_scorer_revision",
    ),
    StepKey.MERGE_RESOLVED_ENTITY: (
        "workflow_version",
        "merge_revision",
    ),
    StepKey.ASSEMBLE_ENTITY_SET: (
        "workflow_version",
        "merge_revision",
    ),
    StepKey.RUN_COPYWRITER: (
        "workflow_version",
        "compile_revision",
        "copywriter_prompt_revision",
    ),
}


def _coerce_step_key(step_key: StepKey | str) -> StepKey:
    return step_key if isinstance(step_key, StepKey) else StepKey(step_key)


def resolve_step_semantic_inputs(
    step_key: StepKey | str,
    target_spec: TargetSpec,
    *,
    provider_name: str | None = None,
    semantic_inputs: dict[str, Any] | None = None,
) -> dict[str, Any]:
    resolved_step_key = _coerce_step_key(step_key)
    payload: dict[str, Any] = {
        "workflow_name": target_spec.workflow_name,
        "step_key": resolved_step_key.value,
    }
    for field_name in _STEP_SPEC_FIELDS[resolved_step_key]:
        payload[field_name] = getattr(target_spec, field_name)

    if resolved_step_key is StepKey.RUN_PROVIDER_RESULT:
        provider_key = provider_name or "default"
        payload["provider_name"] = provider_key
        payload["provider_contract"] = target_spec.provider_contracts.get(provider_key, "default")
        payload["cache_namespace_hash"] = target_spec.cache_namespace_hash()
    elif get_step_definition(resolved_step_key).advisory_cache_allowed:
        payload["cache_namespace_hash"] = target_spec.cache_namespace_hash()

    if semantic_inputs:
        payload["semantic_inputs"] = semantic_inputs

    return payload


def compute_step_revision_hash(
    step_key: StepKey | str,
    target_spec: TargetSpec,
    *,
    provider_name: str | None = None,
    semantic_inputs: dict[str, Any] | None = None,
) -> str:
    return stable_hash(
        resolve_step_semantic_inputs(
            step_key,
            target_spec,
            provider_name=provider_name,
            semantic_inputs=semantic_inputs,
        )
    )


def is_payload_reusable(step_key: StepKey, payload: dict[str, Any] | None) -> bool:
    if payload is None:
        return False

    if step_key is StepKey.RUN_MODERATION:
        return bool(payload.get("is_safe", False))

    if step_key is StepKey.RUN_PROVIDER_RESULT:
        if payload.get("filtered") or payload.get("low_quality"):
            return False
        return bool(payload.get("has_useful_content", False))

    if step_key is StepKey.MERGE_RESOLVED_ENTITY:
        return bool(payload.get("has_usable_entity", False))

    return True


def compute_cache_namespace_hash(
    target_spec: TargetSpec,
    *,
    provider_name: str | None = None,
) -> str:
    payload = {
        "workflow_version": target_spec.workflow_version,
        "provider_matcher_revision": target_spec.provider_matcher_revision,
        "provider_scorer_revision": target_spec.provider_scorer_revision,
        "merge_revision": target_spec.merge_revision,
        "compile_revision": target_spec.compile_revision,
        "provider_name": provider_name,
        "provider_contract": None
        if provider_name is None
        else target_spec.provider_contracts.get(provider_name),
        "cache_policy": target_spec.cache_policy,
        "semantic_config": target_spec.semantic_config,
    }
    return stable_hash(payload)
