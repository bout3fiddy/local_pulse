from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException, UploadFile

from local_pulse.ingestion.api.routes import upload_poster
from local_pulse.ingestion.core.combined_processor import CombinedProcessor
from local_pulse.ingestion.core.duplicate_checker import DuplicateMatch
from local_pulse.ingestion.core.poster_repository import InsertPosterResult
from local_pulse.ingestion.core.types import ProcessingResult
from local_pulse.ingestion.core.upload_service import UploadService, _EnrichmentOutcome
from local_pulse.public_runtime.repositories.event_query_repository import EventQueryRepository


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

    service = UploadService(processor=processor, db_pool=db_pool)

    with (
        patch(
            "local_pulse.ingestion.api.routes.validate_image_upload",
            new=AsyncMock(return_value=(".png", b"data")),
        ),
        patch("local_pulse.ingestion.core.upload_service._temp_file_context", new=dummy_context),
        patch("local_pulse.ingestion.core.upload_service._mark_draft_status", new=AsyncMock()),
        patch(
            "local_pulse.ingestion.core.upload_service._poll_enrichment_if_local_mode",
            new=AsyncMock(return_value=_EnrichmentOutcome(event_title=None, venue_name=None)),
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
            service=service,
            user_email="user@example.com",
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

    service = UploadService(processor=processor, db_pool=db_pool)

    with (
        patch(
            "local_pulse.ingestion.api.routes.validate_image_upload",
            new=AsyncMock(return_value=(".png", b"data")),
        ),
        patch("local_pulse.ingestion.core.upload_service._temp_file_context", new=dummy_context),
        patch("local_pulse.ingestion.core.upload_service._mark_draft_status", new=mark_draft_status),
        patch(
            "local_pulse.ingestion.core.upload_service._poll_enrichment_if_local_mode",
            new=AsyncMock(return_value=_EnrichmentOutcome(event_title=None, venue_name=None)),
        ),
        patch(
            "local_pulse.ingestion.core.upload_service._is_poster_ready",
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
            service=service,
            user_email="user@example.com",
        )

    assert mark_draft_status.await_count == 2
    final_call = mark_draft_status.call_args_list[-1]
    assert final_call.kwargs["status"] == "processing"
    assert final_call.kwargs["metadata"]["poster_id"] == "poster-123"


@pytest.mark.asyncio
async def test_upload_poster_marks_draft_failed_on_processing_error() -> None:
    """Drafts should move to failed when processing raises unexpected errors."""
    file = UploadFile(filename="poster.png", file=BytesIO(b"data"))
    processor = AsyncMock()
    processor.process_image = AsyncMock(side_effect=RuntimeError("boom"))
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

    service = UploadService(processor=processor, db_pool=db_pool)

    with (
        patch(
            "local_pulse.ingestion.api.routes.validate_image_upload",
            new=AsyncMock(return_value=(".png", b"data")),
        ),
        patch("local_pulse.ingestion.core.upload_service._temp_file_context", new=dummy_context),
        patch("local_pulse.ingestion.core.upload_service._mark_draft_status", new=mark_draft_status),
    ):
        with pytest.raises(HTTPException) as exc_info:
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
                service=service,
                user_email="user@example.com",
            )

    assert exc_info.value.status_code == 500
    assert mark_draft_status.await_count == 2
    final_call = mark_draft_status.call_args_list[-1]
    assert final_call.kwargs["status"] == "failed"
    assert "boom" in final_call.kwargs["error_message"]
    assert final_call.kwargs["metadata"] is None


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


@pytest.mark.asyncio
async def test_process_image_applies_structured_dedupe_for_drafts(tmp_path: Path) -> None:
    image_path = tmp_path / "poster.png"
    image_path.write_bytes(b"data")

    structured_dedupe_service = MagicMock()
    structured_dedupe_service.find_best_match = AsyncMock(return_value=DuplicateMatch(
        poster_id="dup-1",
        similarity=0.99,
    ))

    storage_writer = MagicMock()
    storage_writer.backend = MagicMock()
    storage_writer.store = AsyncMock(return_value="/posters/new.png")

    poster_repository = AsyncMock()
    poster_repository.insert_poster.return_value = InsertPosterResult(
        poster_id="poster-1",
        status="pending_enrichment",
        is_new=True,
        should_skip_enrichment=False,
    )
    poster_repository.mark_failed = AsyncMock()

    enrichment_trigger = AsyncMock()
    enrichment_trigger.trigger.return_value = True

    config = SimpleNamespace(vision_model=None)
    processor = CombinedProcessor(
        db_pool=MagicMock(),
        config=config,
        storage_writer=storage_writer,
        structured_dedupe_service=structured_dedupe_service,
        poster_repository=poster_repository,
        enrichment_trigger=enrichment_trigger,
    )

    result = await processor.process_image(
        str(image_path),
        metadata={
            "event_title": "Night Event",
            "event_datetime": "2026-04-19T21:00:00+00:00",
            "venue_name": "Main Hall",
        },
        published=False,
    )

    assert result.accepted is True
    assert result.is_duplicate is True
    structured_dedupe_service.find_best_match.assert_awaited()
