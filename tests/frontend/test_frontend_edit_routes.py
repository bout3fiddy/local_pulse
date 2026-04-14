"""Tests for frontend edit routes."""

import json
import os
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import UUID

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

TEST_DATABASE_URL = "postgresql://test-user:test-pass@localhost:5432/test"
os.environ.setdefault("DATABASE_URL", TEST_DATABASE_URL)

from local_pulse.public_runtime.api.edit_routes import (
    PatchEventRequest,
    PosterMediaSyncItem,
    PosterMediaSyncRequest,
    _build_search_blob_patches,
    _rebuild_full_text,
    can_edit_poster,
    delete_poster,
    delete_poster_media,
    get_my_posters,
    get_poster_status,
    patch_event,
    replace_poster_media,
    require_poster_owner,
    sync_poster_media,
    upload_poster_media,
)

USER_EMAIL = "user@example.com"
POSTER_ID = "00000000-0000-0000-0000-000000000001"
OTHER_EMAIL = "other@example.com"
VALID_TITLE = "Event"
CREATED_AT = datetime(2026, 1, 1, 0, 0)
FILE_PATH = "posters/1.jpg"
STATUS_COMPILED = "compiled"
STATUS_PENDING = "pending_enrichment"


def _build_db_pool() -> MagicMock:
    conn = MagicMock()
    transaction_context = AsyncMock()
    transaction_context.__aenter__.return_value = None
    transaction_context.__aexit__.return_value = None
    conn.transaction.return_value = transaction_context
    pool = MagicMock()
    acquire_context = AsyncMock()
    acquire_context.__aenter__.return_value = conn
    acquire_context.__aexit__.return_value = None
    pool.acquire.return_value = acquire_context
    return pool


def _build_db_pool_with_row(row: dict[str, object] | None) -> MagicMock:
    conn = MagicMock()
    conn.fetchrow = AsyncMock(return_value=row)
    pool = MagicMock()
    acquire_context = AsyncMock()
    acquire_context.__aenter__.return_value = conn
    acquire_context.__aexit__.return_value = None
    pool.acquire.return_value = acquire_context
    return pool


def _build_db_pool_with_rows(rows: list[dict[str, object]]) -> MagicMock:
    conn = MagicMock()
    conn.fetch = AsyncMock(return_value=rows)
    pool = MagicMock()
    acquire_context = AsyncMock()
    acquire_context.__aenter__.return_value = conn
    acquire_context.__aexit__.return_value = None
    pool.acquire.return_value = acquire_context
    return pool


def _build_edit_pool() -> tuple[MagicMock, MagicMock]:
    conn = MagicMock()
    conn.execute = AsyncMock()
    conn.executemany = AsyncMock()
    conn.fetchrow = AsyncMock(return_value={"search_blob": "{}"})
    conn.fetch = AsyncMock(return_value=[])
    transaction_context = AsyncMock()
    transaction_context.__aenter__.return_value = None
    transaction_context.__aexit__.return_value = None
    conn.transaction.return_value = transaction_context
    pool = MagicMock()
    acquire_context = AsyncMock()
    acquire_context.__aenter__.return_value = conn
    acquire_context.__aexit__.return_value = None
    pool.acquire.return_value = acquire_context
    return conn, pool


@pytest.mark.asyncio
async def test_require_poster_owner_blocks_non_owner() -> None:
    with (
        patch(
            "local_pulse.public_runtime.api.edit_routes.db.verify_poster_ownership",
            new=AsyncMock(return_value=False),
        ),
        pytest.raises(HTTPException) as exc_info,
    ):
        await require_poster_owner("poster-1", "user@example.com")

    assert exc_info.value.status_code == 403


@pytest.mark.asyncio
async def test_require_poster_owner_allows_owner() -> None:
    with patch(
        "local_pulse.public_runtime.api.edit_routes.db.verify_poster_ownership",
        new=AsyncMock(return_value=True),
    ):
        await require_poster_owner("poster-1", "user@example.com")


@pytest.mark.asyncio
async def test_can_edit_poster_returns_generic_error_on_failure() -> None:
    with (
        patch(
            "local_pulse.public_runtime.api.edit_routes.db.verify_poster_ownership",
            new=AsyncMock(side_effect=RuntimeError("boom")),
        ),
        pytest.raises(HTTPException) as exc_info,
    ):
        await can_edit_poster("poster-1", user_email="user@example.com")

    assert exc_info.value.status_code == 500
    assert exc_info.value.detail == "Failed to check edit permission"


@pytest.mark.asyncio
async def test_can_edit_poster_returns_true_for_owner() -> None:
    with patch(
        "local_pulse.public_runtime.api.edit_routes.db.verify_poster_ownership",
        new=AsyncMock(return_value=True),
    ):
        response = await can_edit_poster(POSTER_ID, user_email=USER_EMAIL)

    payload = json.loads(response.body)
    assert payload["can_edit"] is True


@pytest.mark.asyncio
async def test_can_edit_poster_returns_false_for_non_owner() -> None:
    with patch(
        "local_pulse.public_runtime.api.edit_routes.db.verify_poster_ownership",
        new=AsyncMock(return_value=False),
    ):
        response = await can_edit_poster(POSTER_ID, user_email=USER_EMAIL)

    payload = json.loads(response.body)
    assert payload["can_edit"] is False


@pytest.mark.asyncio
async def test_get_my_posters_returns_generic_error_on_failure() -> None:
    pool = MagicMock()
    pool.acquire.side_effect = RuntimeError("boom")

    with patch("local_pulse.public_runtime.api.edit_routes.db.pool", pool):
        with pytest.raises(HTTPException) as exc_info:
            await get_my_posters(user_email="user@example.com")

    assert exc_info.value.status_code == 500
    assert exc_info.value.detail == "Failed to fetch posters"


@pytest.mark.asyncio
async def test_get_my_posters_uses_event_datetimes_when_event_datetime_missing() -> None:
    row = {
        "poster_id": UUID("00000000-0000-0000-0000-000000000000"),
        "file_path": "posters/1.jpg",
        "status": "compiled",
        "created_at": datetime(2026, 1, 1, 0, 0),
        "search_blob": {
            "title": "Test Event",
            "event_datetimes": ["2026-01-02"],
        },
    }
    pool = _build_db_pool_with_rows([row])

    with (
        patch("local_pulse.public_runtime.api.edit_routes.db.pool", pool),
        patch(
            "local_pulse.public_runtime.api.edit_routes.db.get_poster_url",
            return_value="/poster.jpg",
        ),
    ):
        response = await get_my_posters(user_email="user@example.com")

    payload = json.loads(response.body)
    assert payload[0]["event_date"] == "2026-01-02"


