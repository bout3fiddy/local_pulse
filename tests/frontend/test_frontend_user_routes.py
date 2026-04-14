"""Tests for frontend user routes."""


from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from local_pulse.public_runtime.api import user_routes
from local_pulse.public_runtime.api.user_routes import (
    UpdateProfileRequest,
    _extract_cities,
    validate_avatar_path_ownership,
)
from local_pulse.shared.settings import settings


def _mock_like_service(likes: list[dict] | None = None) -> MagicMock:
    """Build a mock LikeService whose get_user_likes returns the given list."""
    service = MagicMock()
    service.get_user_likes = AsyncMock(return_value=likes or [])
    return service


def test_update_profile_request_rejects_too_short_city() -> None:
    with pytest.raises(ValidationError):
        UpdateProfileRequest(display_name="Name", cities=["A"], avatar_path=None)


def test_update_profile_request_deduplicates_cities() -> None:
    request = UpdateProfileRequest(
        display_name="Name",
        cities=["Amsterdam", "amsterdam", " Utrecht ", "UTRECHT"],
        avatar_path=None,
    )

    assert request.cities == ["Amsterdam", "Utrecht"]


def test_update_profile_request_allows_display_name_only() -> None:
    request = UpdateProfileRequest(display_name="Name", avatar_path=None)
    assert request.display_name == "Name"
    assert request.cities is None


def test_update_profile_request_allows_cities_only() -> None:
    request = UpdateProfileRequest(cities=["Test City"], avatar_path=None)
    assert request.display_name is None
    assert request.cities == ["Test City"]


def test_validate_avatar_path_ownership_rejects_other_user() -> None:
    with pytest.raises(HTTPException):
        validate_avatar_path_ownership(
            f"{settings.avatar_storage_prefix}/other/id/avatar.jpg",
            user_id="user-1",
        )


def test_validate_avatar_path_ownership_allows_owner() -> None:
    path = f"{settings.avatar_storage_prefix}/user-1/avatar.jpg"
    assert validate_avatar_path_ownership(path, user_id="user-1") == path


def test_validate_avatar_path_ownership_allows_none() -> None:
    assert validate_avatar_path_ownership(None, user_id="user-1") is None


@pytest.mark.asyncio
async def test_get_current_user_profile_builds_signed_url(monkeypatch: pytest.MonkeyPatch) -> None:
    profile = {
        "display_name": "Tester",
        "avatar_url": "avatars/user-1/pic.jpg",
        "cities": ["Amsterdam"],
    }
    likes = [{"poster_id": "p1"}]
    monkeypatch.setattr(user_routes.db, "get_user_profile", AsyncMock(return_value=profile))
    monkeypatch.setattr(
        user_routes._storage, "create_signed_url", AsyncMock(return_value="https://signed-url")
    )

    user = {"id": "user-1", "email": "test@example.com", "user_metadata": {}}
    result = await user_routes.get_current_user_profile(
        user=user, like_service=_mock_like_service(likes)
    )

    assert result["avatar_url"] == "https://signed-url"
    assert result["likes_count"] == 1
    assert result["cities"] == ["Amsterdam"]


