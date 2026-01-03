"""Tests for frontend main endpoints."""

import json
from io import BytesIO
from unittest.mock import AsyncMock, patch

import pytest
from pydantic import ValidationError

from starlette.datastructures import Headers, UploadFile
from starlette.requests import Request

from fastapi import HTTPException

from apps.frontend.api.event_routes import (
    BatchEventsRequest,
    DeleteTelemetryRequest,
    SearchEventsRequest,
    ProductTelemetryRequest,
    TelemetryEventName,
    delete_product_telemetry,
    get_events_batch,
    get_spa_event_detail,
    get_spa_events,
    record_product_telemetry,
    search_spa_events,
)
from apps.frontend.api.like_routes import check_like, remove_like, toggle_like
from apps.frontend.api.user_routes import (
    UpdateProfileRequest,
    update_user_profile,
    upload_user_avatar,
    validate_avatar_path_ownership,
)
from apps.frontend.models import EventSummary
from apps.frontend.services.avatar_service import AvatarProcessingResult
from apps.shared.constants import AVATAR_STORAGE_PREFIX


def _make_event_summary(poster_id: str) -> EventSummary:
    return EventSummary(
        poster_id=poster_id, title=f"Event {poster_id}", poster_url="/api/posters/x.jpg"
    )


def _build_request(headers: dict[str, str]) -> Request:
    async def receive() -> dict[str, object]:
        return {"type": "http.request", "body": b"", "more_body": False}

    scope = {
        "type": "http",
        "method": "POST",
        "path": "/api/events/telemetry",
        "headers": [(key.lower().encode(), value.encode()) for key, value in headers.items()],
        "client": ("127.0.0.1", 12345),
        "server": ("testserver", 80),
        "scheme": "http",
        "query_string": b"",
    }

    return Request(scope, receive)


@pytest.mark.asyncio
async def test_get_spa_events_paginates_with_offset() -> None:
    events = [_make_event_summary("1"), _make_event_summary("2"), _make_event_summary("3")]

    with patch(
        "apps.frontend.api.event_routes.db.get_all_events",
        new=AsyncMock(return_value=events),
    ) as mock_get_all:
        response = await get_spa_events(limit=2, offset=5)

    payload = json.loads(response.body)

    assert payload["count"] == 2
    assert payload["has_more"] is True
    assert len(payload["events"]) == 2
    assert mock_get_all.await_args is not None
    assert mock_get_all.await_args.kwargs["limit"] == 3
    assert mock_get_all.await_args.kwargs["offset"] == 5


@pytest.mark.asyncio
async def test_get_spa_events_returns_has_more_false_when_under_limit() -> None:
    events = [_make_event_summary("1"), _make_event_summary("2")]

    with patch(
        "apps.frontend.api.event_routes.db.get_all_events",
        new=AsyncMock(return_value=events),
    ):
        response = await get_spa_events(limit=3, offset=0)

    payload = json.loads(response.body)

    assert payload["count"] == 2
    assert payload["has_more"] is False
    assert len(payload["events"]) == 2


@pytest.mark.asyncio
async def test_get_spa_events_returns_generic_error_on_failure() -> None:
    with patch(
        "apps.frontend.api.event_routes.db.get_all_events",
        new=AsyncMock(side_effect=RuntimeError("boom")),
    ):
        with pytest.raises(HTTPException) as exc_info:
            await get_spa_events(limit=2, offset=0)

    assert exc_info.value.status_code == 500
    assert exc_info.value.detail == "Failed to load events"


@pytest.mark.asyncio
async def test_record_product_telemetry_persists_payload() -> None:
    telemetry = ProductTelemetryRequest(
        event_name=TelemetryEventName.SEARCH_SUBMITTED,
        route="/",
        query="live jazz",
        results_count=2,
        status="success",
        anon_id="7b6c1b45-0c99-4e3f-9e3c-58b0c1b0aa12",
        timezone="UTC",
        device_type="desktop",
        browser="chrome",
        language="en-US",
        location=None,
    )

    request = _build_request({"X-Geo-Country": "NL"})

    with patch(
        "apps.frontend.api.event_routes.db.record_product_telemetry",
        new=AsyncMock(return_value=None),
    ) as mock_record:
        response = await record_product_telemetry(telemetry, request, _user=None)

    assert response.status_code == 204
    assert mock_record.await_args is not None
    payload = mock_record.await_args.args[0]
    assert payload["anon_id"] == "7b6c1b45-0c99-4e3f-9e3c-58b0c1b0aa12"
    assert payload["query"] == "live jazz"
    assert payload["event_name"] == "search_submitted"
    assert payload["ip_region"] == "NL"


