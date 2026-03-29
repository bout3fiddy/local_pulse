from unittest.mock import AsyncMock, MagicMock

import pytest

from local_pulse.pipeline.enrichment.graph.repository import EnrichmentGraphRepository
from local_pulse.pipeline.enrichment.graph.selection_service import SelectionService
from local_pulse.pipeline.enrichment.workflow.types import MilestoneKey, SelectionRole


def _make_pool_and_conn() -> tuple[MagicMock, MagicMock]:
    pool = MagicMock()
    conn = MagicMock()
    conn.fetchrow = AsyncMock()
    conn.execute = AsyncMock()
    acquire = AsyncMock()
    acquire.__aenter__.return_value = conn
    acquire.__aexit__.return_value = None
    pool.acquire.return_value = acquire
    return pool, conn


@pytest.mark.asyncio
async def test_supersede_selection_reuses_same_active_selector() -> None:
    pool, conn = _make_pool_and_conn()
    repo = EnrichmentGraphRepository(pool)
    service = SelectionService(repo)
    existing_row = {
        "selection_id": "selection-1",
        "poster_id": "poster-1",
        "milestone_key": "compiled",
        "role": "current",
        "lineage_id": "lineage-1",
        "artifact_id": "artifact-1",
        "is_active": True,
    }
    conn.fetchrow.return_value = existing_row

    selection = await service.supersede_selection(
        poster_id="poster-1",
        milestone_key=MilestoneKey.COMPILED,
        role=SelectionRole.CURRENT,
        lineage_id="lineage-1",
        artifact_id="artifact-1",
    )

    assert selection.selection_id == "selection-1"
    conn.execute.assert_not_awaited()


@pytest.mark.asyncio
async def test_supersede_selection_deactivates_existing_and_inserts_new() -> None:
    pool, conn = _make_pool_and_conn()
    repo = EnrichmentGraphRepository(pool)
    service = SelectionService(repo)
    conn.fetchrow = AsyncMock(
        side_effect=[
            {
                "selection_id": "selection-old",
                "poster_id": "poster-1",
                "milestone_key": "compiled",
                "role": "current",
                "lineage_id": "lineage-old",
                "artifact_id": "artifact-old",
                "is_active": True,
            },
            {
                "selection_id": "selection-new",
                "poster_id": "poster-1",
                "milestone_key": "compiled",
                "role": "current",
                "lineage_id": "lineage-new",
                "artifact_id": "artifact-new",
                "is_active": True,
            },
        ]
    )

    selection = await service.supersede_selection(
        poster_id="poster-1",
        milestone_key=MilestoneKey.COMPILED,
        role=SelectionRole.CURRENT,
        lineage_id="lineage-new",
        artifact_id="artifact-new",
    )

    assert selection.selection_id == "selection-new"
    assert "superseded_at = NOW()" in conn.execute.await_args.args[0]
