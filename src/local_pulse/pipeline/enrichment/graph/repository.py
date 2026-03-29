"""Repository surface for additive enrichment graph persistence."""

import json
from typing import Any

import asyncpg

from local_pulse.pipeline.enrichment.graph.models import (
    EnrichmentArtifact,
    EnrichmentLineage,
    EnrichmentPublication,
    EnrichmentStepAttempt,
    LineageStatus,
    StepAttemptStatus,
)
from local_pulse.pipeline.enrichment.repositories.base_repository import BaseRepository
from local_pulse.pipeline.enrichment.workflow.types import ArtifactQuality, ArtifactSourceKind

_SQL_CREATE_OR_LOAD_LINEAGE = """
INSERT INTO enrichment_lineages (
    poster_id,
    branch_key,
    parent_lineage_id,
    reason,
    target_spec_hash,
    target_spec_json,
    status,
    absurd_task_id
) VALUES ($1, $2, $3, $4, $5, $6::jsonb, $7, $8)
ON CONFLICT ON CONSTRAINT uq_enrichment_lineages_spawn_identity
DO UPDATE SET
    updated_at = NOW(),
    absurd_task_id = COALESCE(EXCLUDED.absurd_task_id, enrichment_lineages.absurd_task_id)
RETURNING *
"""

_SQL_UPDATE_LINEAGE_STATUS = """
UPDATE enrichment_lineages
SET status = $2,
    absurd_task_id = COALESCE($3, absurd_task_id),
    updated_at = NOW(),
    completed_at = CASE WHEN $2 IN ('succeeded', 'failed') THEN NOW() ELSE completed_at END
WHERE lineage_id = $1
RETURNING *
"""

_SQL_ATTACH_ABSURD_TASK_ID = """
UPDATE enrichment_lineages
SET absurd_task_id = $2,
    updated_at = NOW()
WHERE lineage_id = $1
  AND (absurd_task_id IS NULL OR absurd_task_id != $2)
RETURNING *
"""

_SQL_INSERT_STEP_ATTEMPT = """
INSERT INTO enrichment_step_attempts (
    lineage_id,
    step_key,
    subject_type,
    subject_key,
    step_revision_hash,
    dependency_fingerprint,
    status,
    source_kind,
    source_artifact_id,
    metadata_json
) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10::jsonb)
RETURNING *
"""

_SQL_UPDATE_STEP_ATTEMPT = """
UPDATE enrichment_step_attempts
SET status = $2,
    source_kind = COALESCE($3, source_kind),
    source_artifact_id = COALESCE($4, source_artifact_id),
    artifact_id = COALESCE($5, artifact_id),
    error_code = $6,
    error_message = $7,
    error_details = $8::jsonb,
    metadata_json = COALESCE($9::jsonb, metadata_json),
    finished_at = NOW()
WHERE attempt_id = $1
RETURNING *
"""

_SQL_CREATE_OR_LOAD_ARTIFACT = """
INSERT INTO enrichment_artifacts (
    producer_lineage_id,
    step_key,
    artifact_kind,
    subject_type,
    subject_key,
    step_revision_hash,
    dependency_fingerprint,
    quality_state,
    source_kind,
    content_hash,
    payload_json,
    metadata_json
) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11::jsonb, $12::jsonb)
ON CONFLICT ON CONSTRAINT uq_enrichment_artifacts_materialization
DO UPDATE SET
    payload_json = EXCLUDED.payload_json,
    content_hash = EXCLUDED.content_hash,
    source_kind = EXCLUDED.source_kind,
    metadata_json = EXCLUDED.metadata_json
RETURNING *
"""

_SQL_ATTACH_EDGE = """
INSERT INTO enrichment_artifact_edges (
    artifact_id,
    dependency_artifact_id,
    edge_role
) VALUES ($1, $2, $3)
ON CONFLICT ON CONSTRAINT uq_enrichment_artifact_edges DO NOTHING
"""