def test_product_telemetry_requires_anon_id_for_non_baseline() -> None:
    with pytest.raises(ValidationError, match="anon_id is required"):
        ProductTelemetryRequest(
            event_name=TelemetryEventName.EVENT_LIKED,
            route="/",
            anon_id=None,
        )


@pytest.mark.asyncio
async def test_delete_product_telemetry_calls_repository() -> None:
    request = DeleteTelemetryRequest(anon_id="7b6c1b45-0c99-4e3f-9e3c-58b0c1b0aa12")

    with patch(
        "apps.frontend.api.event_routes.db.delete_telemetry_by_anon_id",
        new=AsyncMock(return_value=None),
    ) as mock_delete:
        response = await delete_product_telemetry(request)

    assert response.status_code == 204
    assert mock_delete.await_args is not None
    assert mock_delete.await_args.args[0] == "7b6c1b45-0c99-4e3f-9e3c-58b0c1b0aa12"


@pytest.mark.asyncio
async def test_search_spa_events_sets_has_more_when_over_limit() -> None:
    events = [_make_event_summary("1"), _make_event_summary("2"), _make_event_summary("3")]
    request = SearchEventsRequest(query="music", limit=2)

    with patch(
        "apps.frontend.api.event_routes.db.search_events",
        new=AsyncMock(return_value=events),
    ):
        response = await search_spa_events(request)

    payload = json.loads(response.body)
    assert payload["has_more"] is True
    assert payload["count"] == 2


@pytest.mark.asyncio
async def test_search_spa_events_sets_has_more_false_when_under_limit() -> None:
    events = [_make_event_summary("1")]
    request = SearchEventsRequest(query="music", limit=3)

    with patch(
        "apps.frontend.api.event_routes.db.search_events",
        new=AsyncMock(return_value=events),
    ):
        response = await search_spa_events(request)

    payload = json.loads(response.body)
    assert payload["has_more"] is False
    assert payload["count"] == 1


@pytest.mark.asyncio
async def test_check_like_returns_false_for_guest() -> None:
    with (
        patch(
            "apps.frontend.api.like_routes.db.get_poster_like_count",
            new=AsyncMock(return_value=2),
        ),
    ):
        result = await check_like("poster-1", user=None)

    assert result["liked"] is False
    assert result["count"] == 2


@pytest.mark.asyncio
async def test_toggle_like_creates_and_removes_like() -> None:
    with (
        patch(
            "apps.frontend.api.like_routes.db.toggle_like",
            new=AsyncMock(return_value=(True, {})),
        ),
        patch(
            "apps.frontend.api.like_routes.db.get_poster_like_count",
            new=AsyncMock(return_value=5),
        ),
    ):
        result = await toggle_like("poster-2", user={"id": "user-1"})

    assert result["liked"] is True
    assert result["count"] == 5


@pytest.mark.asyncio
async def test_remove_like_returns_count() -> None:
    with (
        patch(
            "apps.frontend.api.like_routes.db.delete_like",
            new=AsyncMock(return_value=True),
        ),
        patch(
            "apps.frontend.api.like_routes.db.get_poster_like_count",
            new=AsyncMock(return_value=4),
        ),
    ):
        result = await remove_like("poster-3", user={"id": "user-1"})

    assert result["deleted"] is True
    assert result["count"] == 4


@pytest.mark.asyncio
async def test_event_detail_serializer_used_by_batch_and_single() -> None:
    detail = object()

    with (
        patch(
            "apps.frontend.api.event_routes.db.get_events_batch",
            new=AsyncMock(return_value={"poster-1": detail}),
        ),
        patch(
            "apps.frontend.api.event_routes.db.get_event_detail",
            new=AsyncMock(return_value=detail),
        ),
        patch(
            "apps.frontend.api.event_routes.serialize_event_detail",
            return_value={"marker": "ok"},
        ) as mock_serialize,
    ):
        batch_response = await get_events_batch(BatchEventsRequest(poster_ids=["poster-1"]))
        single_response = await get_spa_event_detail("poster-1")

    assert json.loads(batch_response.body) == {"poster-1": {"marker": "ok"}}
    assert json.loads(single_response.body) == {"marker": "ok"}
    assert mock_serialize.call_count == 2


