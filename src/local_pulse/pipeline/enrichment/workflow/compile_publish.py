"""Replay-safe projection publication for compiled workflow artifacts."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any

from local_pulse.pipeline.enrichment.graph import EnrichmentArtifact, EnrichmentGraphRepository
from local_pulse.pipeline.enrichment.graph.publication_service import PublicationService
from local_pulse.pipeline.enrichment.repositories.base_repository import StatusUpdater
from local_pulse.pipeline.enrichment.repositories.copywriter_repository import (
    CopywriterRepository,
)
from local_pulse.pipeline.enrichment.workflow import MilestoneKey, SelectionRole, TargetSpec

logger = logging.getLogger(__name__)


class CompilePublisher:
    """Publish compiled event copy through the shared graph publication journal."""

    def __init__(
        self,
        *,
        repository: EnrichmentGraphRepository,
        publication_service: PublicationService,
        copywriter_repository: CopywriterRepository,
        status_updater: StatusUpdater,
        target_spec: TargetSpec,
        lineage_id: str,
    ) -> None:
        self._repository = repository
        self._publication_service = publication_service
        self._copywriter_repository = copywriter_repository
        self._status_updater = status_updater
        self._target_spec = target_spec
        self._lineage_id = lineage_id

    async def publish(
        self,
        *,
        poster_id: str,
        artifact: EnrichmentArtifact,
    ) -> None:
        selection_roles = await self._selection_roles(poster_id)
        payload = artifact.payload_json

        async def _apply(conn: Any) -> None:
            event_data = payload.get("event", {})
            entities = payload.get("entities", [])
            await conn.execute(
                """
                UPDATE events
                SET description = COALESCE($2, description),
                    description_paragraphs = $3,
                    genre_tags = $4,
                    vibe_tags = $5,
                    type_tags = $6,
                    lineup_text = $7,
                    embed_urls = $8::jsonb,
                    updated_at = NOW()
                WHERE poster_id = $1
                """,
                poster_id,
                event_data.get("description"),
                event_data.get("description_paragraphs", []),
                event_data.get("genre_tags", []),
                event_data.get("vibe_tags", []),
                event_data.get("type_tags", []),
                event_data.get("lineup_text"),
                json.dumps(event_data.get("embed_urls", [])),
            )

            for entity in entities:
                subject_key = entity.get("workflow_subject_key")
                if not subject_key:
                    continue
                result = await conn.execute(
                    """
                    UPDATE entities
                    SET description = COALESCE($3, description),
                        urls = COALESCE($4::jsonb, urls),
                        updated_at = NOW()
                    WHERE poster_id = $1
                      AND workflow_subject_key = $2
                    """,
                    poster_id,
                    subject_key,
                    entity.get("description"),
                    json.dumps(entity["urls"]) if entity.get("urls") else None,
                )
                if result == "UPDATE 0":
                    logger.warning(
                        "No entity row for workflow_subject_key=%s (poster_id=%s) — "
                        "entity may have been deduplicated during persistence",
                        subject_key,
                        poster_id,
                    )

            prepared_search_blob = self._copywriter_repository._prepare_search_blob(  # noqa: SLF001
                payload.get("search_blob", {}),
                payload.get("venue_data"),
            )
            if self._copywriter_repository._should_store_search_blob(  # noqa: SLF001
                poster_id,
                prepared_search_blob,
            ):
                await conn.execute(
                    """
                    UPDATE posters
                    SET search_blob = $2::jsonb,
                        compiled_at = NOW(),
                        copywriter_version = 'structured_v1',
                        vision_status = 'completed',
                        updated_at = NOW()
                    WHERE poster_id = $1
                    """,
                    poster_id,
                    json.dumps(prepared_search_blob),
                )
                from local_pulse.shared.embedding_service import safe_compute_and_store_embedding

                await safe_compute_and_store_embedding(conn, poster_id, prepared_search_blob)

            await self._status_updater.update_poster_status_with_conn(conn, poster_id, "compiled")

        await self._publication_service.publish(
            poster_id=poster_id,
            milestone_key=MilestoneKey.COMPILED,
            lineage_id=self._lineage_id,
            source_artifact_id=artifact.artifact_id,
            idempotency_key=f"compile:{poster_id}:{artifact.artifact_id}",
            selection_roles=selection_roles,
            payload_json={
                "artifact_id": artifact.artifact_id,
                "selection_roles": [role.value for role in selection_roles],
            },
            apply_publication=_apply,
        )

    async def _selection_roles(self, poster_id: str) -> tuple[SelectionRole, ...]:
        if (
            self._target_spec.update_current_without_promoted
            or not self._target_spec.allow_auto_promotion
        ):
            return (SelectionRole.CURRENT,)

        edit_row = await self._repository.fetch_one(
            """
            SELECT last_edited_at
            FROM posters
            WHERE poster_id = $1
            LIMIT 1
            """,
            poster_id,
        )
        promoted_row = await self._repository.fetch_one(
            """
            SELECT created_at
            FROM enrichment_publications
            WHERE poster_id = $1
              AND milestone_key = $2
              AND selection_role = $3
            ORDER BY created_at DESC
            LIMIT 1
            """,
            poster_id,
            MilestoneKey.COMPILED.value,
            SelectionRole.PROMOTED.value,
        )

        last_edited_at = edit_row["last_edited_at"] if edit_row else None
        last_promoted_at = promoted_row["created_at"] if promoted_row else None
        if (
            last_edited_at
            and isinstance(last_edited_at, datetime)
            and last_edited_at.tzinfo is None
        ):
            last_edited_at = last_edited_at.replace(tzinfo=timezone.utc)
        if last_edited_at and (last_promoted_at is None or last_edited_at > last_promoted_at):
            return (SelectionRole.CURRENT,)
        return (SelectionRole.CURRENT, SelectionRole.PROMOTED)