@pytest.mark.asyncio
async def test_get_my_posters_includes_published_flag() -> None:
    row = {
        "poster_id": UUID("00000000-0000-0000-0000-000000000002"),
        "file_path": "posters/2.jpg",
        "status": "compiled",
        "published": True,
        "created_at": datetime(2026, 1, 2, 0, 0),
        "search_blob": {
            "title": "Published Event",
            "event_datetime": "2026-01-03",
        },
    }
    pool = _build_db_pool_with_rows([row])

    with (
        patch("local_pulse.public_runtime.api.edit_routes.db.pool", pool),
        patch(
            "local_pulse.public_runtime.api.edit_routes.db.get_poster_url",
            return_value="/poster.jpg",
        ),
    ):
        response = await get_my_posters(user_email="user@example.com")

    payload = json.loads(response.body)
    assert payload[0]["published"] is True


@pytest.mark.asyncio
async def test_get_poster_status_returns_generic_error_on_failure() -> None:
    pool = MagicMock()
    pool.acquire.side_effect = RuntimeError("boom")

    with patch("local_pulse.public_runtime.api.edit_routes.db.pool", pool):
        with pytest.raises(HTTPException) as exc_info:
            await get_poster_status(
                "00000000-0000-0000-0000-000000000000",
                user_email="user@example.com",
            )

    assert exc_info.value.status_code == 500
    assert exc_info.value.detail == "Failed to fetch poster status"


@pytest.mark.asyncio
async def test_get_poster_status_returns_failed_reason() -> None:
    poster_id = "00000000-0000-0000-0000-000000000000"
    row = {
        "poster_id": poster_id,
        "status": "failed",
        "uploaded_by": "user@example.com",
        "failed_reason": "Pre-enrichment failed",
        "title": None,
        "is_safe": True,
        "rejection_reason": None,
    }
    pool = _build_db_pool_with_row(row)

    with patch("local_pulse.public_runtime.api.edit_routes.db.pool", pool):
        response = await get_poster_status(poster_id, user_email="user@example.com")

    assert response.status_code == 200
    payload = json.loads(response.body)
    assert payload["status"] == "failed"
    assert payload["is_failed"] is True
    assert payload["failed_reason"] == "Pre-enrichment failed"


@pytest.mark.asyncio
async def test_delete_poster_returns_generic_error_on_failure() -> None:
    with (
        patch(
            "local_pulse.public_runtime.api.edit_routes.db.get_poster_metadata",
            new=AsyncMock(side_effect=RuntimeError("boom")),
        ),
        pytest.raises(HTTPException) as exc_info,
    ):
        await delete_poster(
            UUID("00000000-0000-0000-0000-000000000000"),
            user_email="user@example.com",
        )

    assert exc_info.value.status_code == 500
    assert exc_info.value.detail == "Failed to delete poster"


@pytest.mark.asyncio
async def test_can_edit_poster_returns_true_payload() -> None:
    with patch(
        "local_pulse.public_runtime.api.edit_routes.db.verify_poster_ownership",
        new=AsyncMock(return_value=True),
    ):
        response = await can_edit_poster(POSTER_ID, user_email=USER_EMAIL)

    payload = json.loads(response.body)
    assert payload["can_edit"] is True


@pytest.mark.asyncio
async def test_can_edit_poster_returns_false_payload() -> None:
    with patch(
        "local_pulse.public_runtime.api.edit_routes.db.verify_poster_ownership",
        new=AsyncMock(return_value=False),
    ):
        response = await can_edit_poster(POSTER_ID, user_email=USER_EMAIL)

    payload = json.loads(response.body)
    assert payload["can_edit"] is False


@pytest.mark.asyncio
async def test_get_my_posters_handles_invalid_search_blob_json() -> None:
    row = {
        "poster_id": UUID(POSTER_ID),
        "file_path": "posters/1.jpg",
        "status": "compiled",
        "created_at": CREATED_AT,
        "search_blob": "{invalid",
    }
    pool = _build_db_pool_with_rows([row])

    with (
        patch("local_pulse.public_runtime.api.edit_routes.db.pool", pool),
        patch(
            "local_pulse.public_runtime.api.edit_routes.db.get_poster_url",
            return_value="/poster.jpg",
        ),
    ):
        response = await get_my_posters(user_email=USER_EMAIL)

    payload = json.loads(response.body)
    assert payload[0]["title"] is None


@pytest.mark.asyncio
async def test_get_poster_status_rejects_invalid_uuid() -> None:
    with pytest.raises(HTTPException) as exc_info:
        await get_poster_status("invalid-id", user_email=USER_EMAIL)

    assert exc_info.value.status_code == 400


@pytest.mark.asyncio
async def test_get_poster_status_not_found() -> None:
    pool = _build_db_pool_with_row(None)

    with patch("local_pulse.public_runtime.api.edit_routes.db.pool", pool):
        with pytest.raises(HTTPException) as exc_info:
            await get_poster_status(POSTER_ID, user_email=USER_EMAIL)

    assert exc_info.value.status_code == 404


@pytest.mark.asyncio
async def test_get_poster_status_blocks_non_owner() -> None:
    row = {
        "poster_id": POSTER_ID,
        "status": "compiled",
        "uploaded_by": OTHER_EMAIL,
        "failed_reason": None,
        "title": None,
        "is_safe": True,
        "rejection_reason": None,
    }
    pool = _build_db_pool_with_row(row)

    with patch("local_pulse.public_runtime.api.edit_routes.db.pool", pool):
        with pytest.raises(HTTPException) as exc_info:
            await get_poster_status(POSTER_ID, user_email=USER_EMAIL)

    assert exc_info.value.status_code == 403


@pytest.mark.asyncio
async def test_delete_poster_returns_not_found() -> None:
    poster_uuid = UUID(POSTER_ID)

    with (
        patch(
            "local_pulse.public_runtime.api.edit_routes.db.get_poster_metadata",
            new=AsyncMock(return_value=None),
        ),
        pytest.raises(HTTPException) as exc_info,
    ):
        await delete_poster(poster_uuid, user_email=USER_EMAIL)

    assert exc_info.value.status_code == 404


