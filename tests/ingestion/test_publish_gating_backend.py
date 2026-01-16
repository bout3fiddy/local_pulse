from io import BytesIO
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import UploadFile

from apps.frontend.repositories.event_query_repository import EventQueryRepository
from apps.ingestion.api.routes import EnrichmentResult, upload_poster
from apps.ingestion.core.types import ProcessingResult


@pytest.mark.asyncio
async def test_upload_poster_marks_published_false_for_drafts() -> None:
    """Ensure draft uploads are ingested as unpublished."""
    file = UploadFile(filename="poster.png", file=BytesIO(b"data"))
    processor = AsyncMock()
    processor.process_image.return_value = ProcessingResult(
        accepted=True,
        poster_id="poster-123",
        poster_url="/posters/poster-123.png",
        is_duplicate=False,
        processing_time=0.5,
        message="ok",
    )
    processor.storage_backend = MagicMock()

    class DummyContext:
        async def __aenter__(self) -> str:
            return "/tmp/poster.png"

        async def __aexit__(self, exc_type, exc, tb) -> bool:  # noqa: ANN001
            return False

    def dummy_context(*_: object) -> DummyContext:
        return DummyContext()

    conn = MagicMock()
    conn.fetchval = AsyncMock(return_value=0)
    conn.executemany = AsyncMock(return_value=None)
    acquire_context = AsyncMock()
    acquire_context.__aenter__.return_value = conn
    acquire_context.__aexit__.return_value = None
    db_pool = MagicMock()
    db_pool.acquire.return_value = acquire_context

    with (
        patch(
            "apps.ingestion.api.routes.validate_image_upload",
            new=AsyncMock(return_value=(".png", b"data")),
        ),
        patch("apps.ingestion.api.routes._temp_file_context", new=dummy_context),
        patch("apps.ingestion.api.routes._mark_draft_status", new=AsyncMock()),
        patch(
            "apps.ingestion.api.routes._poll_enrichment_if_local_mode",
            new=AsyncMock(return_value=EnrichmentResult(event_title=None, venue_name=None)),
        ),
    ):
        await upload_poster(
            file=file,
            user_provided_urls=None,
            location_hint=None,
            venue_place_id=None,
            extra_context=None,
            ticketing_url=None,
            draft_id="00000000-0000-0000-0000-000000000000",
            primary_media_type=None,
            primary_sort_order=None,
            media_files=None,
            media_types=None,
            media_order=None,
            processor=processor,
            user_email="user@example.com",
            db_pool=db_pool,
        )

    assert processor.process_image.await_args.kwargs["published"] is False


@pytest.mark.asyncio
async def test_upload_poster_waits_for_poster_ready_before_marking_draft_ready() -> None:
    """Drafts should stay processing until poster status reaches enriched/compiled."""
    file = UploadFile(filename="poster.png", file=BytesIO(b"data"))
    processor = AsyncMock()
    processor.process_image.return_value = ProcessingResult(
        accepted=True,
        poster_id="poster-123",
        poster_url="/posters/poster-123.png",
        is_duplicate=False,
        processing_time=0.5,
        message="ok",
    )
    processor.storage_backend = MagicMock()

    class DummyContext:
        async def __aenter__(self) -> str:
            return "/tmp/poster.png"

        async def __aexit__(self, exc_type, exc, tb) -> bool:  # noqa: ANN001
            return False

    def dummy_context(*_: object) -> DummyContext:
        return DummyContext()

    conn = MagicMock()
    conn.fetchval = AsyncMock(return_value=0)
    conn.executemany = AsyncMock(return_value=None)
    acquire_context = AsyncMock()
    acquire_context.__aenter__.return_value = conn
    acquire_context.__aexit__.return_value = None
    db_pool = MagicMock()
    db_pool.acquire.return_value = acquire_context

    mark_draft_status = AsyncMock()

    with (
        patch(
            "apps.ingestion.api.routes.validate_image_upload",
            new=AsyncMock(return_value=(".png", b"data")),
        ),
        patch("apps.ingestion.api.routes._temp_file_context", new=dummy_context),
        patch("apps.ingestion.api.routes._mark_draft_status", new=mark_draft_status),
        patch(
            "apps.ingestion.api.routes._poll_enrichment_if_local_mode",
            new=AsyncMock(return_value=EnrichmentResult(event_title=None, venue_name=None)),
        ),
        patch(
            "apps.ingestion.api.routes._is_poster_ready",
            new=AsyncMock(return_value=False),
        ),
    ):
        await upload_poster(
            file=file,
            user_provided_urls=None,
            location_hint=None,
            venue_place_id=None,
            extra_context=None,
            ticketing_url=None,
            draft_id="00000000-0000-0000-0000-000000000000",
            primary_media_type=None,
            primary_sort_order=None,
            media_files=None,
            media_types=None,
            media_order=None,
            processor=processor,
            user_email="user@example.com",
            db_pool=db_pool,
        )

    assert mark_draft_status.await_count == 2
    final_call = mark_draft_status.call_args_list[-1]
    assert final_call.kwargs["status"] == "processing"
    assert final_call.kwargs["metadata"]["poster_id"] == "poster-123"


@pytest.mark.asyncio
async def test_event_query_filters_unpublished() -> None:
    """Event queries should exclude unpublished posters."""
    conn = MagicMock()
    conn.fetch = AsyncMock(return_value=[])
    pool = MagicMock()
    acquire_context = AsyncMock()
    acquire_context.__aenter__.return_value = conn
    acquire_context.__aexit__.return_value = None
    pool.acquire.return_value = acquire_context

    repo = EventQueryRepository(pool)
    await repo.fetch_filter_rows()

    executed_query: str = conn.fetch.call_args[0][0]
    assert "p.published = TRUE" in executed_query