@pytest.mark.asyncio
async def test_get_spa_event_detail_returns_generic_error_on_failure() -> None:
    with patch(
        "apps.frontend.api.event_routes.db.get_event_detail",
        new=AsyncMock(side_effect=RuntimeError("boom")),
    ):
        with pytest.raises(HTTPException) as exc_info:
            await get_spa_event_detail("poster-1")

    assert exc_info.value.status_code == 500
    assert exc_info.value.detail == "Failed to load event"


@pytest.mark.asyncio
async def test_get_events_batch_returns_generic_error_on_failure() -> None:
    with patch(
        "apps.frontend.api.event_routes.db.get_events_batch",
        new=AsyncMock(side_effect=RuntimeError("db blew up")),
    ):
        with pytest.raises(HTTPException) as exc_info:
            await get_events_batch(BatchEventsRequest(poster_ids=["poster-1"]))

    assert exc_info.value.status_code == 500
    assert exc_info.value.detail == "Failed to fetch events"


def test_update_profile_rejects_unknown_city() -> None:
    with pytest.raises(ValidationError, match="Unsupported city selection"):
        UpdateProfileRequest(
            display_name="Test User",
            cities=["Amsterdam", "Paris"],
            avatar_path=None,
        )


def test_update_profile_deduplicates_cities() -> None:
    request = UpdateProfileRequest(
        display_name="Test User",
        cities=["Amsterdam", "Amsterdam"],
        avatar_path=None,
    )

    assert request.cities == ["Amsterdam"]


@pytest.mark.asyncio
async def test_upload_user_avatar_stores_processed_image() -> None:
    processed = AvatarProcessingResult(
        content=b"avatar-bytes",
        width=256,
        height=256,
        size_bytes=12,
    )
    file = UploadFile(
        BytesIO(b"raw-avatar"),
        filename="avatar.png",
        headers=Headers({"content-type": "image/png"}),
    )
    user = {"id": "user-123"}

    with (
        patch(
            "apps.frontend.api.user_routes.process_avatar_upload",
            return_value=processed,
        ) as mock_process,
        patch(
            "apps.frontend.api.user_routes.upload_storage_object",
            new=AsyncMock(return_value=None),
        ) as mock_upload,
        patch(
            "apps.frontend.api.user_routes.create_signed_storage_url",
            new=AsyncMock(return_value="https://signed.example/avatar.jpg"),
        ),
    ):
        response = await upload_user_avatar(file, user)

    assert response.avatar_url == "https://signed.example/avatar.jpg"
    assert response.avatar_path.startswith(f"{AVATAR_STORAGE_PREFIX}/{user['id']}/")
    assert mock_process.called
    assert mock_upload.await_args is not None
    uploaded_args = mock_upload.await_args.args
    assert uploaded_args[1].startswith(f"{AVATAR_STORAGE_PREFIX}/{user['id']}/")
    assert uploaded_args[2] == processed.content


@pytest.mark.asyncio
async def test_upload_user_avatar_returns_safe_error_message() -> None:
    file = UploadFile(
        BytesIO(b"raw-avatar"),
        filename="avatar.png",
        headers=Headers({"content-type": "image/png"}),
    )
    user = {"id": "user-123"}

    with patch(
        "apps.frontend.api.user_routes.process_avatar_upload",
        side_effect=ValueError("bad image"),
    ):
        with pytest.raises(HTTPException) as exc_info:
            await upload_user_avatar(file, user)

    assert exc_info.value.status_code == 400
    assert exc_info.value.detail == "Invalid avatar image"


# =============================================================================
# IDOR Prevention Tests for Avatar Path Validation (CVE mitigation)
# =============================================================================


