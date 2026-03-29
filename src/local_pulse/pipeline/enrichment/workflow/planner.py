"""Planner helpers for graph-backed enrichment lineage execution."""

from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from typing import Any
from uuid import uuid4

from local_pulse.pipeline.enrichment.graph import EnrichmentGraphRepository, EnrichmentLineage
from local_pulse.pipeline.enrichment.graph.models import LineageStatus
from local_pulse.pipeline.enrichment.workflow import TargetSpec, build_default_target_spec


@dataclass(frozen=True)
class WorkflowPlan:
    """Resolved execution plan identity for one lineage run."""

    lineage: EnrichmentLineage
    target_spec: TargetSpec
    target_spec_hash: str
    spawn_idempotency_key: str


class WorkflowPlanner:
    """Resolve target specs, spawn identity, and lineage rows."""

    def __init__(self, repository: EnrichmentGraphRepository) -> None:
        self._repository = repository

    def build_target_spec(self, payload: dict[str, Any] | None = None) -> TargetSpec:
        if payload is None:
            return build_default_target_spec()
        return TargetSpec(**payload)

    async def ensure_lineage(
        self,
        *,
        poster_id: str,
        target_spec: TargetSpec,
        reason: str,
    ) -> WorkflowPlan:
        target_spec_hash = target_spec.target_spec_hash()
        lineage = await self._repository.create_or_load_lineage(
            poster_id=poster_id,
            branch_key=target_spec.branch_key,
            parent_lineage_id=None,
            reason=reason,
            target_spec_hash=target_spec_hash,
            target_spec_json=target_spec.to_dict(),
            status=LineageStatus.PENDING,
        )
        if lineage.status in (LineageStatus.SUCCEEDED, LineageStatus.FAILED):
            lineage = await self._repository.create_or_load_lineage(
                poster_id=poster_id,
                branch_key=f"{target_spec.branch_key}:{uuid4().hex[:8]}",
                parent_lineage_id=lineage.lineage_id,
                reason=reason,
                target_spec_hash=target_spec_hash,
                target_spec_json=target_spec.to_dict(),
                status=LineageStatus.PENDING,
            )
        return WorkflowPlan(
            lineage=lineage,
            target_spec=target_spec,
            target_spec_hash=target_spec_hash,
            spawn_idempotency_key=self.spawn_idempotency_key(
                poster_id=poster_id,
                branch_key=target_spec.branch_key,
                target_spec_hash=target_spec_hash,
                lineage_id=lineage.lineage_id,
            ),
        )

    @staticmethod
    def spawn_idempotency_key(
        *,
        poster_id: str,
        branch_key: str,
        target_spec_hash: str,
        lineage_id: str,
    ) -> str:
        raw = f"{poster_id}:{branch_key}:{target_spec_hash}:{lineage_id}"
        return sha256(raw.encode("utf-8")).hexdigest()
