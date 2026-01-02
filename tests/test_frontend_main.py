"""Tests for frontend main endpoints."""

import json
from io import BytesIO
from unittest.mock import AsyncMock, patch

import pytest
from pydantic import ValidationError

from starlette.datastructures import Headers, UploadFile
from starlette.requests import Request

from apps.frontend.main import (
    SearchTelemetryRequest,
    UpdateProfileRequest,
    get_spa_events,
    record_search_telemetry,
    upload_user_avatar,
)
from apps.frontend.models import EventSummary
from apps.frontend.services.avatar_service import AvatarProcessingResult
from apps.shared.constants import AVATAR_STORAGE_PREFIX


def _make_event_summary(poster_id: str) -> EventSummary:
    return EventSummary(poster_id=poster_id, title=f"Event {poster_id}", poster_url="/api/posters/x.jpg")


def _build_request(headers: dict[str, str]) -> Request:
    async def receive() -> dict[str, object]:
        return {"type": "http.request", "body": b"", "more_body": False}

    scope = {
        "type": "http",
        "method": "POST",
        "path": "/api/events/search/telemetry",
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
        "apps.frontend.main.db.get_all_events",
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
        "apps.frontend.main.db.get_all_events",
        new=AsyncMock(return_value=events),
    ):
        response = await get_spa_events(limit=3, offset=0)

    payload = json.loads(response.body)

    assert payload["count"] == 2
    assert payload["has_more"] is False
    assert len(payload["events"]) == 2


@pytest.mark.asyncio
async def test_record_search_telemetry_persists_payload() -> None:
    telemetry = SearchTelemetryRequest(
        query="live jazz",
        results_count=2,
        status="success",
        anon_id="anon-123",
        timezone="UTC",
        device_type="desktop",
        browser="chrome",
        language="en-US",
        location=None,
    )

    request = _build_request({"X-Geo-Country": "NL"})

    with patch(
        "apps.frontend.main.db.record_search_telemetry",
        new=AsyncMock(return_value=None),
    ) as mock_record:
        response = await record_search_telemetry(telemetry, request, user=None)

    assert response.status_code == 204
    assert mock_record.await_args is not None
    payload = mock_record.await_args.args[0]
    assert payload["anon_id"] == "anon-123"
    assert payload["query"] == "live jazz"
    assert payload["ip_region"] == "NL"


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

    with patch(
        "apps.frontend.main.process_avatar_upload",
        return_value=processed,
    ) as mock_process, patch(
        "apps.frontend.main.upload_storage_object",
        new=AsyncMock(return_value=None),
    ) as mock_upload, patch(
        "apps.frontend.main.create_signed_storage_url",
        new=AsyncMock(return_value="https://signed.example/avatar.jpg"),
    ):
        response = await upload_user_avatar(file, user)

    assert response.avatar_url == "https://signed.example/avatar.jpg"
    assert response.avatar_path.startswith(f"{AVATAR_STORAGE_PREFIX}/{user['id']}/")
    assert mock_process.called
    assert mock_upload.await_args is not None
    uploaded_args = mock_upload.await_args.args
    assert uploaded_args[1].startswith(f"{AVATAR_STORAGE_PREFIX}/{user['id']}/")
    assert uploaded_args[2] == processed.content