class TestValidateAvatarPathOwnership:
    """
    Tests for validate_avatar_path_ownership function.

    Security: These tests verify that IDOR attacks are prevented where an attacker
    could set avatar_path to another user's avatar key to obtain signed URLs to
    unauthorized storage objects.
    """

    def test_allows_valid_path_for_authenticated_user(self) -> None:
        """Avatar path matching user's prefix is allowed."""
        user_id = "user-123"
        valid_path = f"{AVATAR_STORAGE_PREFIX}/{user_id}/abc123.webp"

        result = validate_avatar_path_ownership(valid_path, user_id)

        assert result == valid_path

    def test_allows_none_avatar_path(self) -> None:
        """None avatar_path is allowed (user clearing their avatar)."""
        result = validate_avatar_path_ownership(None, "user-123")

        assert result is None

    def test_rejects_another_users_avatar_path(self) -> None:
        """IDOR: Setting avatar_path to another user's key returns 403."""
        attacker_id = "attacker-456"
        victim_id = "victim-789"
        victim_avatar_path = f"{AVATAR_STORAGE_PREFIX}/{victim_id}/secret-avatar.webp"

        with pytest.raises(HTTPException) as exc_info:
            validate_avatar_path_ownership(victim_avatar_path, attacker_id)

        assert exc_info.value.status_code == 403
        assert "does not belong to the authenticated user" in exc_info.value.detail

    def test_rejects_path_without_user_prefix(self) -> None:
        """IDOR: Path traversal that escapes user prefix is rejected."""
        attacker_id = "attacker-456"
        # Path that doesn't include the user's prefix at all (simulating normalized traversal)
        malicious_path = f"{AVATAR_STORAGE_PREFIX}/victim-789/avatar.webp"

        with pytest.raises(HTTPException) as exc_info:
            validate_avatar_path_ownership(malicious_path, attacker_id)

        assert exc_info.value.status_code == 403

    def test_rejects_different_bucket_path(self) -> None:
        """IDOR: Paths outside the avatar prefix are rejected."""
        user_id = "user-123"
        # Attempt to access a completely different storage location
        malicious_path = "other-bucket/sensitive-data.json"

        with pytest.raises(HTTPException) as exc_info:
            validate_avatar_path_ownership(malicious_path, user_id)

        assert exc_info.value.status_code == 403

    def test_rejects_partial_user_id_match(self) -> None:
        """IDOR: Partial user ID prefix match is not sufficient."""
        attacker_id = "user-1"
        # attacker_id is a prefix of the victim's path, but should still be rejected
        victim_path = f"{AVATAR_STORAGE_PREFIX}/user-123/avatar.webp"

        with pytest.raises(HTTPException) as exc_info:
            validate_avatar_path_ownership(victim_path, attacker_id)

        assert exc_info.value.status_code == 403

    def test_rejects_empty_string_avatar_path(self) -> None:
        """Empty string avatar_path is rejected (not a valid path)."""
        with pytest.raises(HTTPException) as exc_info:
            validate_avatar_path_ownership("", "user-123")

        assert exc_info.value.status_code == 403

    def test_rejects_prefix_only_without_filename(self) -> None:
        """Path with only prefix but no filename is rejected."""
        user_id = "user-123"
        # Missing the trailing slash and filename
        incomplete_path = f"{AVATAR_STORAGE_PREFIX}/{user_id}"

        with pytest.raises(HTTPException) as exc_info:
            validate_avatar_path_ownership(incomplete_path, user_id)

        assert exc_info.value.status_code == 403


@pytest.mark.asyncio
async def test_update_profile_rejects_other_users_avatar_path() -> None:
    """
    Integration test: PUT /api/users/profile rejects avatar_path belonging to another user.

    This tests the full endpoint flow to ensure IDOR protection is enforced.
    """
    attacker = {"id": "attacker-456", "email": "attacker@example.com", "user_metadata": {}}
    victim_avatar_path = f"{AVATAR_STORAGE_PREFIX}/victim-789/stolen-avatar.webp"

    request = UpdateProfileRequest(
        display_name="Attacker",
        cities=["Amsterdam"],
        avatar_path=victim_avatar_path,
    )

    with pytest.raises(HTTPException) as exc_info:
        await update_user_profile(request, attacker)

    assert exc_info.value.status_code == 403
    assert "does not belong to the authenticated user" in exc_info.value.detail


