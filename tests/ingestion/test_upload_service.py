"""Tests for UploadService — the upload orchestration application service.

Tests business behavior: given an UploadCommand, verify the UploadResult
and side effects (media persistence, draft status, enrichment polling).
"""

import os
from dataclasses import dataclass
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from local_pulse.ingestion.core.types import UploadCommand, UploadResult, ValidatedMedia
from local_pulse.ingestion.core.upload_service import UploadService, _EnrichmentOutcome


# =============================================================================
# Helpers
# =============================================================================


@dataclass
class MockProcessingResult:
    """Minimal mock for CombinedProcessor.process_image return value."""

    accepted: bool = True
    poster_id: str | None = "poster-abc"
    poster_url: str | None = "https://cdn.example.com/poster.jpg"
    existing_event_url: str | None = None
    event_title: str | None = "Mock Event"
    venue_name: str | None = "Mock Venue"
    is_duplicate: bool = False
    duplicate_similarity: float | None = None
    vision_completed: bool = True
    message: str = "Poster accepted"


class DummyTempContext:
    """No-op temp file context for mocking."""

    async def __aenter__(self) -> str:
        return "/tmp/fake.jpg"

    async def __aexit__(self, exc_type, exc, tb) -> bool:  # noqa: ANN001
        return False


def dummy_temp_context(*_: object) -> DummyTempContext:
    return DummyTempContext()


def _make_command(
    *,
    draft_id: str | None = None,
    user_email: str = "test@example.com",
    media_type: str = "image",
) -> UploadCommand:
    return UploadCommand(
        primary_media=ValidatedMedia(
            media_type=media_type,
            suffix=".jpg",
            content=b"fake-image-bytes",
            sort_order=0,
            is_primary=True,
        ),
        additional_media=[],
        processing_metadata={"uploaded_by": user_email},
        draft_id=draft_id,
        user_email=user_email,
    )


def _make_service(
    processor: MagicMock | None = None,
    db_pool: MagicMock | None = None,
) -> UploadService:
    if processor is None:
        processor = MagicMock()
        processor.storage_backend = MagicMock()
        processor.process_image = AsyncMock(return_value=MockProcessingResult())
    if db_pool is None:
        conn = MagicMock()
        conn.fetchval = AsyncMock(return_value=1)
        conn.executemany = AsyncMock(return_value=None)
        acquire_context = AsyncMock()
        acquire_context.__aenter__.return_value = conn
        acquire_context.__aexit__.return_value = None
        db_pool = MagicMock()
        db_pool.acquire = MagicMock(return_value=acquire_context)
    return UploadService(processor=processor, db_pool=db_pool)


# =============================================================================
# Tests
# =============================================================================