@pytest.mark.asyncio
async def test_delete_poster_blocks_non_owner() -> None:
    poster_uuid = UUID(POSTER_ID)
    metadata = {
        "uploaded_by": OTHER_EMAIL,
        "status": STATUS_COMPILED,
        "file_path": None,
    }

    with (
        patch(
            "local_pulse.public_runtime.api.edit_routes.db.get_poster_metadata",
            new=AsyncMock(return_value=metadata),
        ),
        pytest.raises(HTTPException) as exc_info,
    ):
        await delete_poster(poster_uuid, user_email=USER_EMAIL)

    assert exc_info.value.status_code == 403


@pytest.mark.asyncio
async def test_delete_poster_rejects_unpublished_status() -> None:
    poster_uuid = UUID(POSTER_ID)
    metadata = {
        "uploaded_by": USER_EMAIL,
        "status": STATUS_PENDING,
        "file_path": None,
    }

    with (
        patch(
            "local_pulse.public_runtime.api.edit_routes.db.get_poster_metadata",
            new=AsyncMock(return_value=metadata),
        ),
        pytest.raises(HTTPException) as exc_info,
    ):
        await delete_poster(poster_uuid, user_email=USER_EMAIL)

    assert exc_info.value.status_code == 409


@pytest.mark.asyncio
async def test_delete_poster_deletes_file_and_record() -> None:
    poster_uuid = UUID(POSTER_ID)
    metadata = {
        "uploaded_by": USER_EMAIL,
        "status": STATUS_COMPILED,
        "file_path": FILE_PATH,
    }
    storage_backend = MagicMock()
    storage_backend.delete_file.return_value = True

    with (
        patch(
            "local_pulse.public_runtime.api.edit_routes.db.get_poster_metadata",
            new=AsyncMock(return_value=metadata),
        ),
        patch(
            "local_pulse.public_runtime.api.edit_routes.db.delete_poster",
            new=AsyncMock(return_value=True),
        ),
        patch(
            "local_pulse.ingestion.core.storage_registry.get_storage_backend",
            return_value=storage_backend,
        ),
    ):
        response = await delete_poster(poster_uuid, user_email=USER_EMAIL)

    payload = json.loads(response.body)
    assert payload["status"] == "success"
    storage_backend.delete_file.assert_called_once_with(FILE_PATH)


@pytest.mark.asyncio
async def test_delete_poster_marks_cleanup_failed_when_primary_file_delete_returns_false() -> None:
    poster_uuid = UUID(POSTER_ID)
    metadata = {
        "uploaded_by": USER_EMAIL,
        "status": STATUS_COMPILED,
        "file_path": FILE_PATH,
    }
    storage_backend = MagicMock()
    storage_backend.delete_file.return_value = False
    media_pool = _build_db_pool_with_rows([])

    with (
        patch(
            "local_pulse.public_runtime.api.edit_routes.db.get_poster_metadata",
            new=AsyncMock(return_value=metadata),
        ),
        patch(
            "local_pulse.public_runtime.api.edit_routes.db.delete_poster",
            new=AsyncMock(return_value=True),
        ),
        patch("local_pulse.public_runtime.api.edit_routes.db.pool", media_pool),
        patch(
            "local_pulse.ingestion.core.storage_registry.get_storage_backend",
            return_value=storage_backend,
        ),
    ):
        response = await delete_poster(poster_uuid, user_email=USER_EMAIL)

    payload = json.loads(response.body)
    assert payload["cleanup_status"] == "failed"
    assert "poster_file_delete_failed" in payload["cleanup_errors"]


@pytest.mark.asyncio
async def test_delete_poster_marks_cleanup_failed_when_media_delete_returns_false() -> None:
    poster_uuid = UUID(POSTER_ID)
    metadata = {
        "uploaded_by": USER_EMAIL,
        "status": STATUS_COMPILED,
        "file_path": None,
    }
    storage_backend = MagicMock()
    storage_backend.delete_file.side_effect = [False, True]
    media_pool = _build_db_pool_with_rows(
        [{"storage_path": "media/storage.jpg", "preview_path": "media/preview.jpg"}]
    )

    with (
        patch(
            "local_pulse.public_runtime.api.edit_routes.db.get_poster_metadata",
            new=AsyncMock(return_value=metadata),
        ),
        patch(
            "local_pulse.public_runtime.api.edit_routes.db.delete_poster",
            new=AsyncMock(return_value=True),
        ),
        patch("local_pulse.public_runtime.api.edit_routes.db.pool", media_pool),
        patch(
            "local_pulse.ingestion.core.storage_registry.get_storage_backend",
            return_value=storage_backend,
        ),
    ):
        response = await delete_poster(poster_uuid, user_email=USER_EMAIL)

    payload = json.loads(response.body)
    assert payload["cleanup_status"] == "failed"
    assert "poster_media_storage_delete_failed" in payload["cleanup_errors"]
    assert "poster_media_preview_delete_failed" not in payload["cleanup_errors"]


@pytest.mark.asyncio
async def test_delete_poster_raises_when_delete_fails() -> None:
    poster_uuid = UUID(POSTER_ID)
    metadata = {
        "uploaded_by": USER_EMAIL,
        "status": STATUS_COMPILED,
        "file_path": FILE_PATH,
    }
    storage_backend = MagicMock()

    with (
        patch(
            "local_pulse.public_runtime.api.edit_routes.db.get_poster_metadata",
            new=AsyncMock(return_value=metadata),
        ),
        patch(
            "local_pulse.public_runtime.api.edit_routes.db.delete_poster",
            new=AsyncMock(return_value=False),
        ),
        patch(
            "local_pulse.ingestion.core.storage_registry.get_storage_backend",
            return_value=storage_backend,
        ),
    ):
        with pytest.raises(HTTPException) as exc_info:
            await delete_poster(poster_uuid, user_email=USER_EMAIL)

    assert exc_info.value.status_code == 404
    storage_backend.delete_file.assert_not_called()


# ---- PATCH /api/events/{poster_id} tests ----


@pytest.mark.asyncio
async def test_patch_event_rejects_non_owner() -> None:
    request = PatchEventRequest(title="New Title")
    with (
        patch(
            "local_pulse.public_runtime.api.edit_routes.require_poster_owner",
            new=AsyncMock(side_effect=HTTPException(status_code=403, detail="forbidden")),
        ),
        pytest.raises(HTTPException) as exc_info,
    ):
        await patch_event(POSTER_ID, request, user_email=USER_EMAIL)
    assert exc_info.value.status_code == 403