@pytest.mark.asyncio
async def test_get_current_user_profile_handles_signed_url_failure(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level("ERROR")
    profile = {"display_name": "Tester", "avatar_url": "avatars/user-1/pic.jpg"}
    monkeypatch.setattr(user_routes.db, "get_user_profile", AsyncMock(return_value=profile))
    monkeypatch.setattr(
        user_routes._storage, "create_signed_url", AsyncMock(side_effect=RuntimeError("boom"))
    )

    user = {"id": "user-1", "email": "test@example.com", "user_metadata": {}}
    result = await user_routes.get_current_user_profile(
        user=user, like_service=_mock_like_service()
    )

    assert result["avatar_url"] is None
    assert "Failed to create avatar signed URL" in caplog.text


@pytest.mark.asyncio
async def test_update_user_profile_clears_avatar(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(user_routes.db, "create_or_update_profile", AsyncMock(return_value={"avatar_url": None}))
    monkeypatch.setattr(user_routes.db, "update_user_cities", AsyncMock())
    request = UpdateProfileRequest(display_name="Name", cities=["Amsterdam"], avatar_path=None)

    result = await user_routes.update_user_profile(request, user={"id": "user-1", "email": "u@example.com"})

    assert result["avatar_url"] is None
    assert result["cities"] == ["Amsterdam"]


@pytest.mark.asyncio
async def test_update_user_profile_uses_avatar(monkeypatch: pytest.MonkeyPatch) -> None:
    avatar_path = f"{settings.avatar_storage_prefix}/user-1/pic.jpg"
    monkeypatch.setattr(
        user_routes.db,
        "create_or_update_profile",
        AsyncMock(return_value={"avatar_url": avatar_path, "display_name": "New"}),
    )
    monkeypatch.setattr(user_routes.db, "update_user_cities", AsyncMock())
    monkeypatch.setattr(
        user_routes._storage,
        "create_signed_url",
        AsyncMock(return_value="https://signed-avatar"),
    )

    request = UpdateProfileRequest(display_name="New", cities=["Amsterdam"], avatar_path=avatar_path)
    result = await user_routes.update_user_profile(request, user={"id": "user-1", "email": "u@example.com"})

    assert result["avatar_url"] == "https://signed-avatar"


@pytest.mark.asyncio
async def test_update_user_profile_omitted_avatar_keeps_existing(monkeypatch: pytest.MonkeyPatch) -> None:
    called = {}

    async def _create_or_update(
        user_id: str,
        email: str,
        display_name: str | None,
        avatar_url: str | None,
        onboarding_prompted_at: datetime | None = None,
        clear_avatar: bool = False,
    ) -> dict[str, str | None]:
        called["avatar_url"] = avatar_url
        called["clear_avatar"] = clear_avatar
        return {"avatar_url": None, "display_name": display_name}

    monkeypatch.setattr(user_routes.db, "create_or_update_profile", _create_or_update)
    monkeypatch.setattr(user_routes.db, "update_user_cities", AsyncMock())

    request = UpdateProfileRequest(display_name="Keep", cities=["Amsterdam"])
    await user_routes.update_user_profile(request, user={"id": "user-1", "email": "u@example.com"})

    assert called["avatar_url"] is None
    assert called["clear_avatar"] is False


@pytest.mark.asyncio
async def test_update_user_profile_rejects_idor(monkeypatch: pytest.MonkeyPatch) -> None:
    request = UpdateProfileRequest(display_name="Name", cities=["Amsterdam"], avatar_path="avatars/other/pic.jpg")

    with pytest.raises(HTTPException):
        await user_routes.update_user_profile(request, user={"id": "user-1", "email": "u@example.com"})


@pytest.mark.asyncio
async def test_update_user_profile_handles_internal_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        user_routes.db,
        "create_or_update_profile",
        AsyncMock(side_effect=RuntimeError("boom")),
    )
    request = UpdateProfileRequest(display_name="Name", cities=["Amsterdam"], avatar_path=None)

    with pytest.raises(HTTPException) as exc_info:
        await user_routes.update_user_profile(request, user={"id": "user-1", "email": "u@example.com"})

    assert exc_info.value.status_code == 500
    assert exc_info.value.detail == "Failed to update profile"


@pytest.mark.asyncio
async def test_update_user_profile_omits_cities_update(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        user_routes.db,
        "create_or_update_profile",
        AsyncMock(return_value={"avatar_url": None, "display_name": "Name", "cities": ["Paris"]}),
    )
    update_cities = AsyncMock()
    monkeypatch.setattr(user_routes.db, "update_user_cities", update_cities)

    request = UpdateProfileRequest(display_name="Name", avatar_path=None)
    result = await user_routes.update_user_profile(
        request,
        user={"id": "user-1", "email": "u@example.com", "user_metadata": {}},
    )

    update_cities.assert_not_called()
    assert result["cities"] == ["Paris"]


@pytest.mark.asyncio
async def test_upload_user_avatar_success(monkeypatch: pytest.MonkeyPatch) -> None:
    processed = SimpleNamespace(content=b"processed")
    monkeypatch.setattr(user_routes, "process_avatar_upload", lambda data: processed)
    monkeypatch.setattr(user_routes._storage, "upload_object", AsyncMock())
    monkeypatch.setattr(user_routes._storage, "create_signed_url", AsyncMock(return_value="signed"))

    file_obj = SimpleNamespace(read=AsyncMock(return_value=b"rawbytes"))
    result = await user_routes.upload_user_avatar(file=file_obj, user={"id": "user-9"})

    assert result.avatar_path.startswith(f"{settings.avatar_storage_prefix}/user-9/")
    assert result.avatar_url == "signed"


@pytest.mark.asyncio
async def test_upload_user_avatar_invalid(monkeypatch: pytest.MonkeyPatch) -> None:
    def _process(_: bytes) -> None:
        raise ValueError("bad image")

    monkeypatch.setattr(user_routes, "process_avatar_upload", _process)

    file_obj = SimpleNamespace(read=AsyncMock(return_value=b"rawbytes"))

    with pytest.raises(HTTPException):
        await user_routes.upload_user_avatar(file=file_obj, user={"id": "user-9"})


@pytest.mark.asyncio
async def test_upload_user_avatar_handles_internal_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    processed = SimpleNamespace(content=b"processed")
    monkeypatch.setattr(user_routes, "process_avatar_upload", lambda data: processed)
    monkeypatch.setattr(
        user_routes._storage, "upload_object", AsyncMock(side_effect=RuntimeError("boom"))
    )
    monkeypatch.setattr(user_routes._storage, "create_signed_url", AsyncMock(return_value="signed"))

    file_obj = SimpleNamespace(read=AsyncMock(return_value=b"rawbytes"))

    with pytest.raises(HTTPException) as exc_info:
        await user_routes.upload_user_avatar(file=file_obj, user={"id": "user-9"})

    assert exc_info.value.status_code == 500
    assert exc_info.value.detail == "Failed to upload avatar"


# ---------------------------------------------------------------------------
# _extract_cities tests
# ---------------------------------------------------------------------------


def test_extract_cities_returns_list_from_profile() -> None:
    assert _extract_cities({"cities": ["Amsterdam", "Utrecht"]}) == ["Amsterdam", "Utrecht"]


def test_extract_cities_returns_empty_for_none_profile() -> None:
    assert _extract_cities(None) == []


def test_extract_cities_returns_empty_for_missing_key() -> None:
    assert _extract_cities({"display_name": "Test"}) == []


def test_extract_cities_returns_empty_for_empty_list() -> None:
    assert _extract_cities({"cities": []}) == []


def test_extract_cities_parses_json_string() -> None:
    """asyncpg returns jsonb as strings; _extract_cities must parse them."""
    assert _extract_cities({"cities": '["Amsterdam", "Utrecht"]'}) == ["Amsterdam", "Utrecht"]
    assert _extract_cities({"cities": "[]"}) == []


def test_extract_cities_returns_empty_for_non_json_string() -> None:
    """Non-JSON strings should not crash, just return empty."""
    assert _extract_cities({"cities": "not-json"}) == []


def test_extract_cities_returns_empty_for_none_value() -> None:
    assert _extract_cities({"cities": None}) == []


@pytest.mark.asyncio
async def test_get_current_user_profile_parses_jsonb_string_cities(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Profile endpoint should parse JSON-string cities from asyncpg."""
    profile = {"display_name": "Tester", "avatar_url": None, "cities": '["Amsterdam"]'}
    monkeypatch.setattr(user_routes.db, "get_user_profile", AsyncMock(return_value=profile))

    user = {"id": "user-1", "email": "test@example.com", "user_metadata": {}}
    result = await user_routes.get_current_user_profile(
        user=user, like_service=_mock_like_service()
    )

    assert result["cities"] == ["Amsterdam"]
