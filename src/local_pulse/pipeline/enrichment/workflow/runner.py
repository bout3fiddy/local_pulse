"""Graph-backed enrichment workflow runner."""

from __future__ import annotations

import contextlib
from dataclasses import dataclass
from typing import Any

from local_pulse.pipeline.enrichment.graph import (
    EnrichmentGraphRepository,
    LineageStatus,
    PublicationService,
    SelectionService,
)
from local_pulse.pipeline.enrichment.workflow import TargetSpec, build_default_target_spec
from local_pulse.pipeline.enrichment.workflow.compile_steps import CompileWorkflow
from local_pulse.pipeline.enrichment.workflow.deep_enrichment_steps import (
    DeepEnrichmentWorkflow,
)
from local_pulse.pipeline.enrichment.workflow.planner import WorkflowPlanner
from local_pulse.pipeline.enrichment.workflow.pre_enrichment_steps import (
    PreEnrichmentWorkflow,
)


@dataclass(frozen=True)
class WorkflowRunResult:
    """Compatibility result for runner callers and Absurd task handlers."""

    success: bool
    poster_id: str
    lineage_id: str
    final_error: str | None = None
    rejected: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "success": self.success,
            "poster_id": self.poster_id,
            "lineage_id": self.lineage_id,
            "final_error": self.final_error,
            "rejected": self.rejected,
        }


class WorkflowRunner:
    """Run the full graph-backed enrichment workflow for one poster lineage."""

    def __init__(self, *, db_pool: Any, config: Any) -> None:
        self._repository = EnrichmentGraphRepository(db_pool)
        self._publication_service = PublicationService(
            self._repository,
            SelectionService(self._repository),
        )
        self._planner = WorkflowPlanner(self._repository)
        self._db_pool = db_pool
        self._config = config

    @property
    def planner(self) -> WorkflowPlanner:
        return self._planner

    @property
    def repository(self) -> EnrichmentGraphRepository:
        return self._repository

    async def run(
        self,
        poster_id: str,
        *,
        target_spec: TargetSpec | None = None,
        reason: str = "manual",
        lineage_id: str | None = None,
    ) -> WorkflowRunResult:
        resolved_spec = target_spec or build_default_target_spec()
        if lineage_id is not None:
            active_lineage_id = lineage_id
        else:
            plan = await self._planner.ensure_lineage(
                poster_id=poster_id,
                target_spec=resolved_spec,
                reason=reason,
            )
            active_lineage_id = plan.lineage.lineage_id

        try:
            await self._repository.update_lineage_status(
                active_lineage_id,
                status=LineageStatus.RUNNING,
            )
            pre = PreEnrichmentWorkflow(
                db_pool=self._db_pool,
                config=self._config,
                repository=self._repository,
                publication_service=self._publication_service,
                target_spec=resolved_spec,
                lineage_id=active_lineage_id,
            )
            pre_artifacts = await pre.run(poster_id)

            rejected = not bool(
                pre_artifacts.pre_enrichment_bundle.payload_json.get("is_safe", False)
            )
            if rejected:
                await self._repository.update_lineage_status(
                    active_lineage_id,
                    status=LineageStatus.SUCCEEDED,
                )
                return WorkflowRunResult(
                    success=True,
                    poster_id=poster_id,
                    lineage_id=active_lineage_id,
                    rejected=True,
                )

            deep = DeepEnrichmentWorkflow(
                db_pool=self._db_pool,
                config=self._config,
                repository=self._repository,
                publication_service=self._publication_service,
                target_spec=resolved_spec,
                lineage_id=active_lineage_id,
            )
            deep_artifacts = await deep.run(
                poster_id=poster_id,
                source_snapshot=pre_artifacts.source_snapshot,
                vision_result=pre_artifacts.vision_result,
                pre_bundle=pre_artifacts.pre_enrichment_bundle,
            )

            compile_workflow = CompileWorkflow(
                db_pool=self._db_pool,
                config=self._config,
                repository=self._repository,
                publication_service=self._publication_service,
                target_spec=resolved_spec,
                lineage_id=active_lineage_id,
            )
            await compile_workflow.run(
                poster_id=poster_id,
                source_snapshot=pre_artifacts.source_snapshot,
                vision_result=pre_artifacts.vision_result,
                context_document=pre_artifacts.context_document
                or pre_artifacts.pre_enrichment_bundle,
                entity_set=deep_artifacts.entity_set,
            )

            await self._repository.update_lineage_status(
                active_lineage_id,
                status=LineageStatus.SUCCEEDED,
            )
            return WorkflowRunResult(
                success=True,
                poster_id=poster_id,
                lineage_id=active_lineage_id,
            )
        except Exception as exc:
            with contextlib.suppress(Exception):
                await self._repository.update_lineage_status(
                    active_lineage_id,
                    status=LineageStatus.FAILED,
                )
            return WorkflowRunResult(
                success=False,
                poster_id=poster_id,
                lineage_id=active_lineage_id,
                final_error=str(exc),
            )