@pytest.mark.asyncio
async def test_patch_event_rejects_empty_patch() -> None:
    request = PatchEventRequest()
    with (
        patch(
            "local_pulse.public_runtime.api.edit_routes.require_poster_owner",
            new=AsyncMock(),
        ),
        patch(
            "local_pulse.public_runtime.api.edit_routes.db.get_poster_metadata",
            new=AsyncMock(return_value={"status": STATUS_COMPILED}),
        ),
        pytest.raises(HTTPException) as exc_info,
    ):
        await patch_event(POSTER_ID, request, user_email=USER_EMAIL)
    assert exc_info.value.status_code == 400
    assert "No fields" in exc_info.value.detail


@pytest.mark.asyncio
async def test_patch_event_applies_title_update() -> None:
    conn, pool = _build_edit_pool()
    request = PatchEventRequest(title="Updated Title")

    mock_detail = MagicMock()
    mock_detail.poster = MagicMock(
        poster_id=POSTER_ID,
        status="compiled",
        tags=None,
        user_provided_urls=None,
        ticketing_url=None,
        enriched_at=None,
        uploaded_by=None,
    )
    mock_detail.event = MagicMock(
        event_id=POSTER_ID,
        title="Updated Title",
        description=None,
        schedule=None,
        event_datetime=None,
        event_datetimes=None,
        performers=None,
        pricing=None,
        event_page_url=None,
        is_recurring=False,
        recurrence_pattern=None,
        is_cancelled=False,
        is_sold_out=False,
        is_postponed=False,
        is_multi_day=False,
        is_series_instance=False,
        series_name=None,
        event_type=None,
        description_paragraphs=None,
        tags=None,
        lineup_text=None,
        embed_urls=None,
        event_datetime_ranges=None,
    )
    mock_detail.performers = []
    mock_detail.venue = None
    mock_detail.poster_url = "/test.jpg"
    mock_detail.poster_media = []
    mock_detail.venue_name = None
    mock_detail.venue_city = None
    mock_detail.venue_maps_url = None

    with (
        patch(
            "local_pulse.public_runtime.api.edit_routes.require_poster_owner",
            new=AsyncMock(),
        ),
        patch(
            "local_pulse.public_runtime.api.edit_routes.db.get_poster_metadata",
            new=AsyncMock(return_value={"status": STATUS_COMPILED}),
        ),
        patch(
            "local_pulse.public_runtime.api.edit_routes.db.pool",
            pool,
        ),
        patch(
            "local_pulse.public_runtime.api.edit_routes.db.get_event_detail",
            new=AsyncMock(return_value=mock_detail),
        ),
    ):
        response = await patch_event(POSTER_ID, request, user_email=USER_EMAIL)

    # Verify the events table was updated
    calls = [str(call) for call in conn.execute.call_args_list]
    assert any("UPDATE events SET title" in c for c in calls)
    # Verify search_blob was updated
    assert any("jsonb_set" in c for c in calls)
    # Verify edit metadata was stamped
    assert any("last_edited_by" in c for c in calls)
    assert response.status_code == 200


@pytest.mark.asyncio
async def test_patch_event_datetime_uses_timestamptz_cast() -> None:
    """Regression: event_datetime must be cast to timestamptz in the SQL query.

    Without the cast, asyncpg raises UndefinedFunctionError because it cannot
    implicitly convert a text parameter to timestamptz.
    """
    conn, pool = _build_edit_pool()
    request = PatchEventRequest(event_datetime="2026-08-30T14:00:00+02:00")

    mock_detail = MagicMock()
    mock_detail.poster = MagicMock(
        poster_id=POSTER_ID,
        status="compiled",
        tags=None,
        user_provided_urls=None,
        ticketing_url=None,
        enriched_at=None,
        uploaded_by=None,
    )
    mock_detail.event = MagicMock(
        event_id=POSTER_ID,
        title="Test",
        description=None,
        schedule=None,
        event_datetime=datetime(2026, 8, 30, 12, 0),
        event_datetimes=None,
        performers=None,
        pricing=None,
        event_page_url=None,
        is_recurring=False,
        recurrence_pattern=None,
        is_cancelled=False,
        is_sold_out=False,
        is_postponed=False,
        is_multi_day=False,
        is_series_instance=False,
        series_name=None,
        event_type=None,
        description_paragraphs=None,
        tags=None,
        lineup_text=None,
        embed_urls=None,
        event_datetime_ranges=None,
    )
    mock_detail.performers = []
    mock_detail.venue = None
    mock_detail.poster_url = "/test.jpg"
    mock_detail.poster_media = []
    mock_detail.venue_name = None
    mock_detail.venue_city = None
    mock_detail.venue_maps_url = None

    with (
        patch("local_pulse.public_runtime.api.edit_routes.require_poster_owner", new=AsyncMock()),
        patch(
            "local_pulse.public_runtime.api.edit_routes.db.get_poster_metadata",
            new=AsyncMock(return_value={"status": STATUS_COMPILED}),
        ),
        patch("local_pulse.public_runtime.api.edit_routes.db.pool", pool),
        patch(
            "local_pulse.public_runtime.api.edit_routes.db.get_event_detail",
            new=AsyncMock(return_value=mock_detail),
        ),
    ):
        response = await patch_event(POSTER_ID, request, user_email=USER_EMAIL)

    calls = [str(call) for call in conn.execute.call_args_list]
    # The SQL must cast event_datetime to timestamptz
    assert any("::timestamptz" in c for c in calls), (
        f"event_datetime UPDATE must use ::timestamptz cast. SQL calls: {calls}"
    )
    assert response.status_code == 200


