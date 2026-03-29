"""Replay-safe publication and selector update helpers."""

import hashlib
from collections.abc import Awaitable, Callable
from typing import Any

import asyncpg

from local_pulse.pipeline.enrichment.graph.models import EnrichmentPublication
from local_pulse.pipeline.enrichment.graph.repository import EnrichmentGraphRepository
from local_pulse.pipeline.enrichment.graph.selection_service import SelectionService
from local_pulse.pipeline.enrichment.workflow.types import MilestoneKey, SelectionRole

PublicationCallback = Callable[[asyncpg.Connection], Awaitable[None]]


class PublicationService:
    """Materialize projection-table writes under idempotency and per-poster locking."""

    def __init__(
        self,
        repository: EnrichmentGraphRepository,
        selection_service: SelectionService,
    ) -> None:
        self._repository = repository
        self._selection_service = selection_service

    async def acquire_poster_lock(self, poster_id: str, conn: asyncpg.Connection) -> None:
        await conn.execute("SELECT pg_advisory_xact_lock($1)", self._poster_lock_key(poster_id))

    async def publish(
        self,
        *,
        poster_id: str,
        milestone_key: MilestoneKey,
        lineage_id: str,
        source_artifact_id: str,
        idempotency_key: str,
        apply_publication: PublicationCallback,
        selection_roles: tuple[SelectionRole, ...] = (SelectionRole.CURRENT,),
        payload_json: dict[str, Any] | None = None,
        conn: asyncpg.Connection | None = None,
    ) -> EnrichmentPublication:
        if conn is not None:
            return await self._publish_with_conn(
                poster_id=poster_id,
                milestone_key=milestone_key,
                lineage_id=lineage_id,
                source_artifact_id=source_artifact_id,
                idempotency_key=idempotency_key,
                apply_publication=apply_publication,
                selection_roles=selection_roles,
                payload_json=payload_json,
                conn=conn,
            )

        async with self._repository.transaction() as conn_ctx:
            return await self._publish_with_conn(
                poster_id=poster_id,
                milestone_key=milestone_key,
                lineage_id=lineage_id,
                source_artifact_id=source_artifact_id,
                idempotency_key=idempotency_key,
                apply_publication=apply_publication,
                selection_roles=selection_roles,
                payload_json=payload_json,
                conn=conn_ctx,
            )

    async def _publish_with_conn(
        self,
        *,
        poster_id: str,
        milestone_key: MilestoneKey,
        lineage_id: str,
        source_artifact_id: str,
        idempotency_key: str,
        apply_publication: PublicationCallback,
        selection_roles: tuple[SelectionRole, ...],
        payload_json: dict[str, Any] | None,
        conn: asyncpg.Connection,
    ) -> EnrichmentPublication:
        await self.acquire_poster_lock(poster_id, conn)
        publication_keys = [
            self._role_idempotency_key(idempotency_key, role, multi_role=len(selection_roles) > 1)
            for role in selection_roles
        ]
        existing = await self._repository.get_publication_by_idempotency_key(
            publication_keys[0],
            conn=conn,
        )
        if existing is not None:
            return existing

        await apply_publication(conn)

        publication: EnrichmentPublication | None = None
        for role in selection_roles:
            publication = await self._repository.record_publication(
                poster_id=poster_id,
                milestone_key=milestone_key.value,
                selection_role=role.value,
                lineage_id=lineage_id,
                source_artifact_id=source_artifact_id,
                idempotency_key=self._role_idempotency_key(
                    idempotency_key,
                    role,
                    multi_role=len(selection_roles) > 1,
                ),
                payload_json=payload_json,
                conn=conn,
            )
            await self._selection_service.supersede_selection(
                poster_id=poster_id,
                milestone_key=milestone_key,
                role=role,
                lineage_id=lineage_id,
                artifact_id=source_artifact_id,
                conn=conn,
            )
        assert publication is not None
        return publication

    @staticmethod
    def _poster_lock_key(poster_id: str) -> int:
        digest = hashlib.sha256(poster_id.encode("utf-8")).digest()[:8]
        return int.from_bytes(digest, byteorder="big", signed=True)

    @staticmethod
    def _role_idempotency_key(
        idempotency_key: str,
        role: SelectionRole,
        *,
        multi_role: bool,
    ) -> str:
        if not multi_role:
            return idempotency_key
        return f"{idempotency_key}:{role.value}"