class TestUploadServiceExecute:
    """Tests for UploadService.execute()."""

    @pytest.mark.asyncio
    async def test_returns_upload_result_on_success(self) -> None:
        """Happy path: accepted image returns UploadResult with correct fields."""
        service = _make_service()

        with (
            patch.dict(os.environ, {"LOCAL_MODE": "false"}, clear=False),
            patch(
                "local_pulse.ingestion.core.upload_service._temp_file_context",
                new=dummy_temp_context,
            ),
        ):
            result = await service.execute(_make_command())

        assert isinstance(result, UploadResult)
        assert result.success is True
        assert result.accepted is True
        assert result.poster_id == "poster-abc"
        assert result.poster_url == "https://cdn.example.com/poster.jpg"
        assert result.is_duplicate is False

    @pytest.mark.asyncio
    async def test_returns_duplicate_info(self) -> None:
        """Duplicate detection populates duplicate fields correctly."""
        processor = MagicMock()
        processor.storage_backend = MagicMock()
        processor.process_image = AsyncMock(
            return_value=MockProcessingResult(
                accepted=True,
                poster_id="dup-123",
                poster_url="https://cdn.example.com/dup.jpg",
                existing_event_url="https://example.com/event/dup-123/",
                is_duplicate=True,
                duplicate_similarity=0.95,
                message="Duplicate detected",
            )
        )
        service = _make_service(processor=processor)

        with (
            patch.dict(os.environ, {"LOCAL_MODE": "false"}, clear=False),
            patch(
                "local_pulse.ingestion.core.upload_service._temp_file_context",
                new=dummy_temp_context,
            ),
        ):
            result = await service.execute(_make_command())

        assert result.is_duplicate is True
        assert result.duplicate_similarity == 0.95
        assert result.existing_event_url == "https://example.com/event/dup-123/"

    @pytest.mark.asyncio
    async def test_returns_failure_on_rejected(self) -> None:
        """Rejected upload returns success=False."""
        processor = MagicMock()
        processor.storage_backend = MagicMock()
        processor.process_image = AsyncMock(
            return_value=MockProcessingResult(
                accepted=False,
                poster_id=None,
                poster_url=None,
                message="Pipeline error",
            )
        )
        service = _make_service(processor=processor)

        with (
            patch.dict(os.environ, {"LOCAL_MODE": "false"}, clear=False),
            patch(
                "local_pulse.ingestion.core.upload_service._temp_file_context",
                new=dummy_temp_context,
            ),
        ):
            result = await service.execute(_make_command())

        assert result.success is False
        assert result.accepted is False
        assert result.poster_id is None

    @pytest.mark.asyncio
    async def test_persists_media_rows_for_accepted_upload(self) -> None:
        """Accepted upload triggers poster_media insert."""
        conn = MagicMock()
        conn.fetchval = AsyncMock(return_value=1)
        conn.executemany = AsyncMock(return_value=None)
        acquire_context = AsyncMock()
        acquire_context.__aenter__.return_value = conn
        acquire_context.__aexit__.return_value = None
        db_pool = MagicMock()
        db_pool.acquire = MagicMock(return_value=acquire_context)

        service = _make_service(db_pool=db_pool)

        with (
            patch.dict(os.environ, {"LOCAL_MODE": "false"}, clear=False),
            patch(
                "local_pulse.ingestion.core.upload_service._temp_file_context",
                new=dummy_temp_context,
            ),
        ):
            result = await service.execute(_make_command())

        assert result.accepted is True
        # Should have called executemany for poster_media insertion
        assert conn.executemany.await_count == 1

    @pytest.mark.asyncio
    async def test_skips_media_persistence_for_duplicate(self) -> None:
        """Duplicate uploads do not persist additional media rows."""
        processor = MagicMock()
        processor.storage_backend = MagicMock()
        processor.process_image = AsyncMock(
            return_value=MockProcessingResult(
                accepted=True,
                poster_id="dup-123",
                is_duplicate=True,
            )
        )

        conn = MagicMock()
        conn.fetchval = AsyncMock(return_value=1)
        conn.executemany = AsyncMock(return_value=None)
        acquire_context = AsyncMock()
        acquire_context.__aenter__.return_value = conn
        acquire_context.__aexit__.return_value = None
        db_pool = MagicMock()
        db_pool.acquire = MagicMock(return_value=acquire_context)

        service = _make_service(processor=processor, db_pool=db_pool)

        with (
            patch.dict(os.environ, {"LOCAL_MODE": "false"}, clear=False),
            patch(
                "local_pulse.ingestion.core.upload_service._temp_file_context",
                new=dummy_temp_context,
            ),
        ):
            result = await service.execute(_make_command())

        assert result.is_duplicate is True
        conn.executemany.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_enrichment_polling_in_local_mode(self) -> None:
        """LOCAL_MODE triggers enrichment polling and returns enriched values."""
        service = _make_service()

        with (
            patch.dict(os.environ, {"LOCAL_MODE": "true"}, clear=False),
            patch(
                "local_pulse.ingestion.core.upload_service._temp_file_context",
                new=dummy_temp_context,
            ),
            patch(
                "local_pulse.ingestion.core.upload_service._poll_enrichment_if_local_mode",
                new=AsyncMock(
                    return_value=_EnrichmentOutcome(
                        event_title="Enriched Title",
                        venue_name="Enriched Venue",
                    )
                ),
            ),
        ):
            result = await service.execute(_make_command())

        assert result.event_title == "Enriched Title"
        assert result.venue_name == "Enriched Venue"

    @pytest.mark.asyncio
    async def test_propagates_exception_on_processing_failure(self) -> None:
        """Raises RuntimeError when processor.process_image crashes."""
        processor = MagicMock()
        processor.storage_backend = MagicMock()
        processor.process_image = AsyncMock(side_effect=RuntimeError("boom"))
        service = _make_service(processor=processor)

        with (
            patch.dict(os.environ, {"LOCAL_MODE": "false"}, clear=False),
            patch(
                "local_pulse.ingestion.core.upload_service._temp_file_context",
                new=dummy_temp_context,
            ),
            patch(
                "local_pulse.ingestion.core.upload_service._mark_draft_status",
                new=AsyncMock(),
            ),
        ):
            with pytest.raises(RuntimeError, match="boom"):
                await service.execute(_make_command())