@pytest.mark.asyncio
async def test_patch_event_description_paragraphs() -> None:
    """Regression: description_paragraphs must be patchable as an array field."""
    conn, pool = _build_edit_pool()
    request = PatchEventRequest(description_paragraphs=["Para 1", "Para 2"])

    mock_detail = MagicMock()
    mock_detail.poster = MagicMock(
        poster_id=POSTER_ID,
        status="compiled",
        tags=None,
        user_provided_urls=None,
        ticketing_url=None,
        enriched_at=None,
        uploaded_by=None,
    )
    mock_detail.event = MagicMock(
        event_id=POSTER_ID,
        title="Test",
        description=None,
        schedule=None,
        event_datetime=None,
        event_datetimes=None,
        performers=None,
        pricing=None,
        event_page_url=None,
        is_recurring=False,
        recurrence_pattern=None,
        is_cancelled=False,
        is_sold_out=False,
        is_postponed=False,
        is_multi_day=False,
        is_series_instance=False,
        series_name=None,
        description_paragraphs=["Para 1", "Para 2"],
        event_type=None,
        tags=None,
        lineup_text=None,
        embed_urls=None,
        event_datetime_ranges=None,
    )
    mock_detail.performers = []
    mock_detail.venue = None
    mock_detail.poster_url = "/test.jpg"
    mock_detail.poster_media = []
    mock_detail.venue_name = None
    mock_detail.venue_city = None
    mock_detail.venue_maps_url = None

    with (
        patch("local_pulse.public_runtime.api.edit_routes.require_poster_owner", new=AsyncMock()),
        patch(
            "local_pulse.public_runtime.api.edit_routes.db.get_poster_metadata",
            new=AsyncMock(return_value={"status": STATUS_COMPILED}),
        ),
        patch("local_pulse.public_runtime.api.edit_routes.db.pool", pool),
        patch(
            "local_pulse.public_runtime.api.edit_routes.db.get_event_detail",
            new=AsyncMock(return_value=mock_detail),
        ),
    ):
        response = await patch_event(POSTER_ID, request, user_email=USER_EMAIL)

    calls = [str(call) for call in conn.execute.call_args_list]
    assert any("description_paragraphs" in c for c in calls)
    assert response.status_code == 200


@pytest.mark.asyncio
async def test_patch_event_returns_404_for_missing_poster() -> None:
    request = PatchEventRequest(title="Title")
    with (
        patch(
            "local_pulse.public_runtime.api.edit_routes.require_poster_owner",
            new=AsyncMock(),
        ),
        patch(
            "local_pulse.public_runtime.api.edit_routes.db.get_poster_metadata",
            new=AsyncMock(return_value=None),
        ),
        pytest.raises(HTTPException) as exc_info,
    ):
        await patch_event(POSTER_ID, request, user_email=USER_EMAIL)
    assert exc_info.value.status_code == 404


@pytest.mark.asyncio
async def test_patch_event_rejects_explicit_null_title() -> None:
    request = PatchEventRequest.model_validate({"title": None})

    with (
        patch(
            "local_pulse.public_runtime.api.edit_routes.require_poster_owner",
            new=AsyncMock(),
        ),
        patch(
            "local_pulse.public_runtime.api.edit_routes.db.get_poster_metadata",
            new=AsyncMock(return_value={"status": STATUS_COMPILED}),
        ),
        pytest.raises(HTTPException) as exc_info,
    ):
        await patch_event(POSTER_ID, request, user_email=USER_EMAIL)

    assert exc_info.value.status_code == 400
    assert exc_info.value.detail == "Title cannot be blank"


def test_patch_event_request_rejects_invalid_event_datetime() -> None:
    with pytest.raises(ValidationError) as exc_info:
        PatchEventRequest(event_datetime="not-a-date")

    assert "event_datetime must be a valid ISO-8601 datetime" in str(exc_info.value)


@pytest.mark.asyncio
async def test_patch_event_tags_updates_events_and_search_blob() -> None:
    """Tags should be written to the events table as an array field and to search_blob."""
    conn, pool = _build_edit_pool()
    request = PatchEventRequest(tags=["electronic", "dance"])

    with (
        patch(
            "local_pulse.public_runtime.api.edit_routes.require_poster_owner",
            new=AsyncMock(),
        ),
        patch(
            "local_pulse.public_runtime.api.edit_routes.db.get_poster_metadata",
            new=AsyncMock(return_value={"status": STATUS_COMPILED}),
        ),
        patch("local_pulse.public_runtime.api.edit_routes.db.pool", pool),
        patch(
            "local_pulse.public_runtime.api.edit_routes.db.get_event_detail",
            new=AsyncMock(return_value=None),
        ),
    ):
        await patch_event(POSTER_ID, request, user_email=USER_EMAIL)

    executed_queries = [call.args[0] for call in conn.execute.await_args_list]
    # tags goes to the events table as an array field
    assert any("UPDATE events SET tags" in query for query in executed_queries)
    # tags also goes to search_blob
    assert any("jsonb_set" in query for query in executed_queries)


# ---- Published-poster media mutation tests ----


@pytest.mark.asyncio
async def test_sync_poster_media_rejects_non_owner() -> None:
    request = PosterMediaSyncRequest(media=[])
    with (
        patch(
            "local_pulse.public_runtime.api.edit_routes.require_poster_owner",
            new=AsyncMock(side_effect=HTTPException(status_code=403, detail="forbidden")),
        ),
        pytest.raises(HTTPException) as exc_info,
    ):
        await sync_poster_media(POSTER_ID, request, user_email=USER_EMAIL)
    assert exc_info.value.status_code == 403


@pytest.mark.asyncio
async def test_sync_poster_media_requires_one_primary() -> None:
    items = [
        PosterMediaSyncItem(id=UUID(POSTER_ID), sort_order=0, is_primary=False),
    ]
    request = PosterMediaSyncRequest(media=items)
    with (
        patch(
            "local_pulse.public_runtime.api.edit_routes.require_poster_owner",
            new=AsyncMock(),
        ),
        pytest.raises(HTTPException) as exc_info,
    ):
        await sync_poster_media(POSTER_ID, request, user_email=USER_EMAIL)
    assert exc_info.value.status_code == 400
    assert "primary" in exc_info.value.detail.lower()


@pytest.mark.asyncio
async def test_sync_poster_media_empty_is_noop() -> None:
    request = PosterMediaSyncRequest(media=[])
    with (
        patch(
            "local_pulse.public_runtime.api.edit_routes.require_poster_owner",
            new=AsyncMock(),
        ),
    ):
        response = await sync_poster_media(POSTER_ID, request, user_email=USER_EMAIL)
    assert response.status_code == 200


