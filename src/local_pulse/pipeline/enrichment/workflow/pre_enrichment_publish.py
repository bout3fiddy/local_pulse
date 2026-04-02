"""Replay-safe projection publication for pre-enrichment artifacts."""

from __future__ import annotations

from typing import Any

import asyncpg

from local_pulse.pipeline.enrichment.graph import (
    EnrichmentArtifact,
    EnrichmentGraphRepository,
    PublicationService,
)
from local_pulse.pipeline.enrichment.protocols import VenueEntityStoreRequest
from local_pulse.pipeline.enrichment.repositories.base_repository import StatusUpdater
from local_pulse.pipeline.enrichment.services.organizer_agent_storage import (
    OrganizerAgentStorage,
    OrganizerAgentStorageInput,
)
from local_pulse.pipeline.enrichment.workflow import MilestoneKey


class PreEnrichmentPublisher:
    """Publish current pre-enrichment projections from immutable artifacts."""

    def __init__(
        self,
        *,
        repository: EnrichmentGraphRepository,
        publication_service: PublicationService,
        status_updater: StatusUpdater,
        event_repository: Any,
        venue_resolver: Any,
        organizer_storage: OrganizerAgentStorage,
        organizer_model: str,
    ) -> None:
        self._repository = repository
        self._publication_service = publication_service
        self._status_updater = status_updater
        self._event_repository = event_repository
        self._venue_resolver = venue_resolver
        self._organizer_storage = organizer_storage
        self._organizer_model = organizer_model

    async def publish(
        self,
        *,
        poster_id: str,
        lineage_id: str,
        bundle_artifact: EnrichmentArtifact,
    ) -> None:
        payload = bundle_artifact.payload_json
        is_safe = bool(payload.get("is_safe", False))
        event_type = payload.get("vision_result", {}).get("vision_context", {}).get("event_type")

        async def _apply(conn: asyncpg.Connection) -> None:
            await self._organizer_storage.store(
                OrganizerAgentStorageInput(
                    poster_id=poster_id,
                    vision_model=self._organizer_model,
                    vision_result=payload.get("vision_result", {}),
                    context_doc=payload.get("context_document", ""),
                    processing_time=float(payload.get("vision_processing_time", 0.0)),
                    is_safe=is_safe,
                    rejection_reason=payload.get("rejection_reason"),
                    rejection_details=payload.get("rejection_details"),
                ),
                conn=conn,
            )

            if is_safe:
                await self._event_repository.store_events(
                    poster_id,
                    payload.get("events", []),
                    conn=conn,
                )
                venue_entity = payload.get("venue_entity")
                if venue_entity:
                    await self._venue_resolver.store_venue_entity(
                        VenueEntityStoreRequest(
                            poster_id=poster_id,
                            venue_entity=venue_entity,
                            venue_data=payload.get("venue_data"),
                            location_hint=payload.get("location_hint"),
                            conn=conn,
                        )
                    )
                await self._status_updater.update_poster_status_with_conn(
                    conn,
                    poster_id,
                    "pending_enrichment",
                )
            else:
                await self._status_updater.update_poster_status_with_conn(
                    conn,
                    poster_id,
                    "rejected",
                )

        await self._publication_service.publish(
            poster_id=poster_id,
            milestone_key=MilestoneKey.PRE_ENRICHMENT,
            lineage_id=lineage_id,
            source_artifact_id=bundle_artifact.artifact_id,
            idempotency_key=f"pre:{poster_id}:{bundle_artifact.artifact_id}",
            payload_json={
                "artifact_id": bundle_artifact.artifact_id,
                "is_safe": is_safe,
            },
            apply_publication=_apply,
        )

        if is_safe and isinstance(event_type, str) and event_type:
            await self._organizer_storage.register_event_type(event_type)