class TestUploadServiceDraftHandling:
    """Tests for draft status transitions inside UploadService."""

    @pytest.mark.asyncio
    async def test_marks_draft_processing_on_start(self) -> None:
        """Draft uploads mark status=processing before pipeline runs."""
        mark_draft = AsyncMock()
        service = _make_service()

        with (
            patch.dict(os.environ, {"LOCAL_MODE": "false"}, clear=False),
            patch(
                "local_pulse.ingestion.core.upload_service._temp_file_context",
                new=dummy_temp_context,
            ),
            patch(
                "local_pulse.ingestion.core.upload_service._mark_draft_status",
                new=mark_draft,
            ),
            patch(
                "local_pulse.ingestion.core.upload_service._is_poster_ready",
                new=AsyncMock(return_value=False),
            ),
        ):
            await service.execute(
                _make_command(draft_id="draft-001")
            )

        # First call: mark as processing (at start)
        first_call = mark_draft.call_args_list[0]
        assert first_call.kwargs["status"] == "processing"

    @pytest.mark.asyncio
    async def test_marks_draft_failed_on_error(self) -> None:
        """Draft uploads mark status=failed when pipeline crashes."""
        processor = MagicMock()
        processor.storage_backend = MagicMock()
        processor.process_image = AsyncMock(side_effect=RuntimeError("crash"))
        service = _make_service(processor=processor)

        mark_draft = AsyncMock()

        with (
            patch.dict(os.environ, {"LOCAL_MODE": "false"}, clear=False),
            patch(
                "local_pulse.ingestion.core.upload_service._temp_file_context",
                new=dummy_temp_context,
            ),
            patch(
                "local_pulse.ingestion.core.upload_service._mark_draft_status",
                new=mark_draft,
            ),
        ):
            with pytest.raises(RuntimeError):
                await service.execute(
                    _make_command(draft_id="draft-002")
                )

        final_call = mark_draft.call_args_list[-1]
        assert final_call.kwargs["status"] == "failed"
        assert "crash" in final_call.kwargs["error_message"]

    @pytest.mark.asyncio
    async def test_no_draft_calls_when_draft_id_is_none(self) -> None:
        """Non-draft uploads do not call _mark_draft_status."""
        mark_draft = AsyncMock()
        service = _make_service()

        with (
            patch.dict(os.environ, {"LOCAL_MODE": "false"}, clear=False),
            patch(
                "local_pulse.ingestion.core.upload_service._temp_file_context",
                new=dummy_temp_context,
            ),
            patch(
                "local_pulse.ingestion.core.upload_service._mark_draft_status",
                new=mark_draft,
            ),
        ):
            await service.execute(_make_command(draft_id=None))

        mark_draft.assert_not_awaited()


class TestUploadCommandConstruction:
    """Tests for UploadCommand typed boundary object."""

    def test_upload_command_defaults(self) -> None:
        """UploadCommand has sensible defaults for optional fields."""
        media = ValidatedMedia(
            media_type="image",
            suffix=".jpg",
            content=b"bytes",
            sort_order=0,
            is_primary=True,
        )
        cmd = UploadCommand(primary_media=media)

        assert cmd.additional_media == []
        assert cmd.processing_metadata == {}
        assert cmd.draft_id is None
        assert cmd.user_email == ""

    def test_upload_result_maps_all_fields(self) -> None:
        """UploadResult carries all orchestration outcome fields."""
        result = UploadResult(
            success=True,
            accepted=True,
            poster_id="abc",
            poster_url="https://cdn.example.com/abc.jpg",
            event_url="https://example.com/event/abc/",
            existing_event_url=None,
            event_title="Title",
            venue_name="Venue",
            is_duplicate=False,
            processing_time=1.23,
            vision_completed=True,
            message="ok",
        )

        assert result.poster_id == "abc"
        assert result.processing_time == 1.23
        assert result.event_title == "Title"