@pytest.mark.asyncio
async def test_sync_poster_media_rejects_partial_payload() -> None:
    conn, pool = _build_edit_pool()
    conn.fetch = AsyncMock(
        return_value=[
            {"id": UUID("00000000-0000-0000-0000-000000000010")},
            {"id": UUID("00000000-0000-0000-0000-000000000011")},
        ]
    )
    request = PosterMediaSyncRequest(
        media=[
            PosterMediaSyncItem(
                id=UUID("00000000-0000-0000-0000-000000000010"),
                sort_order=0,
                is_primary=True,
            )
        ]
    )

    with (
        patch(
            "local_pulse.public_runtime.api.edit_routes.require_poster_owner",
            new=AsyncMock(),
        ),
        patch("local_pulse.public_runtime.api.edit_routes.db.pool", pool),
        pytest.raises(HTTPException) as exc_info,
    ):
        await sync_poster_media(POSTER_ID, request, user_email=USER_EMAIL)

    assert exc_info.value.status_code == 400
    assert "include every media item" in exc_info.value.detail


@pytest.mark.asyncio
async def test_sync_poster_media_locks_and_validates_within_transaction() -> None:
    conn, pool = _build_edit_pool()
    first_id = UUID("00000000-0000-0000-0000-000000000010")
    second_id = UUID("00000000-0000-0000-0000-000000000011")
    conn.fetch = AsyncMock(
        return_value=[
            {"id": first_id},
            {"id": second_id},
        ]
    )
    request = PosterMediaSyncRequest(
        media=[
            PosterMediaSyncItem(id=first_id, sort_order=1, is_primary=False),
            PosterMediaSyncItem(id=second_id, sort_order=0, is_primary=True),
        ]
    )

    with (
        patch(
            "local_pulse.public_runtime.api.edit_routes.require_poster_owner",
            new=AsyncMock(),
        ),
        patch("local_pulse.public_runtime.api.edit_routes.db.pool", pool),
    ):
        response = await sync_poster_media(POSTER_ID, request, user_email=USER_EMAIL)

    assert response.status_code == 200
    assert conn.execute.await_args_list[0].args == (
        "SELECT pg_advisory_xact_lock(hashtext($1))",
        POSTER_ID,
    )
    assert "FOR UPDATE" in conn.fetch.await_args.args[0]
    assert conn.executemany.await_args.args[1] == [
        (1, False, first_id, POSTER_ID),
        (0, True, second_id, POSTER_ID),
    ]


@pytest.mark.asyncio
async def test_delete_poster_media_rejects_non_owner() -> None:
    media_id = UUID("00000000-0000-0000-0000-000000000002")
    with (
        patch(
            "local_pulse.public_runtime.api.edit_routes.require_poster_owner",
            new=AsyncMock(side_effect=HTTPException(status_code=403, detail="forbidden")),
        ),
        pytest.raises(HTTPException) as exc_info,
    ):
        await delete_poster_media(POSTER_ID, media_id, user_email=USER_EMAIL)
    assert exc_info.value.status_code == 403


@pytest.mark.asyncio
async def test_delete_poster_media_returns_404_for_missing() -> None:
    media_id = UUID("00000000-0000-0000-0000-000000000002")
    conn = MagicMock()
    conn.fetchrow = AsyncMock(return_value=None)
    pool = MagicMock()
    acquire_context = AsyncMock()
    acquire_context.__aenter__.return_value = conn
    acquire_context.__aexit__.return_value = None
    pool.acquire.return_value = acquire_context

    with (
        patch(
            "local_pulse.public_runtime.api.edit_routes.require_poster_owner",
            new=AsyncMock(),
        ),
        patch("local_pulse.public_runtime.api.edit_routes.db.pool", pool),
        pytest.raises(HTTPException) as exc_info,
    ):
        await delete_poster_media(POSTER_ID, media_id, user_email=USER_EMAIL)
    assert exc_info.value.status_code == 404


@pytest.mark.asyncio
async def test_delete_poster_media_returns_success_payload() -> None:
    media_id = UUID("00000000-0000-0000-0000-000000000012")
    conn = MagicMock()
    conn.fetchrow = AsyncMock(
        return_value={"storage_path": "media/storage.jpg", "preview_path": None}
    )
    pool = MagicMock()
    acquire_context = AsyncMock()
    acquire_context.__aenter__.return_value = conn
    acquire_context.__aexit__.return_value = None
    pool.acquire.return_value = acquire_context

    with (
        patch(
            "local_pulse.public_runtime.api.edit_routes.require_poster_owner",
            new=AsyncMock(),
        ),
        patch("local_pulse.public_runtime.api.edit_routes.db.pool", pool),
        patch(
            "local_pulse.public_runtime.api.edit_routes._storage.delete_object",
            new=AsyncMock(),
        ),
    ):
        response = await delete_poster_media(POSTER_ID, media_id, user_email=USER_EMAIL)

    payload = json.loads(response.body)
    assert payload == {"status": "success"}


@pytest.mark.asyncio
async def test_upload_poster_media_cleans_up_uploaded_object_after_insert_failure() -> None:
    conn = MagicMock()
    conn.execute = AsyncMock()
    conn.fetchrow = AsyncMock(
        side_effect=[
            {"total": 0, "videos": 0},
            RuntimeError("insert failed"),
        ]
    )
    transaction_context = AsyncMock()
    transaction_context.__aenter__.return_value = None
    transaction_context.__aexit__.return_value = None
    conn.transaction.return_value = transaction_context
    pool = MagicMock()
    acquire_context = AsyncMock()
    acquire_context.__aenter__.return_value = conn
    acquire_context.__aexit__.return_value = None
    pool.acquire.return_value = acquire_context
    delete_storage_object_mock = AsyncMock()

    file = MagicMock()
    file.content_type = "image/jpeg"

    with (
        patch(
            "local_pulse.public_runtime.api.edit_routes.require_poster_owner",
            new=AsyncMock(),
        ),
        patch("local_pulse.public_runtime.api.edit_routes.db.pool", pool),
        patch(
            "local_pulse.public_runtime.api.edit_routes.validate_image_upload",
            new=AsyncMock(return_value=(".jpg", b"image-bytes")),
        ),
        patch(
            "local_pulse.public_runtime.api.edit_routes._storage.upload_object",
            new=AsyncMock(),
        ),
        patch(
            "local_pulse.public_runtime.api.edit_routes._storage.delete_object",
            delete_storage_object_mock,
        ),
        patch.object(
            __import__(
                "local_pulse.public_runtime.api.edit_routes", fromlist=["shared_settings"]
            ).shared_settings,
            "local_mode",
            False,
        ),
        pytest.raises(HTTPException) as exc_info,
    ):
        await upload_poster_media(
            POSTER_ID,
            file=file,
            media_type="image",
            sort_order=0,
            is_primary=True,
            user_email=USER_EMAIL,
        )

    assert exc_info.value.status_code == 500
    delete_storage_object_mock.assert_awaited_once()


