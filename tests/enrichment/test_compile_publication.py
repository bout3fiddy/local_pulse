from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from local_pulse.pipeline.enrichment.workflow.compile_publish import CompilePublisher
from local_pulse.pipeline.enrichment.workflow.types import MilestoneKey, SelectionRole


@pytest.mark.asyncio
async def test_compile_publisher_uses_workflow_subject_keys_and_blocks_auto_promotion_after_edit() -> None:
    repository = MagicMock()
    repository.fetch_one = AsyncMock(
        side_effect=[
            {"last_edited_at": "2026-03-28T10:00:00Z"},
            {"created_at": "2026-03-27T10:00:00Z"},
        ]
    )

    conn = MagicMock()
    conn.execute = AsyncMock(return_value="UPDATE 1")

    publication_service = MagicMock()

    async def _publish_side_effect(**kwargs):
        await kwargs["apply_publication"](conn)
        assert kwargs["milestone_key"] == MilestoneKey.COMPILED
        assert kwargs["selection_roles"] == (SelectionRole.CURRENT,)

    publication_service.publish = AsyncMock(side_effect=_publish_side_effect)

    copywriter_repository = MagicMock()
    copywriter_repository._prepare_search_blob.return_value = {"title": "Night Shift"}  # noqa: SLF001
    copywriter_repository._should_store_search_blob.return_value = True  # noqa: SLF001
    status_updater = MagicMock()
    status_updater.update_poster_status_with_conn = AsyncMock()

    publisher = CompilePublisher(
        repository=repository,
        publication_service=publication_service,
        copywriter_repository=copywriter_repository,
        status_updater=status_updater,
        target_spec=SimpleNamespace(
            update_current_without_promoted=False,
            allow_auto_promotion=True,
        ),
        lineage_id="lineage-1",
    )

    artifact = SimpleNamespace(
        artifact_id="artifact-1",
        payload_json={
            "event": {
                "description": "Late-night club set",
                "description_paragraphs": ["Doors at 23:00"],
                "genre_tags": ["techno"],
                "vibe_tags": ["dark"],
                "type_tags": ["club night"],
                "lineup_text": "Artist",
                "embed_urls": [],
            },
            "entities": [
                {
                    "workflow_subject_key": "artist:1",
                    "description": "Resident DJ",
                    "urls": ["https://artist.example.com"],
                }
            ],
            "search_blob": {"title": "Night Shift"},
            "venue_data": {"city": "Rome"},
        },
    )

    await publisher.publish(
        poster_id="poster-1",
        artifact=artifact,
    )

    entity_update_calls = [
        call for call in conn.execute.await_args_list if "UPDATE entities" in call.args[0]
    ]
    assert len(entity_update_calls) == 1
    entity_sql = entity_update_calls[0].args[0]
    assert "workflow_subject_key = $2" in entity_sql
    status_updater.update_poster_status_with_conn.assert_awaited_once_with(
        conn,
        "poster-1",
        "compiled",
    )
