"""Tests for frontend edit routes."""

import json
from datetime import datetime
from uuid import UUID
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException

from apps.frontend.api.edit_routes import (
    UpdatePulseScriptRequest,
    can_edit_poster,
    delete_poster,
    get_my_posters,
    get_poster_status,
    require_poster_owner,
    update_pulse_script,
)


def _build_db_pool() -> MagicMock:
    conn = MagicMock()
    conn.transaction.return_value = AsyncMock(
        __aenter__=AsyncMock(),
        __aexit__=AsyncMock(),
    )
    pool = MagicMock()
    pool.acquire.return_value = AsyncMock(
        __aenter__=AsyncMock(return_value=conn),
        __aexit__=AsyncMock(),
    )
    return pool


def _build_db_pool_with_row(row: dict[str, object]) -> MagicMock:
    conn = MagicMock()
    conn.fetchrow = AsyncMock(return_value=row)
    pool = MagicMock()
    pool.acquire.return_value = AsyncMock(
        __aenter__=AsyncMock(return_value=conn),
        __aexit__=AsyncMock(),
    )
    return pool


def _build_db_pool_with_rows(rows: list[dict[str, object]]) -> MagicMock:
    conn = MagicMock()
    conn.fetch = AsyncMock(return_value=rows)
    pool = MagicMock()
    pool.acquire.return_value = AsyncMock(
        __aenter__=AsyncMock(return_value=conn),
        __aexit__=AsyncMock(),
    )
    return pool


@pytest.mark.asyncio
async def test_require_poster_owner_blocks_non_owner() -> None:
    with patch(
        "apps.frontend.api.edit_routes.db.verify_poster_ownership",
        new=AsyncMock(return_value=False),
    ):
        with pytest.raises(HTTPException) as exc_info:
            await require_poster_owner("poster-1", "user@example.com")

    assert exc_info.value.status_code == 403


@pytest.mark.asyncio
async def test_require_poster_owner_allows_owner() -> None:
    with patch(
        "apps.frontend.api.edit_routes.db.verify_poster_ownership",
        new=AsyncMock(return_value=True),
    ):
        await require_poster_owner("poster-1", "user@example.com")


@pytest.mark.asyncio
async def test_can_edit_poster_returns_generic_error_on_failure() -> None:
    with patch(
        "apps.frontend.api.edit_routes.db.verify_poster_ownership",
        new=AsyncMock(side_effect=RuntimeError("boom")),
    ):
        with pytest.raises(HTTPException) as exc_info:
            await can_edit_poster("poster-1", user_email="user@example.com")

    assert exc_info.value.status_code == 500
    assert exc_info.value.detail == "Failed to check edit permission"


@pytest.mark.asyncio
async def test_get_my_posters_returns_generic_error_on_failure() -> None:
    pool = MagicMock()
    pool.acquire.side_effect = RuntimeError("boom")

    with patch("apps.frontend.api.edit_routes.db.pool", pool):
        with pytest.raises(HTTPException) as exc_info:
            await get_my_posters(user_email="user@example.com")

    assert exc_info.value.status_code == 500
    assert exc_info.value.detail == "Failed to fetch posters"


@pytest.mark.asyncio
async def test_get_my_posters_ignores_event_datetimes_when_event_datetime_missing() -> None:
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
        patch("apps.frontend.api.edit_routes.db.pool", pool),
        patch("apps.frontend.api.edit_routes.db.get_poster_url", return_value="/poster.jpg"),
    ):
        response = await get_my_posters(user_email="user@example.com")

    payload = json.loads(response.body)
    assert payload[0]["event_date"] is None


@pytest.mark.asyncio
async def test_get_poster_status_returns_generic_error_on_failure() -> None:
    pool = MagicMock()
    pool.acquire.side_effect = RuntimeError("boom")

    with patch("apps.frontend.api.edit_routes.db.pool", pool):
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

    with patch("apps.frontend.api.edit_routes.db.pool", pool):
        response = await get_poster_status(poster_id, user_email="user@example.com")

    assert response.status_code == 200
    payload = json.loads(response.body)
    assert payload["status"] == "failed"
    assert payload["is_failed"] is True
    assert payload["failed_reason"] == "Pre-enrichment failed"


@pytest.mark.asyncio
async def test_delete_poster_returns_generic_error_on_failure() -> None:
    with patch(
        "apps.frontend.api.edit_routes.db.get_poster_metadata",
        new=AsyncMock(side_effect=RuntimeError("boom")),
    ):
        with pytest.raises(HTTPException) as exc_info:
            await delete_poster(
                UUID("00000000-0000-0000-0000-000000000000"),
                user_email="user@example.com",
            )

    assert exc_info.value.status_code == 500
    assert exc_info.value.detail == "Failed to delete poster"


@pytest.mark.asyncio
async def test_update_pulse_script_returns_generic_error_on_failure() -> None:
    request = UpdatePulseScriptRequest(compiled_pulse_script="new content")

    with (
        patch("apps.frontend.api.edit_routes.require_poster_owner", new=AsyncMock()),
        patch(
            "apps.frontend.api.edit_routes.sanitize_pulse_script",
            return_value="new content",
        ),
        patch(
            "apps.frontend.api.edit_routes.extract_search_blob",
            side_effect=RuntimeError("boom"),
        ),
    ):
        with pytest.raises(HTTPException) as exc_info:
            await update_pulse_script(
                "poster-6",
                request,
                user_email="user@example.com",
            )

    assert exc_info.value.status_code == 500
    assert exc_info.value.detail == "Failed to update Pulse Script"
