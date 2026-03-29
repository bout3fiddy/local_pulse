"""Shared graph-backed step execution helpers."""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import inspect
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from local_pulse.pipeline.enrichment.graph import EnrichmentArtifact, EnrichmentGraphRepository
from local_pulse.pipeline.enrichment.graph.models import StepAttemptStatus
from local_pulse.pipeline.enrichment.workflow import (
    WORKFLOW_STEP_ORDER,
    ArtifactQuality,
    ArtifactSourceKind,
    StepKey,
    TargetSpec,
    compute_step_revision_hash,
    get_step_definition,
)
from local_pulse.pipeline.enrichment.workflow._hashing import stable_hash


@dataclass(frozen=True)
class ArtifactComputation:
    """Computed step payload plus graph persistence metadata."""

    payload_json: dict[str, Any]
    quality_state: ArtifactQuality = ArtifactQuality.SUCCESS
    source_kind: ArtifactSourceKind = ArtifactSourceKind.FRESH
    metadata_json: dict[str, Any] = field(default_factory=dict)


ArtifactComputer = Callable[[], Awaitable[ArtifactComputation] | ArtifactComputation]


@dataclass(frozen=True)
class StepArtifactResult:
    """Result of a step execution after reuse or fresh computation."""

    artifact: EnrichmentArtifact
    reused: bool
    step_revision_hash: str
    dependency_fingerprint: str


class GraphStepExecutor:
    """Exact-match reuse and attempt tracking for graph-backed workflow steps."""

    def __init__(
        self,
        *,
        repository: EnrichmentGraphRepository,
        target_spec: TargetSpec,
        lineage_id: str,
    ) -> None:
        self._repository = repository
        self._target_spec = target_spec
        self._lineage_id = lineage_id

    async def execute_artifact_step(
        self,
        *,
        step_key: StepKey,
        subject_key: str,
        dependency_artifacts: list[EnrichmentArtifact],
        computer: ArtifactComputer,
        semantic_inputs: dict[str, Any] | None = None,
        provider_name: str | None = None,
        allow_reuse: bool = True,
    ) -> StepArtifactResult:
        step_definition = get_step_definition(step_key)
        step_revision_hash = compute_step_revision_hash(
            step_key,
            self._target_spec,
            provider_name=provider_name,
            semantic_inputs=semantic_inputs,
        )
        dependency_fingerprint = self._dependency_fingerprint(dependency_artifacts)

        should_try_reuse = allow_reuse and not self._is_forced_recompute(step_key)
        if should_try_reuse:
            reusable = await self._repository.lookup_reusable_artifact(
                subject_type=step_definition.subject_type.value,
                subject_key=subject_key,
                step_key=step_key.value,
                step_revision_hash=step_revision_hash,
                dependency_fingerprint=dependency_fingerprint,
            )
            if reusable is not None:
                attempt = await self._repository.record_step_attempt_started(
                    lineage_id=self._lineage_id,
                    step_key=step_key.value,
                    subject_type=step_definition.subject_type.value,
                    subject_key=subject_key,
                    step_revision_hash=step_revision_hash,
                    dependency_fingerprint=dependency_fingerprint,
                    source_kind=ArtifactSourceKind.REUSED_ARTIFACT,
                    source_artifact_id=reusable.artifact_id,
                    metadata_json={"reused": True},
                )
                await self._repository.complete_step_attempt(
                    attempt.attempt_id,
                    status=StepAttemptStatus.REUSED,
                    artifact_id=reusable.artifact_id,
                    source_kind=ArtifactSourceKind.REUSED_ARTIFACT,
                    source_artifact_id=reusable.artifact_id,
                    metadata_json={"reused": True},
                )
                return StepArtifactResult(
                    artifact=reusable,
                    reused=True,
                    step_revision_hash=step_revision_hash,
                    dependency_fingerprint=dependency_fingerprint,
                )

        attempt = await self._repository.record_step_attempt_started(
            lineage_id=self._lineage_id,
            step_key=step_key.value,
            subject_type=step_definition.subject_type.value,
            subject_key=subject_key,
            step_revision_hash=step_revision_hash,
            dependency_fingerprint=dependency_fingerprint,
            metadata_json={"reused": False},
        )

        try:
            computed = computer()
            if inspect.isawaitable(computed):
                computed = await computed
            artifact = await self._repository.create_or_load_artifact(
                producer_lineage_id=self._lineage_id,
                step_key=step_key.value,
                artifact_kind=step_definition.artifact_kind.value,
                subject_type=step_definition.subject_type.value,
                subject_key=subject_key,
                step_revision_hash=step_revision_hash,
                dependency_fingerprint=dependency_fingerprint,
                quality_state=computed.quality_state,
                source_kind=computed.source_kind,
                content_hash=self._content_hash(computed.payload_json),
                payload_json=computed.payload_json,
                metadata_json=computed.metadata_json,
            )
            if dependency_artifacts:
                await asyncio.gather(
                    *(
                        self._repository.attach_dependency_edge(
                            artifact_id=artifact.artifact_id,
                            dependency_artifact_id=dep.artifact_id,
                            edge_role="depends_on",
                        )
                        for dep in dependency_artifacts
                    )
                )
            await self._repository.complete_step_attempt(
                attempt.attempt_id,
                status=StepAttemptStatus.SUCCEEDED,
                artifact_id=artifact.artifact_id,
                source_kind=computed.source_kind,
                source_artifact_id=None,
                metadata_json=computed.metadata_json,
            )
            return StepArtifactResult(
                artifact=artifact,
                reused=False,
                step_revision_hash=step_revision_hash,
                dependency_fingerprint=dependency_fingerprint,
            )
        except Exception as exc:
            with contextlib.suppress(Exception):
                await self._repository.complete_step_attempt(
                    attempt.attempt_id,
                    status=StepAttemptStatus.FAILED,
                    error_code=type(exc).__name__,
                    error_message=str(exc),
                    error_details={"step_key": step_key.value},
                )
            raise

    def _is_forced_recompute(self, step_key: StepKey) -> bool:
        recompute_from_step = self._target_spec.recompute_from_step
        if not recompute_from_step:
            return False

        try:
            forced_index = WORKFLOW_STEP_ORDER.index(recompute_from_step)
        except ValueError:
            return False
        return WORKFLOW_STEP_ORDER.index(step_key.value) >= forced_index

    @staticmethod
    def _dependency_fingerprint(dependency_artifacts: list[EnrichmentArtifact]) -> str:
        identity = "|".join(
            sorted(
                f"{artifact.artifact_id}:{artifact.content_hash}"
                for artifact in dependency_artifacts
            )
        )
        return hashlib.sha256(identity.encode("utf-8")).hexdigest()

    @staticmethod
    def _content_hash(payload_json: dict[str, Any]) -> str:
        return stable_hash(payload_json)
