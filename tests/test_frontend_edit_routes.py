"""Tests for frontend edit routes."""

from io import BytesIO
import json
from uuid import UUID
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from starlette.datastructures import Headers, UploadFile

from apps.frontend.api.edit_routes import (
    UpdatePosterRequest,
    UpdatePulseScriptRequest,
    can_edit_poster,
    delete_poster,
    get_my_posters,
    get_poster_status,
    replace_poster_image,
    require_poster_owner,
    search_spotify_artists,
    update_poster,
    update_pulse_script,
)
from apps.shared.constants import SPOTIFY_MAX_SEARCH_LIMIT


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
async def test_search_spotify_artists_requires_query() -> None:
    with pytest.raises(HTTPException) as exc_info:
        await search_spotify_artists(query="", limit=10, user_email="user@example.com")

    assert exc_info.value.status_code == 400


@pytest.mark.asyncio
async def test_search_spotify_artists_clamps_limit() -> None:
    extractor = MagicMock()
    extractor.search_artists.return_value = []

    with patch("apps.frontend.api.edit_routes.SpotifyExtractor", return_value=extractor):
        await search_spotify_artists(query="test", limit=200, user_email="user@example.com")

    extractor.search_artists.assert_called()
    _, kwargs = extractor.search_artists.call_args
    assert kwargs["limit"] <= SPOTIFY_MAX_SEARCH_LIMIT


@pytest.mark.asyncio
async def test_search_spotify_artists_handles_empty_results() -> None:
    extractor = MagicMock()
    extractor.search_artists.return_value = []

    with patch("apps.frontend.api.edit_routes.SpotifyExtractor", return_value=extractor):
        response = await search_spotify_artists(query="test", limit=5, user_email="user@example.com")

    assert response.body is not None
    assert b"artists" in response.body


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
async def test_update_poster_returns_generic_error_on_failure() -> None:
    pool = MagicMock()
    pool.acquire.side_effect = RuntimeError("boom")

    with (
        patch("apps.frontend.api.edit_routes.require_poster_owner", new=AsyncMock()),
        patch(
            "apps.frontend.api.edit_routes.validate_update_fields",
            return_value=(None, None),
        ),
        patch("apps.frontend.api.edit_routes.db.pool", pool),
    ):
        with pytest.raises(HTTPException) as exc_info:
            await update_poster(
                "poster-4",
                UpdatePosterRequest(title="Updated Title"),
                user_email="user@example.com",
            )

    assert exc_info.value.status_code == 500
    assert exc_info.value.detail == "Failed to update poster"


@pytest.mark.asyncio
async def test_replace_poster_image_returns_generic_error_on_failure() -> None:
    file = UploadFile(
        BytesIO(b"image-data"),
        filename="poster.png",
        headers=Headers({"content-type": "image/png"}),
    )

    with (
        patch("apps.frontend.api.edit_routes.require_poster_owner", new=AsyncMock()),
        patch(
            "apps.frontend.api.edit_routes.validate_image_upload",
            new=AsyncMock(return_value=(".png", b"image-data")),
        ),
        patch(
            "apps.ingestion.core.storage.get_storage_backend",
            side_effect=RuntimeError("boom"),
        ),
    ):
        with pytest.raises(HTTPException) as exc_info:
            await replace_poster_image(
                "poster-5",
                file,
                user_email="user@example.com",
            )

    assert exc_info.value.status_code == 500
    assert exc_info.value.detail == "Failed to replace image"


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


@pytest.mark.asyncio
async def test_search_spotify_artists_returns_generic_error_on_failure() -> None:
    extractor = MagicMock()
    extractor.search_artists.side_effect = RuntimeError("boom")

    with patch("apps.frontend.api.edit_routes.SpotifyExtractor", return_value=extractor):
        with pytest.raises(HTTPException) as exc_info:
            await search_spotify_artists(query="test", limit=5, user_email="user@example.com")

    assert exc_info.value.status_code == 500
    assert exc_info.value.detail == "Failed to search Spotify"


def test_update_poster_rejects_invalid_urls() -> None:
    with pytest.raises(ValidationError):
        UpdatePosterRequest(ticketing_url="not-a-url")


def test_update_poster_rejects_overlong_title() -> None:
    long_title = "x" * 300
    with pytest.raises(ValidationError):
        UpdatePosterRequest(title=long_title)


class TestSpotifySearchAuthentication:
    """Tests for authentication on /api/spotify/search endpoint (CWE-306, CWE-862)."""

    def test_spotify_search_returns_401_without_auth(self) -> None:
        """Unauthenticated requests to /api/spotify/search should return 401."""
        from fastapi.testclient import TestClient

        from apps.frontend.main import app

        client = TestClient(app, raise_server_exceptions=False)
        response = client.get("/api/spotify/search", params={"query": "test"})

        assert response.status_code == 401
        assert "Missing Authorization header" in response.json().get("detail", "")
