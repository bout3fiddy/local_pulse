"""Selector service for current and promoted lineage roots."""

import asyncpg

from local_pulse.pipeline.enrichment.graph.models import EnrichmentSelection
from local_pulse.pipeline.enrichment.graph.repository import EnrichmentGraphRepository
from local_pulse.pipeline.enrichment.workflow.types import MilestoneKey, SelectionRole

_SQL_GET_ACTIVE_SELECTION = """
SELECT *
FROM enrichment_selections
WHERE poster_id = $1
  AND milestone_key = $2
  AND role = $3
  AND is_active = TRUE
LIMIT 1
"""

_SQL_SUPERSEDE_ACTIVE_SELECTION = """
UPDATE enrichment_selections
SET is_active = FALSE,
    superseded_at = NOW()
WHERE poster_id = $1
  AND milestone_key = $2
  AND role = $3
  AND is_active = TRUE
"""

_SQL_INSERT_SELECTION = """
INSERT INTO enrichment_selections (
    poster_id,
    milestone_key,
    role,
    lineage_id,
    artifact_id,
    is_active
) VALUES ($1, $2, $3, $4, $5, TRUE)
RETURNING *
"""


class SelectionService:
    """Manage current and promoted selectors on top of graph records."""

    def __init__(self, repository: EnrichmentGraphRepository) -> None:
        self._repository = repository

    async def get_active_selection(
        self,
        *,
        poster_id: str,
        milestone_key: MilestoneKey,
        role: SelectionRole,
        conn: asyncpg.Connection | None = None,
    ) -> EnrichmentSelection | None:
        row = await self._repository._fetchrow(
            _SQL_GET_ACTIVE_SELECTION,
            poster_id,
            milestone_key.value,
            role.value,
            conn=conn,
        )
        if row is None:
            return None
        return EnrichmentSelection(
            selection_id=str(row["selection_id"]),
            poster_id=str(row["poster_id"]),
            milestone_key=MilestoneKey(str(row["milestone_key"])),
            role=SelectionRole(str(row["role"])),
            lineage_id=str(row["lineage_id"]),
            artifact_id=str(row["artifact_id"]),
            is_active=bool(row["is_active"]),
        )

    async def supersede_selection(
        self,
        *,
        poster_id: str,
        milestone_key: MilestoneKey,
        role: SelectionRole,
        lineage_id: str,
        artifact_id: str,
        conn: asyncpg.Connection | None = None,
    ) -> EnrichmentSelection:
        existing = await self.get_active_selection(
            poster_id=poster_id,
            milestone_key=milestone_key,
            role=role,
            conn=conn,
        )
        if existing and existing.lineage_id == lineage_id and existing.artifact_id == artifact_id:
            return existing

        await self._repository._execute(
            _SQL_SUPERSEDE_ACTIVE_SELECTION,
            poster_id,
            milestone_key.value,
            role.value,
            conn=conn,
        )
        row = await self._repository._fetchrow(
            _SQL_INSERT_SELECTION,
            poster_id,
            milestone_key.value,
            role.value,
            lineage_id,
            artifact_id,
            conn=conn,
        )
        assert row is not None
        return EnrichmentSelection(
            selection_id=str(row["selection_id"]),
            poster_id=str(row["poster_id"]),
            milestone_key=MilestoneKey(str(row["milestone_key"])),
            role=SelectionRole(str(row["role"])),
            lineage_id=str(row["lineage_id"]),
            artifact_id=str(row["artifact_id"]),
            is_active=bool(row["is_active"]),
        )
