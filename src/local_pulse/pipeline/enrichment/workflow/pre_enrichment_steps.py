"""Graph-backed pre-enrichment workflow steps."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from local_pulse.pipeline.enrichment.graph import EnrichmentArtifact, PublicationService
from local_pulse.pipeline.enrichment.graph.repository import EnrichmentGraphRepository
from local_pulse.pipeline.enrichment.pre_enrichment import ScrapeContext
from local_pulse.pipeline.enrichment.repositories.base_repository import StatusUpdater
from local_pulse.pipeline.enrichment.wiring import build_pre_enrichment_processor
from local_pulse.pipeline.enrichment.workflow import ArtifactQuality, StepKey, TargetSpec
from local_pulse.pipeline.enrichment.workflow.entity_subjects import poster_subject_key
from local_pulse.pipeline.enrichment.workflow.executor import (
    ArtifactComputation,
    GraphStepExecutor,
)
from local_pulse.pipeline.enrichment.workflow.pre_enrichment_publish import (
    PreEnrichmentPublisher,
)


@dataclass(frozen=True)
class PreEnrichmentArtifacts:
    source_snapshot: EnrichmentArtifact
    scrape_bundle: EnrichmentArtifact
    vision_result: EnrichmentArtifact
    moderation_result: EnrichmentArtifact
    event_set: EnrichmentArtifact | None
    context_document: EnrichmentArtifact | None
    venue_resolution: EnrichmentArtifact | None
    pre_enrichment_bundle: EnrichmentArtifact


class PreEnrichmentWorkflow:
    """Execute graph-backed pre-enrichment with replay-safe publication."""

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
        self._processor = build_pre_enrichment_processor(db_pool, config)
        self._executor = GraphStepExecutor(
            repository=repository,
            target_spec=target_spec,
            lineage_id=lineage_id,
        )
        self._publisher = PreEnrichmentPublisher(
            repository=repository,
            publication_service=publication_service,
            status_updater=StatusUpdater(db_pool),
            event_repository=self._processor.event_repo,
            venue_resolver=self._processor.venue_resolver,
            organizer_storage=self._processor.organizer_storage,
            organizer_model=config.multimodal_model,
        )

    async def run(self, poster_id: str) -> PreEnrichmentArtifacts:
        subject_key = poster_subject_key(poster_id)

        source_snapshot = await self._executor.execute_artifact_step(
            step_key=StepKey.CAPTURE_SOURCE_SNAPSHOT,
            subject_key=subject_key,
            dependency_artifacts=[],
            computer=lambda: self._capture_source_snapshot(poster_id),
            allow_reuse=False,
        )

        scrape_bundle = await self._executor.execute_artifact_step(
            step_key=StepKey.BUILD_SCRAPE_BUNDLE,
            subject_key=subject_key,
            dependency_artifacts=[source_snapshot.artifact],
            computer=lambda: self._build_scrape_bundle(source_snapshot.artifact.payload_json),
        )

        vision_result = await self._executor.execute_artifact_step(
            step_key=StepKey.RUN_ORGANIZER_AGENT,
            subject_key=subject_key,
            dependency_artifacts=[source_snapshot.artifact, scrape_bundle.artifact],
            computer=lambda: self._run_organizer_agent(
                poster_id=poster_id,
                source_snapshot=source_snapshot.artifact.payload_json,
                scrape_bundle=scrape_bundle.artifact.payload_json,
            ),
        )

        moderation_result = await self._executor.execute_artifact_step(
            step_key=StepKey.RUN_MODERATION,
            subject_key=subject_key,
            dependency_artifacts=[vision_result.artifact],
            computer=lambda: self._run_moderation(vision_result.artifact.payload_json),
        )

        event_set: EnrichmentArtifact | None = None
        context_document: EnrichmentArtifact | None = None
        venue_resolution: EnrichmentArtifact | None = None
        if moderation_result.artifact.payload_json.get("is_safe", False):
            event_set = (
                await self._executor.execute_artifact_step(
                    step_key=StepKey.EXTRACT_EVENT_SET,
                    subject_key=subject_key,
                    dependency_artifacts=[vision_result.artifact, moderation_result.artifact],
                    computer=lambda: ArtifactComputation(
                        payload_json={
                            "events": vision_result.artifact.payload_json.get(
                                "vision_result", {}
                            ).get("events", [])
                        }
                    ),
                )
            ).artifact

            context_document = (
                await self._executor.execute_artifact_step(
                    step_key=StepKey.BUILD_CONTEXT_DOCUMENT,
                    subject_key=subject_key,
                    dependency_artifacts=[vision_result.artifact, scrape_bundle.artifact],
                    computer=lambda: self._build_context_document(
                        source_snapshot=source_snapshot.artifact.payload_json,
                        scrape_payload=scrape_bundle.artifact.payload_json,
                        vision_payload=vision_result.artifact.payload_json,
                    ),
                )
            ).artifact

            venue_resolution = (
                await self._executor.execute_artifact_step(
                    step_key=StepKey.RESOLVE_VENUE,
                    subject_key=subject_key,
                    dependency_artifacts=[vision_result.artifact, context_document],
                    computer=lambda: self._resolve_venue(
                        source_snapshot=source_snapshot.artifact.payload_json,
                        vision_payload=vision_result.artifact.payload_json,
                    ),
                )
            ).artifact

        bundle_artifact = await self._assemble_bundle(
            poster_id=poster_id,
            source_snapshot=source_snapshot.artifact,
            vision_result=vision_result.artifact,
            moderation_result=moderation_result.artifact,
            event_set=event_set,
            context_document=context_document,
            venue_resolution=venue_resolution,
        )

        await self._publisher.publish(
            poster_id=poster_id,
            lineage_id=self._executor._lineage_id,  # noqa: SLF001 - shared workflow state
            bundle_artifact=bundle_artifact,
        )

        return PreEnrichmentArtifacts(
            source_snapshot=source_snapshot.artifact,
            scrape_bundle=scrape_bundle.artifact,
            vision_result=vision_result.artifact,
            moderation_result=moderation_result.artifact,
            event_set=event_set,
            context_document=context_document,
            venue_resolution=venue_resolution,
            pre_enrichment_bundle=bundle_artifact,
        )

    async def _capture_source_snapshot(self, poster_id: str) -> ArtifactComputation:
        metadata = await self._processor._load_metadata(poster_id)
        if not metadata:
            raise ValueError(f"Poster not found: {poster_id}")
        payload = dict(metadata)
        payload["user_urls"] = (
            self._processor._flatten_urls(metadata.get("user_provided_urls")) or []
        )
        return ArtifactComputation(payload_json=payload)

    async def _build_scrape_bundle(self, source_snapshot: dict[str, Any]) -> ArtifactComputation:
        context = ScrapeContext(
            user_urls=list(source_snapshot.get("user_urls") or []),
            website_url=source_snapshot.get("website_url"),
            poster_id=str(source_snapshot["poster_id"]),
            run_id=f"source:{source_snapshot['poster_id']}",
            stage=self._processor.stage_name,
        )
        scraped_content, event_page_content = await self._processor._run_initial_scrape_stage(
            context=context,
            poster_text=source_snapshot.get("extra_context"),
        )
        return ArtifactComputation(
            payload_json={
                "scraped_content": scraped_content,
                "event_page_content": event_page_content,
                "website_url": source_snapshot.get("website_url"),
                "user_urls": source_snapshot.get("user_urls", []),
            }
        )

    async def _run_organizer_agent(
        self,
        *,
        poster_id: str,
        source_snapshot: dict[str, Any],
        scrape_bundle: dict[str, Any],
    ) -> ArtifactComputation:
        (
            organizer_result,
            error,
            organizer_processing_time,
        ) = await self._processor._run_organizer_agent_analysis(
            metadata=source_snapshot,
            scraped_content=str(scrape_bundle.get("scraped_content") or ""),
            poster_id=poster_id,
            run_id=f"vision:{poster_id}",
            stage=self._processor.stage_name,
        )
        if error:
            raise ValueError(error)
        return ArtifactComputation(
            payload_json={
                "vision_result": organizer_result,
                "vision_processing_time": organizer_processing_time,
            }
        )

    async def _run_moderation(self, vision_payload: dict[str, Any]) -> ArtifactComputation:
        moderation_result = self._processor.content_moderator.check(
            vision_payload.get("vision_result", {})
        )
        payload = {
            "is_safe": moderation_result.is_safe,
            "rejection_reason": moderation_result.rejection_reason,
            "rejection_details": moderation_result.rejection_details,
        }
        quality = ArtifactQuality.SUCCESS if moderation_result.is_safe else ArtifactQuality.FILTERED
        return ArtifactComputation(payload_json=payload, quality_state=quality)

    async def _assemble_bundle(
        self,
        *,
        poster_id: str,
        source_snapshot: EnrichmentArtifact,
        vision_result: EnrichmentArtifact,
        moderation_result: EnrichmentArtifact,
        event_set: EnrichmentArtifact | None,
        context_document: EnrichmentArtifact | None,
        venue_resolution: EnrichmentArtifact | None,
    ) -> EnrichmentArtifact:
        dependency_artifacts = [vision_result, moderation_result]
        if event_set is not None:
            dependency_artifacts.append(event_set)
        if context_document is not None:
            dependency_artifacts.append(context_document)
        if venue_resolution is not None:
            dependency_artifacts.append(venue_resolution)
        source_payload = source_snapshot.payload_json
        vision_payload = vision_result.payload_json
        moderation_payload = moderation_result.payload_json

        async def _build() -> ArtifactComputation:
            payload: dict[str, Any] = {
                "poster_id": poster_id,
                "vision_result": vision_payload.get("vision_result", {}),
                "vision_processing_time": vision_payload.get("vision_processing_time", 0.0),
                "location_hint": source_payload.get("location_hint"),
                "venue_data": source_payload.get("venue_data"),
                "is_safe": moderation_payload.get("is_safe", False),
                "rejection_reason": moderation_payload.get("rejection_reason"),
                "rejection_details": moderation_payload.get("rejection_details"),
            }

            if moderation_payload.get("is_safe", False):
                payload["events"] = (
                    [] if event_set is None else event_set.payload_json.get("events", [])
                )
                payload["context_document"] = (
                    ""
                    if context_document is None
                    else context_document.payload_json.get("context_document", "")
                )
                payload["venue_entity"] = (
                    None
                    if venue_resolution is None
                    else venue_resolution.payload_json.get("venue_entity")
                )
                payload["venue_data"] = (
                    source_payload.get("venue_data")
                    if venue_resolution is None
                    else venue_resolution.payload_json.get("venue_data")
                )
            else:
                payload["events"] = []

            quality = (
                ArtifactQuality.SUCCESS
                if moderation_payload.get("is_safe", False)
                else ArtifactQuality.FILTERED
            )
            return ArtifactComputation(payload_json=payload, quality_state=quality)

        result = await self._executor.execute_artifact_step(
            step_key=StepKey.ASSEMBLE_PRE_ENRICHMENT_BUNDLE,
            subject_key=poster_subject_key(poster_id),
            dependency_artifacts=dependency_artifacts,
            computer=_build,
        )
        return result.artifact

    async def _build_context_document(
        self,
        *,
        source_snapshot: dict[str, Any],
        scrape_payload: dict[str, Any],
        vision_payload: dict[str, Any],
    ) -> ArtifactComputation:
        context = ScrapeContext(
            user_urls=list(source_snapshot.get("user_urls") or []),
            website_url=source_snapshot.get("website_url"),
            poster_id=str(source_snapshot["poster_id"]),
            run_id=f"context:{source_snapshot['poster_id']}",
            stage=self._processor.stage_name,
        )
        scraped_content, event_page_content = await self._processor._retry_scrape_with_vision_text(
            context=context,
            vision_result=vision_payload.get("vision_result", {}),
            scraped_content=str(scrape_payload.get("scraped_content") or ""),
            event_page_content=str(scrape_payload.get("event_page_content") or ""),
        )
        context_document = self._processor._build_context_doc(
            vision_result=vision_payload.get("vision_result", {}),
            scraped_content=scraped_content,
            event_page_content=event_page_content,
            metadata=source_snapshot,
        )
        return ArtifactComputation(
            payload_json={
                "context_document": context_document,
                "scraped_content": scraped_content,
                "event_page_content": event_page_content,
            }
        )

    async def _resolve_venue(
        self,
        *,
        source_snapshot: dict[str, Any],
        vision_payload: dict[str, Any],
    ) -> ArtifactComputation:
        vision_result = vision_payload.get("vision_result", {})
        venue_entity, venue_data = await self._processor._resolve_venue_pipeline(
            entities=vision_result.get("entities", []),
            location_hint=source_snapshot.get("location_hint"),
            poster_text=vision_result.get("poster_text", ""),
            user_urls=source_snapshot.get("user_urls"),
            website_url=source_snapshot.get("website_url"),
            venue_data=source_snapshot.get("venue_data"),
        )
        return ArtifactComputation(
            payload_json={
                "venue_entity": venue_entity,
                "venue_data": venue_data,
            }
        )
