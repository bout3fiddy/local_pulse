from unittest.mock import AsyncMock, MagicMock

import pytest

from local_pulse.pipeline.enrichment.graph.publication_service import PublicationService
from local_pulse.pipeline.enrichment.graph.repository import EnrichmentGraphRepository
from local_pulse.pipeline.enrichment.graph.selection_service import SelectionService
from local_pulse.pipeline.enrichment.workflow.types import MilestoneKey, SelectionRole


def _make_pool_and_conn() -> tuple[MagicMock, MagicMock]:
    pool = MagicMock()
    conn = MagicMock()
    conn.fetchrow = AsyncMock()
    conn.execute = AsyncMock()
    transaction = AsyncMock()
    transaction.__aenter__.return_value = None
    transaction.__aexit__.return_value = None
    conn.transaction = MagicMock(return_value=transaction)
    acquire = AsyncMock()
    acquire.__aenter__.return_value = conn
    acquire.__aexit__.return_value = None
    pool.acquire.return_value = acquire
    return pool, conn


@pytest.mark.asyncio
async def test_publish_returns_existing_publication_without_reapplying() -> None:
    pool, conn = _make_pool_and_conn()
    repository = EnrichmentGraphRepository(pool)
    selection_service = MagicMock(spec=SelectionService)
    service = PublicationService(repository, selection_service)
    repository.get_publication_by_idempotency_key = AsyncMock(
        return_value=MagicMock(publication_id="publication-1")
    )
    apply_publication = AsyncMock()

    publication = await service.publish(
        poster_id="poster-1",
        milestone_key=MilestoneKey.COMPILED,
        lineage_id="lineage-1",
        source_artifact_id="artifact-1",
        idempotency_key="compiled:1",
        apply_publication=apply_publication,
    )

    assert publication.publication_id == "publication-1"
    apply_publication.assert_not_awaited()
    selection_service.supersede_selection.assert_not_called()


@pytest.mark.asyncio
async def test_publish_applies_once_records_publication_and_updates_selectors() -> None:
    pool, conn = _make_pool_and_conn()
    repository = EnrichmentGraphRepository(pool)
    selection_service = MagicMock(spec=SelectionService)
    selection_service.supersede_selection = AsyncMock()
    service = PublicationService(repository, selection_service)
    repository.get_publication_by_idempotency_key = AsyncMock(return_value=None)
    repository.record_publication = AsyncMock(
        side_effect=[
            MagicMock(publication_id="publication-current"),
            MagicMock(publication_id="publication-promoted"),
        ]
    )
    apply_publication = AsyncMock()

    publication = await service.publish(
        poster_id="poster-1",
        milestone_key=MilestoneKey.COMPILED,
        lineage_id="lineage-1",
        source_artifact_id="artifact-1",
        idempotency_key="compiled:1",
        apply_publication=apply_publication,
        selection_roles=(SelectionRole.CURRENT, SelectionRole.PROMOTED),
    )

    assert publication.publication_id == "publication-promoted"
    apply_publication.assert_awaited_once_with(conn)
    assert conn.execute.await_args.args[0].startswith("SELECT pg_advisory_xact_lock")
    assert repository.record_publication.await_count == 2
    assert selection_service.supersede_selection.await_count == 2