@pytest.mark.asyncio
async def test_replace_poster_media_updates_row_without_deleting_first() -> None:
    media_id = UUID("00000000-0000-0000-0000-000000000012")
    module = __import__(
        "local_pulse.public_runtime.api.edit_routes", fromlist=["POSTER_MEDIA_BUCKET"]
    )
    conn = MagicMock()
    conn.execute = AsyncMock()
    conn.fetchrow = AsyncMock(
        side_effect=[
            {
                "media_type": "image",
                "storage_path": "media/original.jpg",
                "preview_path": "media/original-preview.jpg",
            },
            {
                "id": media_id,
                "poster_id": UUID(POSTER_ID),
                "media_type": "image",
                "storage_path": "media/replacement.jpg",
                "preview_path": None,
                "sort_order": 1,
                "is_primary": True,
                "width": None,
                "height": None,
                "duration_seconds": None,
            },
        ]
    )
    transaction_context = AsyncMock()
    transaction_context.__aenter__.return_value = None
    transaction_context.__aexit__.return_value = None
    conn.transaction.return_value = transaction_context
    pool = MagicMock()
    acquire_context = AsyncMock()
    acquire_context.__aenter__.return_value = conn
    acquire_context.__aexit__.return_value = None
    pool.acquire.return_value = acquire_context
    delete_storage_object_mock = AsyncMock()
    upload_storage_object_mock = AsyncMock()

    file = MagicMock()
    file.content_type = "image/jpeg"

    with (
        patch(
            "local_pulse.public_runtime.api.edit_routes.require_poster_owner",
            new=AsyncMock(),
        ),
        patch("local_pulse.public_runtime.api.edit_routes.db.pool", pool),
        patch(
            "local_pulse.public_runtime.api.edit_routes.validate_image_upload",
            new=AsyncMock(return_value=(".jpg", b"image-bytes")),
        ),
        patch(
            "local_pulse.public_runtime.api.edit_routes._storage.upload_object",
            upload_storage_object_mock,
        ),
        patch(
            "local_pulse.public_runtime.api.edit_routes._storage.delete_object",
            delete_storage_object_mock,
        ),
        patch.object(
            __import__(
                "local_pulse.public_runtime.api.edit_routes", fromlist=["shared_settings"]
            ).shared_settings,
            "local_mode",
            False,
        ),
    ):
        response = await replace_poster_media(
            POSTER_ID,
            media_id,
            file=file,
            media_type="image",
            sort_order=1,
            is_primary=True,
            user_email=USER_EMAIL,
        )

    payload = json.loads(response.body)
    assert payload["id"] == str(media_id)
    upload_storage_object_mock.assert_awaited_once()
    delete_storage_object_mock.assert_any_await(module.POSTER_MEDIA_BUCKET, "media/original.jpg")
    delete_storage_object_mock.assert_any_await(
        module.POSTER_MEDIA_BUCKET, "media/original-preview.jpg"
    )
    assert delete_storage_object_mock.await_count == 2


@pytest.mark.asyncio
async def test_replace_poster_media_rejects_video_quota_overflow() -> None:
    media_id = UUID("00000000-0000-0000-0000-000000000014")
    conn = MagicMock()
    conn.execute = AsyncMock()
    conn.fetchrow = AsyncMock(
        side_effect=[
            {
                "media_type": "image",
                "storage_path": "media/original.jpg",
                "preview_path": None,
            },
            {"videos": 1},
        ]
    )
    transaction_context = AsyncMock()
    transaction_context.__aenter__.return_value = None
    transaction_context.__aexit__.return_value = None
    conn.transaction.return_value = transaction_context
    pool = MagicMock()
    acquire_context = AsyncMock()
    acquire_context.__aenter__.return_value = conn
    acquire_context.__aexit__.return_value = None
    pool.acquire.return_value = acquire_context
    delete_storage_object_mock = AsyncMock()

    file = MagicMock()
    file.content_type = "video/mp4"

    with (
        patch(
            "local_pulse.public_runtime.api.edit_routes.require_poster_owner",
            new=AsyncMock(),
        ),
        patch("local_pulse.public_runtime.api.edit_routes.db.pool", pool),
        patch(
            "local_pulse.public_runtime.api.edit_routes.validate_video_upload",
            new=AsyncMock(return_value=(".mp4", b"video-bytes")),
        ),
        patch(
            "local_pulse.public_runtime.api.edit_routes._storage.upload_object",
            new=AsyncMock(),
        ),
        patch(
            "local_pulse.public_runtime.api.edit_routes._storage.delete_object",
            delete_storage_object_mock,
        ),
        patch.object(
            __import__(
                "local_pulse.public_runtime.api.edit_routes", fromlist=["shared_settings"]
            ).shared_settings,
            "local_mode",
            False,
        ),
        patch.object(
            __import__(
                "local_pulse.public_runtime.api.edit_routes", fromlist=["MAX_POSTER_VIDEO_FILES"]
            ),
            "MAX_POSTER_VIDEO_FILES",
            1,
        ),
        pytest.raises(HTTPException) as exc_info,
    ):
        await replace_poster_media(
            POSTER_ID,
            media_id,
            file=file,
            media_type="video",
            sort_order=0,
            is_primary=False,
            user_email=USER_EMAIL,
        )

    assert exc_info.value.status_code == 400
    assert exc_info.value.detail == "Poster video limit reached"
    delete_storage_object_mock.assert_awaited_once()


