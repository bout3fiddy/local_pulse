"""Tests for frontend edit routes."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException

from apps.frontend.api.edit_routes import UpdatePosterRequest, update_poster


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


@pytest.mark.asyncio
async def test_update_poster_rejects_unauthorized_user() -> None:
    with (
        patch("apps.frontend.api.edit_routes.db.verify_poster_ownership", new=AsyncMock(return_value=False)),
        patch("apps.frontend.api.edit_routes.db.pool", _build_db_pool()),
    ):
        request = UpdatePosterRequest(title="New Title")

        with pytest.raises(HTTPException) as exc_info:
            await update_poster("poster-1", request, user_email="user@example.com")

    assert exc_info.value.status_code == 403


@pytest.mark.asyncio
async def test_update_poster_partial_update_only_changes_requested_fields() -> None:
    with (
        patch("apps.frontend.api.edit_routes.db.verify_poster_ownership", new=AsyncMock(return_value=True)),
        patch("apps.frontend.api.edit_routes.db.pool", _build_db_pool()),
        patch("apps.frontend.api.edit_routes.apply_update_request", new=AsyncMock()) as mock_apply,
    ):
        request = UpdatePosterRequest(title="Updated Title")

        response = await update_poster("poster-2", request, user_email="user@example.com")

    assert response.status_code == 200
    assert mock_apply.await_args is not None
    payload = mock_apply.await_args.kwargs["payload"]
    assert payload.title == "Updated Title"
    assert payload.event_datetime is None
    assert payload.venue_name is None


@pytest.mark.asyncio
async def test_update_poster_handles_missing_vision_context() -> None:
    with (
        patch("apps.frontend.api.edit_routes.db.verify_poster_ownership", new=AsyncMock(return_value=True)),
        patch("apps.frontend.api.edit_routes.db.pool", _build_db_pool()),
        patch("apps.frontend.api.edit_routes.apply_update_request", new=AsyncMock()) as mock_apply,
    ):
        request = UpdatePosterRequest(description="Updated description")

        response = await update_poster("poster-3", request, user_email="user@example.com")

    assert response.status_code == 200
    assert mock_apply.await_args is not None
