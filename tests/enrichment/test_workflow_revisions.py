from datetime import datetime, timezone
from uuid import uuid4

from local_pulse.pipeline.enrichment.workflow.revisions import (
    compute_cache_namespace_hash,
    compute_step_revision_hash,
)
from local_pulse.pipeline.enrichment.workflow.spec import TargetSpec, build_default_target_spec


def test_provider_revision_changes_only_provider_step_hash() -> None:
    base = build_default_target_spec()
    updated = TargetSpec(**{**base.to_dict(), "provider_contracts": {"soundcloud": "v2"}})

    assert compute_step_revision_hash("capture_source_snapshot", base) == compute_step_revision_hash(
        "capture_source_snapshot",
        updated,
    )
    assert compute_step_revision_hash("run_provider_result", base, provider_name="soundcloud") != (
        compute_step_revision_hash("run_provider_result", updated, provider_name="soundcloud")
    )
    assert compute_step_revision_hash("run_copywriter", base) == compute_step_revision_hash(
        "run_copywriter",
        updated,
    )


def test_compile_revision_changes_only_compile_boundary() -> None:
    base = build_default_target_spec()
    updated = TargetSpec(**{**base.to_dict(), "copywriter_prompt_revision": "structured_copywriter_v2"})

    assert compute_step_revision_hash("run_vision", base) == compute_step_revision_hash(
        "run_vision",
        updated,
    )
    assert compute_step_revision_hash("run_copywriter", base) != compute_step_revision_hash(
        "run_copywriter",
        updated,
    )


def test_cache_namespace_hash_tracks_provider_semantics() -> None:
    base = build_default_target_spec()
    updated = TargetSpec(
        **{
            **base.to_dict(),
            "provider_contracts": {"instagram": "contract-v2"},
            "cache_policy": {"bypass": ["soundcloud"]},
        }
    )

    assert compute_cache_namespace_hash(base, provider_name="instagram") != compute_cache_namespace_hash(
        updated,
        provider_name="instagram",
    )


def test_step_revision_hash_accepts_non_json_primitives_in_semantic_inputs() -> None:
    target_spec = build_default_target_spec()

    first = compute_step_revision_hash(
        "capture_source_snapshot",
        target_spec,
        semantic_inputs={
            "poster_id": uuid4(),
            "seen_at": datetime(2026, 3, 28, 20, 0, tzinfo=timezone.utc),
        },
    )
    second = compute_step_revision_hash(
        "capture_source_snapshot",
        target_spec,
        semantic_inputs={
            "poster_id": uuid4(),
            "seen_at": datetime(2026, 3, 28, 20, 0, tzinfo=timezone.utc),
        },
    )

    assert isinstance(first, str)
    assert len(first) == 64
    assert first != second
