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
    StepKey.RUN_ORGANIZER_AGENT: ("workflow_version", "organizer_agent_revision"),
    StepKey.RUN_MODERATION: ("workflow_version", "moderation_revision"),
    StepKey.EXTRACT_EVENT_SET: (
        "workflow_version",
        "organizer_agent_revision",
        "moderation_revision",
    ),
    StepKey.BUILD_CONTEXT_DOCUMENT: ("workflow_version", "context_revision"),
    StepKey.ASSEMBLE_PRE_ENRICHMENT_BUNDLE: (
        "workflow_version",
        "organizer_agent_revision",
        "moderation_revision",
        "context_revision",
    ),
    StepKey.RUN_COPYWRITER: (
        "workflow_version",
        "compile_revision",
        "copywriter_prompt_revision",
    ),
    StepKey.PUBLISH_PRE_ENRICHMENT: ("workflow_version",),
    StepKey.PUBLISH_COMPILED: ("workflow_version",),
}


def _coerce_step_key(step_key: StepKey | str) -> StepKey:
    return step_key if isinstance(step_key, StepKey) else StepKey(step_key)


def resolve_step_semantic_inputs(
    step_key: StepKey | str,
    target_spec: TargetSpec,
    *,
    semantic_inputs: dict[str, Any] | None = None,
) -> dict[str, Any]:
    resolved_step_key = _coerce_step_key(step_key)
    payload: dict[str, Any] = {
        "workflow_name": target_spec.workflow_name,
        "step_key": resolved_step_key.value,
    }
    for field_name in _STEP_SPEC_FIELDS[resolved_step_key]:
        payload[field_name] = getattr(target_spec, field_name)

    if get_step_definition(resolved_step_key).advisory_cache_allowed:
        payload["cache_namespace_hash"] = target_spec.cache_namespace_hash()

    if semantic_inputs:
        payload["semantic_inputs"] = semantic_inputs

    return payload


def compute_step_revision_hash(
    step_key: StepKey | str,
    target_spec: TargetSpec,
    *,
    semantic_inputs: dict[str, Any] | None = None,
) -> str:
    return stable_hash(
        resolve_step_semantic_inputs(
            step_key,
            target_spec,
            semantic_inputs=semantic_inputs,
        )
    )


def is_payload_reusable(step_key: StepKey, payload: dict[str, Any] | None) -> bool:
    if payload is None:
        return False

    if step_key is StepKey.RUN_MODERATION:
        return bool(payload.get("is_safe", False))

    return True
