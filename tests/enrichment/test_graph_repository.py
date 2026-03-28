import json
from unittest.mock import AsyncMock, MagicMock

import pytest

from local_pulse.pipeline.enrichment.graph.models import LineageStatus, StepAttemptStatus
from local_pulse.pipeline.enrichment.graph.repository import EnrichmentGraphRepository
from local_pulse.pipeline.enrichment.workflow.types import ArtifactQuality, ArtifactSourceKind


def _make_pool_and_conn() -> tuple[MagicMock, MagicMock]:
    pool = MagicMock()
    conn = MagicMock()
    conn.fetchrow = AsyncMock()
    conn.execute = AsyncMock()
    acquire = AsyncMock()
    acquire.__aenter__.return_value = conn
    acquire.__aexit__.return_value = None
    pool.acquire.return_value = acquire
    return pool, conn


@pytest.mark.asyncio
async def test_create_or_load_lineage_uses_spawn_identity_upsert() -> None:
    pool, conn = _make_pool_and_conn()
    conn.fetchrow.return_value = {
        "lineage_id": "lineage-1",
        "poster_id": "poster-1",
        "branch_key": "default",
        "parent_lineage_id": None,
        "reason": "semantic_rerun",
        "target_spec_hash": "hash-1",
        "target_spec_json": {"branch_key": "default"},
        "status": "pending",
        "absurd_task_id": None,
    }
    repo = EnrichmentGraphRepository(pool)

    lineage = await repo.create_or_load_lineage(
        poster_id="poster-1",
        branch_key="default",
        parent_lineage_id=None,
        reason="semantic_rerun",
        target_spec_hash="hash-1",
        target_spec_json={"branch_key": "default"},
    )

    assert lineage.lineage_id == "lineage-1"
    sql = conn.fetchrow.await_args.args[0]
    assert "uq_enrichment_lineages_spawn_identity" in sql
    assert conn.fetchrow.await_args.args[1:6] == (
        "poster-1",
        "default",
        None,
        "semantic_rerun",
        "hash-1",
    )


@pytest.mark.asyncio
async def test_create_or_load_artifact_uses_materialization_identity() -> None:
    pool, conn = _make_pool_and_conn()
    conn.fetchrow.return_value = {
        "artifact_id": "artifact-1",
        "producer_lineage_id": "lineage-1",
        "step_key": "run_vision",
        "artifact_kind": "vision_result",
        "subject_type": "poster",
        "subject_key": "poster:1",
        "step_revision_hash": "rev-1",
        "dependency_fingerprint": "deps-1",
        "quality_state": "success",
        "source_kind": "fresh",
        "content_hash": "content-1",
        "payload_json": {"vision": True},
        "metadata_json": {"model": "test"},
    }
    repo = EnrichmentGraphRepository(pool)

    artifact = await repo.create_or_load_artifact(
        producer_lineage_id="lineage-1",
        step_key="run_vision",
        artifact_kind="vision_result",
        subject_type="poster",
        subject_key="poster:1",
        step_revision_hash="rev-1",
        dependency_fingerprint="deps-1",
        quality_state=ArtifactQuality.SUCCESS,
        source_kind=ArtifactSourceKind.FRESH,
        content_hash="content-1",
        payload_json={"vision": True},
        metadata_json={"model": "test"},
    )

    assert artifact.artifact_id == "artifact-1"
    sql = conn.fetchrow.await_args.args[0]
    assert "uq_enrichment_artifacts_materialization" in sql
    assert json.loads(conn.fetchrow.await_args.args[11]) == {"vision": True}


@pytest.mark.asyncio
async def test_lookup_reusable_artifact_requires_success_quality() -> None:
    pool, conn = _make_pool_and_conn()
    conn.fetchrow.return_value = None
    repo = EnrichmentGraphRepository(pool)

    artifact = await repo.lookup_reusable_artifact(
        subject_type="poster",
        subject_key="poster:1",
        step_key="run_vision",
        step_revision_hash="rev-1",
        dependency_fingerprint="deps-1",
    )

    assert artifact is None
    assert conn.fetchrow.await_args.args[-1] == ArtifactQuality.SUCCESS.value


@pytest.mark.asyncio
async def test_complete_step_attempt_updates_lifecycle_and_errors() -> None:
    pool, conn = _make_pool_and_conn()
    conn.fetchrow.return_value = {
        "attempt_id": "attempt-1",
        "lineage_id": "lineage-1",
        "step_key": "run_vision",
        "subject_type": "poster",
        "subject_key": "poster:1",
        "step_revision_hash": "rev-1",
        "dependency_fingerprint": "deps-1",
        "status": "failed",
        "source_kind": None,
        "source_artifact_id": None,
        "artifact_id": None,
        "error_code": "vision_failed",
        "error_message": "boom",
        "error_details": {"detail": "boom"},
        "metadata_json": {"attempt": 1},
    }
    repo = EnrichmentGraphRepository(pool)

    attempt = await repo.complete_step_attempt(
        "attempt-1",
        status=StepAttemptStatus.FAILED,
        error_code="vision_failed",
        error_message="boom",
        error_details={"detail": "boom"},
        metadata_json={"attempt": 1},
    )

    assert attempt.status == StepAttemptStatus.FAILED
    assert attempt.error_code == "vision_failed"
    sql = conn.fetchrow.await_args.args[0]
    assert "finished_at = NOW()" in sql