@pytest.mark.asyncio
async def test_replace_poster_media_cleans_up_new_upload_when_target_missing() -> None:
    media_id = UUID("00000000-0000-0000-0000-000000000013")
    conn = MagicMock()
    conn.execute = AsyncMock()
    conn.fetchrow = AsyncMock(return_value=None)
    transaction_context = AsyncMock()
    transaction_context.__aenter__.return_value = None
    transaction_context.__aexit__.return_value = None
    conn.transaction.return_value = transaction_context
    pool = MagicMock()
    acquire_context = AsyncMock()
    acquire_context.__aenter__.return_value = conn
    acquire_context.__aexit__.return_value = None
    pool.acquire.return_value = acquire_context
    delete_storage_object_mock = AsyncMock()

    file = MagicMock()
    file.content_type = "image/jpeg"

    with (
        patch(
            "local_pulse.public_runtime.api.edit_routes.require_poster_owner",
            new=AsyncMock(),
        ),
        patch("local_pulse.public_runtime.api.edit_routes.db.pool", pool),
        patch(
            "local_pulse.public_runtime.api.edit_routes.validate_image_upload",
            new=AsyncMock(return_value=(".jpg", b"image-bytes")),
        ),
        patch(
            "local_pulse.public_runtime.api.edit_routes._storage.upload_object",
            new=AsyncMock(),
        ),
        patch(
            "local_pulse.public_runtime.api.edit_routes._storage.delete_object",
            delete_storage_object_mock,
        ),
        patch.object(
            __import__(
                "local_pulse.public_runtime.api.edit_routes", fromlist=["shared_settings"]
            ).shared_settings,
            "local_mode",
            False,
        ),
        pytest.raises(HTTPException) as exc_info,
    ):
        await replace_poster_media(
            POSTER_ID,
            media_id,
            file=file,
            media_type="image",
            sort_order=0,
            is_primary=False,
            user_email=USER_EMAIL,
        )

    assert exc_info.value.status_code == 404
    delete_storage_object_mock.assert_awaited_once()


# ---- Dropped-field and tags rename regression tests ----


def test_patch_event_request_does_not_accept_location() -> None:
    """location was dropped from PatchEventRequest; verify it is silently ignored."""
    req = PatchEventRequest.model_validate({"location": "Club XYZ", "title": "T"})
    dump = req.model_dump(exclude_unset=True)
    assert "location" not in dump


def test_patch_event_request_does_not_accept_atmosphere_tags() -> None:
    req = PatchEventRequest.model_validate({"atmosphere_tags": ["dark"], "title": "T"})
    dump = req.model_dump(exclude_unset=True)
    assert "atmosphere_tags" not in dump


def test_patch_event_request_does_not_accept_overall_theme() -> None:
    req = PatchEventRequest.model_validate({"overall_theme": "Industrial", "title": "T"})
    dump = req.model_dump(exclude_unset=True)
    assert "overall_theme" not in dump


def test_patch_event_request_does_not_accept_genre_tags() -> None:
    req = PatchEventRequest.model_validate({"genre_tags": ["techno"], "title": "T"})
    dump = req.model_dump(exclude_unset=True)
    assert "genre_tags" not in dump


def test_patch_event_request_does_not_accept_vibe_tags() -> None:
    req = PatchEventRequest.model_validate({"vibe_tags": ["underground"], "title": "T"})
    dump = req.model_dump(exclude_unset=True)
    assert "vibe_tags" not in dump


def test_patch_event_request_does_not_accept_type_tags() -> None:
    req = PatchEventRequest.model_validate({"type_tags": ["party"], "title": "T"})
    dump = req.model_dump(exclude_unset=True)
    assert "type_tags" not in dump


def test_patch_event_request_accepts_tags() -> None:
    req = PatchEventRequest(tags=["electronic", "dance"])
    dump = req.model_dump(exclude_unset=True)
    assert dump["tags"] == ["electronic", "dance"]


def test_rebuild_full_text_uses_tags_not_old_tag_fields() -> None:
    blob = {
        "title": "Party",
        "tags": ["electronic", "dance"],
        # Legacy fields that might linger in existing blobs
        "genre_tags": ["techno"],
        "atmosphere_tags": ["dark"],
        "vibe_tags": ["underground"],
        "type_tags": ["club"],
    }
    result = _rebuild_full_text(blob)
    assert "electronic" in result
    assert "dance" in result
    # Legacy tag lists should NOT be included in full text any more
    assert "techno" not in result
    assert "dark" not in result
    assert "underground" not in result
    assert "club" not in result


def test_rebuild_full_text_handles_empty_tags() -> None:
    blob = {"title": "Quiet Event", "tags": []}
    result = _rebuild_full_text(blob)
    assert result == "Quiet Event"


def test_build_search_blob_patches_includes_tags() -> None:
    patch_dict = {"tags": ["jazz", "live"]}
    result = _build_search_blob_patches(patch_dict, {})
    assert "tags" in result
    assert json.loads(result["tags"]) == ["jazz", "live"]


def test_build_search_blob_patches_omits_dropped_tag_fields() -> None:
    """Ensure atmosphere_tags, genre_tags, vibe_tags, type_tags are NOT written to blob."""
    patch_dict = {
        "atmosphere_tags": ["dark"],
        "genre_tags": ["techno"],
        "vibe_tags": ["underground"],
        "type_tags": ["club"],
    }
    result = _build_search_blob_patches(patch_dict, {})
    assert "atmosphere_tags" not in result
    assert "genre_tags" not in result
    assert "vibe_tags" not in result
    assert "type_tags" not in result


def test_build_search_blob_patches_no_event_type_to_type_tags_sync() -> None:
    """event_type should no longer auto-sync to type_tags in search_blob."""
    patch_dict = {"event_type": "concert"}
    blob_str_mapping = {"event_type": "event_type"}
    result = _build_search_blob_patches(patch_dict, blob_str_mapping)
    assert "type_tags" not in result
    assert "event_type" in result


def test_build_search_blob_patches_syncs_event_datetime_ranges() -> None:
    """event_datetime_ranges in the patch gets mirrored into search_blob."""
    ranges = [
        {"start": "2026-05-23T23:00:00+00:00", "stop": "2026-05-24T06:00:00+00:00"},
        {"start": "2026-05-24T23:00:00+00:00", "stop": None},
    ]
    patch_dict = {"event_datetime_ranges": ranges}
    result = _build_search_blob_patches(patch_dict, {})
    assert "event_datetime_ranges" in result
    assert json.loads(result["event_datetime_ranges"]) == ranges


def test_build_search_blob_patches_empty_ranges_clears_blob_field() -> None:
    """Empty ranges patch writes an empty array into the blob (not a missing key)."""
    patch_dict: dict[str, object] = {"event_datetime_ranges": []}
    result = _build_search_blob_patches(patch_dict, {})
    assert "event_datetime_ranges" in result
    assert json.loads(result["event_datetime_ranges"]) == []