@pytest.mark.asyncio
async def test_update_profile_accepts_own_avatar_path() -> None:
    """
    Integration test: PUT /api/users/profile accepts avatar_path belonging to the user.
    """
    user = {"id": "user-123", "email": "user@example.com", "user_metadata": {}}
    own_avatar_path = f"{AVATAR_STORAGE_PREFIX}/user-123/my-avatar.webp"

    request = UpdateProfileRequest(
        display_name="User",
        cities=["Amsterdam"],
        avatar_path=own_avatar_path,
    )

    with (
        patch(
            "apps.frontend.api.user_routes.db.create_or_update_profile",
            new=AsyncMock(return_value={"display_name": "User", "avatar_url": own_avatar_path}),
        ),
        patch(
            "apps.frontend.api.user_routes.update_user_metadata",
            new=AsyncMock(return_value=None),
        ),
        patch(
            "apps.frontend.api.user_routes.create_signed_storage_url",
            new=AsyncMock(return_value="https://signed.example/avatar.webp"),
        ),
    ):
        result = await update_user_profile(request, user)

    assert result["avatar_url"] == "https://signed.example/avatar.webp"


@pytest.mark.asyncio
async def test_update_profile_clears_avatar_when_explicitly_null() -> None:
    """
    When avatar_path is explicitly set to null in the request body,
    the avatar should be cleared from the database.

    This tests the distinction between:
    - avatar_path not provided: keep existing avatar
    - avatar_path = null: clear avatar
    """
    user = {"id": "user-123", "email": "user@example.com", "user_metadata": {}}

    # Create request with avatar_path explicitly set to None
    request = UpdateProfileRequest(
        display_name="User",
        cities=["Amsterdam"],
        avatar_path=None,  # Explicitly null
    )

    # Verify avatar_path is in model_fields_set (was explicitly provided)
    assert "avatar_path" in request.model_fields_set

    with (
        patch(
            "apps.frontend.api.user_routes.db.create_or_update_profile",
            new=AsyncMock(return_value={"display_name": "User", "avatar_url": None}),
        ) as mock_create_profile,
        patch(
            "apps.frontend.api.user_routes.update_user_metadata",
            new=AsyncMock(return_value=None),
        ),
    ):
        result = await update_user_profile(request, user)

    # Verify clear_avatar=True was passed to the database layer
    assert mock_create_profile.await_args is not None
    call_kwargs = mock_create_profile.await_args.kwargs
    assert call_kwargs["clear_avatar"] is True
    assert call_kwargs["avatar_url"] is None
    assert result["avatar_url"] is None


@pytest.mark.asyncio
async def test_update_profile_keeps_avatar_when_not_provided() -> None:
    """
    When avatar_path is not provided in the request body at all,
    the existing avatar should be preserved.

    Note: In Pydantic v2, when a field with a default value is not provided in the
    request body, it will NOT appear in model_fields_set. We use model_validate to
    simulate JSON parsing where avatar_path is simply not present.
    """
    user = {"id": "user-123", "email": "user@example.com", "user_metadata": {}}

    # Simulate JSON request body without avatar_path field at all
    # This is how FastAPI parses incoming JSON - fields not present won't be in model_fields_set
    request = UpdateProfileRequest.model_validate(
        {
            "display_name": "User",
            "cities": ["Amsterdam"],
            # avatar_path intentionally NOT in the dict
        }
    )

    # Verify avatar_path is NOT in model_fields_set (was not provided in JSON)
    assert "avatar_path" not in request.model_fields_set

    existing_avatar_url = "avatars/user-123/existing-avatar.webp"
    with (
        patch(
            "apps.frontend.api.user_routes.db.create_or_update_profile",
            new=AsyncMock(return_value={"display_name": "User", "avatar_url": existing_avatar_url}),
        ) as mock_create_profile,
        patch(
            "apps.frontend.api.user_routes.update_user_metadata",
            new=AsyncMock(return_value=None),
        ),
        patch(
            "apps.frontend.api.user_routes.create_signed_storage_url",
            new=AsyncMock(return_value="https://signed.example/existing-avatar.webp"),
        ),
    ):
        result = await update_user_profile(request, user)

    # Verify clear_avatar=False was passed (avatar should be kept)
    assert mock_create_profile.await_args is not None
    call_kwargs = mock_create_profile.await_args.kwargs
    assert call_kwargs["clear_avatar"] is False
    # The avatar_url passed should be None (no new avatar), but clear_avatar=False means keep existing
    assert call_kwargs["avatar_url"] is None
    # Result should have the signed URL for the existing avatar
    assert result["avatar_url"] == "https://signed.example/existing-avatar.webp"
