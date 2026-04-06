"""Graph-backed compile workflow steps."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import replace
from typing import Any

from local_pulse.pipeline.compiler.indexing_payload import build_indexing_payload
from local_pulse.pipeline.compiler.search_blob import build_search_blob_from_payload
from local_pulse.pipeline.enrichment.context.updater import update_with_enrichment
from local_pulse.pipeline.enrichment.copywriter.copywriter_agent import (
    CopywriterAgent,
    _parse_structured_output,
)
from local_pulse.pipeline.enrichment.graph import EnrichmentArtifact, PublicationService
from local_pulse.pipeline.enrichment.graph.repository import EnrichmentGraphRepository
from local_pulse.pipeline.enrichment.repositories.base_repository import StatusUpdater
from local_pulse.pipeline.enrichment.repositories.copywriter_repository import (
    CopywriterRepository,
)
from local_pulse.pipeline.enrichment.utils.json_utils import safe_json_loads
from local_pulse.pipeline.enrichment.workflow import StepKey, TargetSpec
from local_pulse.pipeline.enrichment.workflow.compile_publish import CompilePublisher
from local_pulse.pipeline.enrichment.workflow.entity_subjects import (
    build_subject_lookup,
    poster_subject_key,
)
from local_pulse.pipeline.enrichment.workflow.executor import (
    ArtifactComputation,
    GraphStepExecutor,
)


class CompileWorkflow:
    """Execute graph-backed compile and publish current projection state."""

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
        self._copywriter = CopywriterAgent(db_pool, config)
        self._executor = GraphStepExecutor(
            repository=repository,
            target_spec=target_spec,
            lineage_id=lineage_id,
        )
        self._publisher = CompilePublisher(
            repository=repository,
            publication_service=publication_service,
            copywriter_repository=CopywriterRepository(db_pool),
            status_updater=StatusUpdater(db_pool),
            target_spec=target_spec,
            lineage_id=lineage_id,
        )

    async def run(
        self,
        *,
        poster_id: str,
        source_snapshot: EnrichmentArtifact,
        vision_result: EnrichmentArtifact,
        context_document: EnrichmentArtifact,
        entity_set: EnrichmentArtifact,
    ) -> EnrichmentArtifact:
        result = await self._executor.execute_artifact_step(
            step_key=StepKey.RUN_COPYWRITER,
            subject_key=poster_subject_key(poster_id),
            dependency_artifacts=[source_snapshot, vision_result, context_document, entity_set],
            computer=lambda: self._run_copywriter(
                poster_id=poster_id,
                source_snapshot=source_snapshot.payload_json,
                vision_payload=vision_result.payload_json.get("vision_result", {}),
                context_payload=context_document.payload_json,
                entity_payload=entity_set.payload_json,
            ),
        )
        await self._publisher.publish(poster_id=poster_id, artifact=result.artifact)
        return result.artifact

    async def _run_copywriter(
        self,
        *,
        poster_id: str,
        source_snapshot: dict[str, Any],
        vision_payload: dict[str, Any],
        context_payload: dict[str, Any],
        entity_payload: dict[str, Any],
    ) -> ArtifactComputation:
        context_document = str(context_payload.get("context_document") or "")
        if not context_document:
            raise ValueError("No context document available for compile")

        # Rebuild ENTITIES section with enriched data from deep enrichment
        enriched_entities = entity_payload.get("entities", [])
        if enriched_entities:
            context_document = update_with_enrichment(context_document, enriched_entities)

        prompt = self._copywriter._build_prompt(context_document)  # noqa: SLF001
        raw_output = await self._copywriter._call_copywriter_llm(  # noqa: SLF001
            prompt,
            poster_id=poster_id,
            run_id=f"compile:{poster_id}",
        )
        structured_output = _parse_structured_output(raw_output)
        event_data = structured_output.event.model_dump(mode="python")
        entities_data = [entity.model_dump(mode="python") for entity in structured_output.entities]

        import logging

        _log = logging.getLogger(__name__)
        _log.info(
            "Copywriter LLM returned %d entities: %s",
            len(entities_data),
            [e.get("name") for e in entities_data],
        )

        aligned_entities = self._align_entities(entity_payload.get("entities", []), entities_data)
        _log.info(
            "After alignment: %d entities (from %d)", len(aligned_entities), len(entities_data)
        )
        normalized_venue_data = self._normalize_venue_data(source_snapshot.get("venue_data"))
        search_blob = self._build_search_blob(
            vision_result=vision_payload,
            venue_data=normalized_venue_data,
            event_data=event_data,
        )
        return ArtifactComputation(
            payload_json={
                "event": event_data,
                "entities": aligned_entities,
                "search_blob": search_blob,
                "venue_data": normalized_venue_data,
            }
        )

    def _align_entities(
        self,
        subject_entities: list[dict[str, Any]],
        compiled_entities: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        lookup = defaultdict(list)
        subject_lookup = build_subject_lookup(subject_entities)

        for subject_key, entity in subject_lookup.items():
            key = str(entity.get("name") or "").strip().lower()
            lookup[key].append(subject_key)

        aligned: list[dict[str, Any]] = []
        for entity in compiled_entities:
            key = str(entity.get("name") or "").strip().lower()
            subject_keys = lookup.get(key)
            if not subject_keys:
                continue
            subject_key = subject_keys.pop(0)
            payload = dict(entity)
            payload["workflow_subject_key"] = subject_key
            aligned.append(payload)

        return aligned

    def _build_search_blob(
        self,
        *,
        vision_result: dict[str, Any],
        venue_data: dict[str, Any] | None,
        event_data: dict[str, Any],
    ) -> dict[str, Any]:
        payload = build_indexing_payload(
            vision_result=vision_result,
            venue_data=venue_data,
        )
        payload = replace(
            payload,
            title=event_data.get("title") or payload.title,
            genre_tags=event_data.get("genre_tags") or payload.genre_tags,
            vibe_tags=event_data.get("vibe_tags") or payload.vibe_tags,
            type_tags=event_data.get("type_tags") or payload.type_tags,
        )
        description = event_data.get("description", "")
        extra = event_data.get("description_paragraphs", [])
        if extra:
            description += "\n\n" + "\n\n".join(extra)
        return build_search_blob_from_payload(payload, pulse_script=description)

    @staticmethod
    def _normalize_venue_data(venue_data: dict[str, Any] | str | None) -> dict[str, Any] | None:
        if isinstance(venue_data, dict):
            return venue_data
        if isinstance(venue_data, str):
            parsed = safe_json_loads(venue_data)
            if isinstance(parsed, dict):
                return parsed
        return None