_SQL_LOOKUP_REUSABLE_ARTIFACT = """
SELECT *
FROM enrichment_artifacts
WHERE subject_type = $1
  AND subject_key = $2
  AND step_key = $3
  AND step_revision_hash = $4
  AND dependency_fingerprint = $5
  AND quality_state = $6
LIMIT 1
"""

_SQL_GET_PUBLICATION_BY_IDEMPOTENCY = """
SELECT *
FROM enrichment_publications
WHERE idempotency_key = $1
LIMIT 1
"""

_SQL_RECORD_PUBLICATION = """
INSERT INTO enrichment_publications (
    poster_id,
    milestone_key,
    selection_role,
    lineage_id,
    source_artifact_id,
    idempotency_key,
    payload_json
) VALUES ($1, $2, $3, $4, $5, $6, $7::jsonb)
ON CONFLICT ON CONSTRAINT uq_enrichment_publications_idempotency
DO UPDATE SET
    payload_json = enrichment_publications.payload_json
RETURNING *
"""


class EnrichmentGraphRepository(BaseRepository):
    """Idempotent persistence surface for lineage, attempts, artifacts, and publications."""

    @staticmethod
    def _json_dumps(value: Any) -> str:
        return json.dumps(value, default=str)

    async def _fetchrow(
        self,
        query: str,
        *args: Any,
        conn: asyncpg.Connection | None = None,
    ) -> asyncpg.Record | None:
        if conn is None:
            return await self.fetch_one(query, *args)
        return await conn.fetchrow(query, *args)

    async def _execute(
        self,
        query: str,
        *args: Any,
        conn: asyncpg.Connection | None = None,
    ) -> str:
        if conn is None:
            return await self.execute(query, *args)
        return await conn.execute(query, *args)

    async def create_or_load_lineage(
        self,
        *,
        poster_id: str,
        branch_key: str,
        parent_lineage_id: str | None,
        reason: str,
        target_spec_hash: str,
        target_spec_json: dict[str, Any],
        status: LineageStatus = LineageStatus.PENDING,
        absurd_task_id: str | None = None,
        conn: asyncpg.Connection | None = None,
    ) -> EnrichmentLineage:
        row = await self._fetchrow(
            _SQL_CREATE_OR_LOAD_LINEAGE,
            poster_id,
            branch_key,
            parent_lineage_id,
            reason,
            target_spec_hash,
            self._json_dumps(target_spec_json),
            status.value,
            absurd_task_id,
            conn=conn,
        )
        assert row is not None
        return self._lineage_from_row(row)

    async def update_lineage_status(
        self,
        lineage_id: str,
        *,
        status: LineageStatus,
        absurd_task_id: str | None = None,
        conn: asyncpg.Connection | None = None,
    ) -> EnrichmentLineage:
        row = await self._fetchrow(
            _SQL_UPDATE_LINEAGE_STATUS,
            lineage_id,
            status.value,
            absurd_task_id,
            conn=conn,
        )
        assert row is not None
        return self._lineage_from_row(row)

    async def attach_absurd_task_id(
        self,
        lineage_id: str,
        absurd_task_id: str,
        *,
        conn: asyncpg.Connection | None = None,
    ) -> None:
        await self._fetchrow(
            _SQL_ATTACH_ABSURD_TASK_ID,
            lineage_id,
            absurd_task_id,
            conn=conn,
        )

    async def record_step_attempt_started(
        self,
        *,
        lineage_id: str,
        step_key: str,
        subject_type: str,
        subject_key: str,
        step_revision_hash: str,
        dependency_fingerprint: str,
        source_kind: ArtifactSourceKind | None = None,
        source_artifact_id: str | None = None,
        metadata_json: dict[str, Any] | None = None,
        conn: asyncpg.Connection | None = None,
    ) -> EnrichmentStepAttempt:
        row = await self._fetchrow(
            _SQL_INSERT_STEP_ATTEMPT,
            lineage_id,
            step_key,
            subject_type,
            subject_key,
            step_revision_hash,
            dependency_fingerprint,
            StepAttemptStatus.RUNNING.value,
            source_kind.value if source_kind is not None else None,
            source_artifact_id,
            self._json_dumps(metadata_json or {}),
            conn=conn,
        )
        assert row is not None
        return self._attempt_from_row(row)

    async def complete_step_attempt(
        self,
        attempt_id: str,
        *,
        status: StepAttemptStatus,
        artifact_id: str | None = None,
        source_kind: ArtifactSourceKind | None = None,
        source_artifact_id: str | None = None,
        error_code: str | None = None,
        error_message: str | None = None,
        error_details: dict[str, Any] | None = None,
        metadata_json: dict[str, Any] | None = None,
        conn: asyncpg.Connection | None = None,
    ) -> EnrichmentStepAttempt:
        row = await self._fetchrow(
            _SQL_UPDATE_STEP_ATTEMPT,
            attempt_id,
            status.value,
            source_kind.value if source_kind is not None else None,
            source_artifact_id,
            artifact_id,
            error_code,
            error_message,
            self._json_dumps(error_details) if error_details is not None else None,
            self._json_dumps(metadata_json) if metadata_json is not None else None,
            conn=conn,
        )
        assert row is not None
        return self._attempt_from_row(row)

    async def create_or_load_artifact(
        self,
        *,
        producer_lineage_id: str,
        step_key: str,
        artifact_kind: str,
        subject_type: str,
        subject_key: str,
        step_revision_hash: str,
        dependency_fingerprint: str,
        quality_state: ArtifactQuality,
        source_kind: ArtifactSourceKind,
        content_hash: str,
        payload_json: dict[str, Any],
        metadata_json: dict[str, Any] | None = None,
        conn: asyncpg.Connection | None = None,
    ) -> EnrichmentArtifact:
        row = await self._fetchrow(
            _SQL_CREATE_OR_LOAD_ARTIFACT,
            producer_lineage_id,
            step_key,
            artifact_kind,
            subject_type,
            subject_key,
            step_revision_hash,
            dependency_fingerprint,
            quality_state.value,
            source_kind.value,
            content_hash,
            self._json_dumps(payload_json),
            self._json_dumps(metadata_json or {}),
            conn=conn,
        )
        assert row is not None
        return self._artifact_from_row(row)

    async def attach_dependency_edge(
        self,
        *,
        artifact_id: str,
        dependency_artifact_id: str,
        edge_role: str,
        conn: asyncpg.Connection | None = None,
    ) -> None:
        await self._execute(
            _SQL_ATTACH_EDGE,
            artifact_id,
            dependency_artifact_id,
            edge_role,
            conn=conn,
        )

    async def lookup_reusable_artifact(
        self,
        *,
        subject_type: str,
        subject_key: str,
        step_key: str,
        step_revision_hash: str,
        dependency_fingerprint: str,
        conn: asyncpg.Connection | None = None,
    ) -> EnrichmentArtifact | None:
        row = await self._fetchrow(
            _SQL_LOOKUP_REUSABLE_ARTIFACT,
            subject_type,
            subject_key,
            step_key,
            step_revision_hash,
            dependency_fingerprint,
            ArtifactQuality.SUCCESS.value,
            conn=conn,
        )
        if row is None:
            return None
        return self._artifact_from_row(row)

    async def get_publication_by_idempotency_key(
        self,
        idempotency_key: str,
        *,
        conn: asyncpg.Connection | None = None,
    ) -> EnrichmentPublication | None:
        row = await self._fetchrow(_SQL_GET_PUBLICATION_BY_IDEMPOTENCY, idempotency_key, conn=conn)
        if row is None:
            return None
        return self._publication_from_row(row)

    async def record_publication(
        self,
        *,
        poster_id: str,
        milestone_key: str,
        selection_role: str,
        lineage_id: str,
        source_artifact_id: str,
        idempotency_key: str,
        payload_json: dict[str, Any] | None = None,
        conn: asyncpg.Connection | None = None,
    ) -> EnrichmentPublication:
        row = await self._fetchrow(
            _SQL_RECORD_PUBLICATION,
            poster_id,
            milestone_key,
            selection_role,
            lineage_id,
            source_artifact_id,
            idempotency_key,
            self._json_dumps(payload_json or {}),
            conn=conn,
        )
        assert row is not None
        return self._publication_from_row(row)

    def _lineage_from_row(self, row: asyncpg.Record) -> EnrichmentLineage:
        return EnrichmentLineage(
            lineage_id=str(row["lineage_id"]),
            poster_id=str(row["poster_id"]),
            branch_key=str(row["branch_key"]),
            parent_lineage_id=str(row["parent_lineage_id"]) if row["parent_lineage_id"] else None,
            reason=str(row["reason"]),
            target_spec_hash=str(row["target_spec_hash"]),
            target_spec_json=self._json_object(row["target_spec_json"]),
            status=LineageStatus(str(row["status"])),
            absurd_task_id=str(row["absurd_task_id"]) if row["absurd_task_id"] else None,
        )

    def _attempt_from_row(self, row: asyncpg.Record) -> EnrichmentStepAttempt:
        source_kind = row["source_kind"]
        return EnrichmentStepAttempt(
            attempt_id=str(row["attempt_id"]),
            lineage_id=str(row["lineage_id"]),
            step_key=str(row["step_key"]),
            subject_type=str(row["subject_type"]),
            subject_key=str(row["subject_key"]),
            step_revision_hash=str(row["step_revision_hash"]),
            dependency_fingerprint=str(row["dependency_fingerprint"]),
            status=StepAttemptStatus(str(row["status"])),
            source_kind=ArtifactSourceKind(str(source_kind)) if source_kind else None,
            source_artifact_id=str(row["source_artifact_id"])
            if row["source_artifact_id"]
            else None,
            artifact_id=str(row["artifact_id"]) if row["artifact_id"] else None,
            error_code=str(row["error_code"]) if row["error_code"] else None,
            error_message=str(row["error_message"]) if row["error_message"] else None,
            error_details=self._json_object(row["error_details"]) if row["error_details"] else None,
            metadata_json=self._json_object(row["metadata_json"]),
        )

    def _artifact_from_row(self, row: asyncpg.Record) -> EnrichmentArtifact:
        return EnrichmentArtifact(
            artifact_id=str(row["artifact_id"]),
            producer_lineage_id=str(row["producer_lineage_id"]),
            step_key=str(row["step_key"]),
            artifact_kind=str(row["artifact_kind"]),
            subject_type=str(row["subject_type"]),
            subject_key=str(row["subject_key"]),
            step_revision_hash=str(row["step_revision_hash"]),
            dependency_fingerprint=str(row["dependency_fingerprint"]),
            quality_state=ArtifactQuality(str(row["quality_state"])),
            source_kind=ArtifactSourceKind(str(row["source_kind"])),
            content_hash=str(row["content_hash"]),
            payload_json=self._json_object(row["payload_json"]),
            metadata_json=self._json_object(row["metadata_json"]),
        )

    def _publication_from_row(self, row: asyncpg.Record) -> EnrichmentPublication:
        from local_pulse.pipeline.enrichment.workflow.types import MilestoneKey, SelectionRole

        return EnrichmentPublication(
            publication_id=str(row["publication_id"]),
            poster_id=str(row["poster_id"]),
            milestone_key=MilestoneKey(str(row["milestone_key"])),
            selection_role=SelectionRole(str(row["selection_role"])),
            lineage_id=str(row["lineage_id"]),
            source_artifact_id=str(row["source_artifact_id"]),
            idempotency_key=str(row["idempotency_key"]),
            payload_json=self._json_object(row["payload_json"]),
        )

    @staticmethod
    def _json_object(value: Any) -> dict[str, Any]:
        if isinstance(value, dict):
            return value
        if isinstance(value, str):
            parsed = json.loads(value)
            return parsed if isinstance(parsed, dict) else {}
        return {}
