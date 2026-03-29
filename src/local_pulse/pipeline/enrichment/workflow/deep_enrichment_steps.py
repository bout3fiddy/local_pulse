"""Graph-backed deep-enrichment workflow steps."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from local_pulse.pipeline.enrichment.graph import EnrichmentArtifact, PublicationService
from local_pulse.pipeline.enrichment.graph.repository import EnrichmentGraphRepository
from local_pulse.pipeline.enrichment.repositories.base_repository import StatusUpdater
from local_pulse.pipeline.enrichment.services.entity_enrichment_runner import EnrichmentContext
from local_pulse.pipeline.enrichment.wiring import build_deep_enrichment_processor
from local_pulse.pipeline.enrichment.workflow import (
    ArtifactQuality,
    MilestoneKey,
    SelectionRole,
    StepKey,
    TargetSpec,
)
from local_pulse.pipeline.enrichment.workflow._hashing import stable_hash
from local_pulse.pipeline.enrichment.workflow.entity_subjects import (
    build_poster_entity_subjects,
    poster_subject_key,
    provider_subject_key,
)
from local_pulse.pipeline.enrichment.workflow.executor import (
    ArtifactComputation,
    GraphStepExecutor,
)


@dataclass(frozen=True)
class ProviderResultPayload:
    """Lightweight carrier for provider result data used by _apply_provider_result."""

    provider_name: str
    provider_data: dict[str, Any] = field(default_factory=dict)
    description: str | None = None


@dataclass(frozen=True)
class DeepEnrichmentArtifacts:
    entity_candidate_set: EnrichmentArtifact
    entity_set: EnrichmentArtifact


class DeepEnrichmentWorkflow:
    """Execute graph-backed deep-enrichment with deterministic publication."""

    def __init__(
        self,
        *,
        db_pool: Any,
        config: Any,
        repository: EnrichmentGraphRepository,
        publication_service: PublicationService,
        target_spec: TargetSpec,
        lineage_id: str,
    ) -> None:
        self._processor = build_deep_enrichment_processor(db_pool, config)
        self._repository = repository
        self._publication_service = publication_service
        self._status_updater = StatusUpdater(db_pool)
        self._executor = GraphStepExecutor(
            repository=repository,
            target_spec=target_spec,
            lineage_id=lineage_id,
        )
        self._target_spec = target_spec
        self._lineage_id = lineage_id

    async def run(
        self,
        *,
        poster_id: str,
        source_snapshot: EnrichmentArtifact,
        vision_result: EnrichmentArtifact,
        pre_bundle: EnrichmentArtifact,
    ) -> DeepEnrichmentArtifacts:
        candidate_artifact = await self._executor.execute_artifact_step(
            step_key=StepKey.RANK_ENTITY_CANDIDATES,
            subject_key=poster_subject_key(poster_id),
            dependency_artifacts=[pre_bundle],
            computer=lambda: self._rank_candidates(
                source_snapshot=source_snapshot.payload_json,
                vision_result=vision_result.payload_json.get("vision_result", {}),
            ),
        )

        candidate_payload = candidate_artifact.artifact.payload_json
        candidates = candidate_payload.get("entities", [])
        provider_artifacts_by_entity: dict[str, list[EnrichmentArtifact]] = {
            str(entity["workflow_subject_key"]): [] for entity in candidates
        }
        provider_reused_by_entity: dict[str, list[bool]] = {
            str(entity["workflow_subject_key"]): [] for entity in candidates
        }

        # Pre-computed context shared across all candidates (avoids per-candidate re-extraction)
        shared_context = self._build_shared_context(
            source_snapshot=source_snapshot.payload_json,
            search_context=candidate_payload.get("search_context"),
            region=candidate_payload.get("region"),
        )

        for candidate in candidates:
            entity_subject_key = str(candidate["workflow_subject_key"])
            providers = self._processor._provider_registry.get_providers_for(  # noqa: SLF001
                str(candidate.get("entity_type") or "")
            )
            provider_payload = self._build_provider_payload(
                candidate, shared_context=shared_context
            )
            for provider in providers:
                try:
                    provider_result = await self._executor.execute_artifact_step(
                        step_key=StepKey.RUN_PROVIDER_RESULT,
                        subject_key=provider_subject_key(
                            entity_subject_key, provider.provider_name
                        ),
                        dependency_artifacts=[candidate_artifact.artifact],
                        semantic_inputs={"entity_subject_key": entity_subject_key},
                        provider_name=provider.provider_name,
                        computer=lambda provider=provider,
                        provider_payload=provider_payload: self._run_provider(
                            provider=provider,
                            provider_payload=provider_payload,
                            poster_id=poster_id,
                        ),
                        allow_reuse=not self._target_spec.bypass_advisory_cache,
                    )
                except Exception:
                    continue
                provider_artifacts_by_entity[entity_subject_key].append(provider_result.artifact)
                provider_reused_by_entity[entity_subject_key].append(provider_result.reused)

        merged_artifacts: list[EnrichmentArtifact] = []
        for candidate in candidates:
            entity_subject_key = str(candidate["workflow_subject_key"])
            dependencies = provider_artifacts_by_entity.get(entity_subject_key, [])
            reused_flags = provider_reused_by_entity.get(entity_subject_key, [])
            merged = await self._executor.execute_artifact_step(
                step_key=StepKey.MERGE_RESOLVED_ENTITY,
                subject_key=entity_subject_key,
                dependency_artifacts=dependencies,
                semantic_inputs={
                    "candidate_identity": stable_hash(candidate),
                },
                computer=lambda candidate=candidate,
                dependencies=dependencies,
                reused_flags=reused_flags: self._merge_entity(
                    candidate,
                    dependencies,
                    reused_flags=reused_flags,
                ),
            )
            if merged.artifact.payload_json.get("has_usable_entity", False):
                merged_artifacts.append(merged.artifact)

        frozen_merged = list(merged_artifacts)
        entity_set = await self._executor.execute_artifact_step(
            step_key=StepKey.ASSEMBLE_ENTITY_SET,
            subject_key=poster_subject_key(poster_id),
            dependency_artifacts=frozen_merged,
            computer=lambda _merged=frozen_merged: ArtifactComputation(
                payload_json={
                    "entities": [artifact.payload_json["entity"] for artifact in _merged],
                }
            ),
        )

        await self._publish(
            poster_id=poster_id,
            entity_set_artifact=entity_set.artifact,
        )

        return DeepEnrichmentArtifacts(
            entity_candidate_set=candidate_artifact.artifact,
            entity_set=entity_set.artifact,
        )

    async def _rank_candidates(
        self,
        *,
        source_snapshot: dict[str, Any],
        vision_result: dict[str, Any],
    ) -> ArtifactComputation:
        search_context, _event_location, event_title, performers = (
            self._processor._extract_event_context(  # noqa: SLF001
                vision_result
            )
        )
        top_entities = self._processor._select_top_entities(  # noqa: SLF001
            vision_result.get("entities", []),
            event_title=event_title,
            performers=performers,
        )
        subjects = build_poster_entity_subjects(top_entities)
        region = self._processor._extract_region(  # noqa: SLF001
            source_snapshot.get("location_hint"),
            region_code=source_snapshot.get("region"),
        )
        return ArtifactComputation(
            payload_json={
                "entities": [subject.entity for subject in subjects],
                "search_context": search_context,
                "region": region,
                "location_hint": source_snapshot.get("location_hint"),
                "user_provided_urls": source_snapshot.get("user_urls", []),
            }
        )

    def _build_shared_context(
        self,
        *,
        source_snapshot: dict[str, Any],
        search_context: str | None,
        region: str | None,
    ) -> EnrichmentContext:
        return EnrichmentContext(
            region=region or "",
            location_hint=source_snapshot.get("location_hint"),
            user_provided_urls=list(source_snapshot.get("user_urls") or []),
            poster_id=str(source_snapshot.get("poster_id") or ""),
            run_id=f"provider:{source_snapshot.get('poster_id')}",
            stage=self._processor.stage_name,
            force=self._target_spec.bypass_advisory_cache,
            search_context=search_context or "",
        )

    def _build_provider_payload(
        self,
        candidate: dict[str, Any],
        *,
        shared_context: EnrichmentContext,
    ) -> dict[str, Any]:
        return self._processor._enrichment_runner._build_provider_payload(  # noqa: SLF001
            candidate,
            context=shared_context,
        )

    async def _run_provider(
        self,
        *,
        provider: Any,
        provider_payload: dict[str, Any],
        poster_id: str,
    ) -> ArtifactComputation:
        result = await provider.enrich(
            provider_payload,
            poster_id=poster_id,
            run_id=f"provider:{poster_id}",
            stage=self._processor.stage_name,
        )
        if result is None:
            return ArtifactComputation(
                payload_json={
                    "provider_name": provider.provider_name,
                    "provider_data": {},
                    "description": "",
                    "has_useful_content": False,
                },
                quality_state=ArtifactQuality.EMPTY,
            )

        provider_payload_json = (
            result.provider_data if isinstance(result.provider_data, dict) else {}
        )
        enriched = {
            "description": result.description or "",
            "provider_data": provider_payload_json,
            "has_useful_content": bool(provider_payload_json or result.description),
            "provider_name": provider.provider_name,
        }
        quality = (
            ArtifactQuality.SUCCESS
            if enriched["has_useful_content"]
            else ArtifactQuality.LOW_QUALITY
        )
        return ArtifactComputation(payload_json=enriched, quality_state=quality)

    async def _merge_entity(
        self,
        candidate: dict[str, Any],
        provider_artifacts: list[EnrichmentArtifact],
        *,
        reused_flags: list[bool] | None = None,
    ) -> ArtifactComputation:
        enriched_state, descriptions = (
            self._processor._enrichment_runner._initialize_enriched_state(  # noqa: SLF001
                candidate
            )
        )
        for artifact in provider_artifacts:
            payload = artifact.payload_json
            provider_name = payload.get("provider_name")
            provider_data = payload.get("provider_data")
            if not isinstance(provider_name, str) or not isinstance(provider_data, dict):
                continue
            self._processor._enrichment_runner._apply_provider_result(  # noqa: SLF001
                enriched_state,
                descriptions,
                ProviderResultPayload(
                    provider_name=provider_name,
                    provider_data=provider_data,
                    description=payload.get("description"),
                ),
            )
        enriched_state["description"] = self._processor._enrichment_runner._select_description(  # noqa: SLF001
            descriptions
        )
        enriched_state["from_cache"] = (
            bool(provider_artifacts) and bool(reused_flags) and all(reused_flags)
        )
        has_useful_content = self._processor.entity_validator.has_useful_content(enriched_state)
        entity_payload = self._processor._enrichment_runner._build_enriched_entity_payload(  # noqa: SLF001
            candidate,
            enriched_state,
            default_importance=float(candidate.get("importance_score", 0.5)),
        )
        entity_payload["workflow_subject_key"] = candidate["workflow_subject_key"]
        quality = ArtifactQuality.SUCCESS if has_useful_content else ArtifactQuality.LOW_QUALITY
        return ArtifactComputation(
            payload_json={
                "entity": entity_payload,
                "has_usable_entity": has_useful_content,
            },
            quality_state=quality,
        )

    async def _publish(
        self,
        *,
        poster_id: str,
        entity_set_artifact: EnrichmentArtifact,
    ) -> None:
        async def _apply(conn: Any) -> None:
            await self._processor._entity_store.store_entities(  # noqa: SLF001
                poster_id,
                entity_set_artifact.payload_json.get("entities", []),
                conn=conn,
            )
            await self._status_updater.update_poster_status_with_conn(conn, poster_id, "enriched")

        selection_roles = (
            (SelectionRole.CURRENT,)
            if self._target_spec.update_current_without_promoted
            else (SelectionRole.CURRENT, SelectionRole.PROMOTED)
        )
        await self._publication_service.publish(
            poster_id=poster_id,
            milestone_key=MilestoneKey.DEEP_ENRICHMENT,
            lineage_id=self._lineage_id,
            source_artifact_id=entity_set_artifact.artifact_id,
            idempotency_key=f"deep:{poster_id}:{entity_set_artifact.artifact_id}",
            payload_json={"artifact_id": entity_set_artifact.artifact_id},
            selection_roles=selection_roles,
            apply_publication=_apply,
        )
