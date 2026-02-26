"""Tests for shared Supabase client helpers."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from local_pulse.shared import supabase_client as supabase_module

BASE_URL = "https://supabase.test"
SECRET_KEY = "secret-key"
BUCKET_NAME = "drafts"
OBJECT_PATH = "user-1/poster.jpg"
SIGNED_PATH = "/object/sign/drafts/user-1/poster.jpg"
SIGNED_URL = f"{BASE_URL}/storage/v1{SIGNED_PATH}"
USER_ID = "user-123"
USER_METADATA = {"role": "tester"}
SIGNED_RESPONSE = {"signedURL": SIGNED_PATH}


@dataclass
class DummyResponse:
    payload: dict[str, Any]
    status_code: int = 200

    def json(self) -> dict[str, Any]:
        return self.payload

    def raise_for_status(self) -> None:
        return None


class DummyAsyncClient:
    def __init__(self, response: DummyResponse) -> None:
        self.response = response
        self.post = AsyncMock(return_value=response)
        self.delete = AsyncMock(return_value=response)
        self.get = AsyncMock(return_value=response)
        self.put = AsyncMock(return_value=response)

    async def __aenter__(self) -> "DummyAsyncClient":
        return self

    async def __aexit__(
        self, exc_type: object | None, exc: BaseException | None, tb: object | None
    ) -> bool:
        return False


def test_get_supabase_url_raises_when_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(supabase_module.settings, "supabase_url", None)

    with pytest.raises(ValueError, match="SUPABASE_URL"):
        supabase_module.get_supabase_url()


def test_get_supabase_secret_key_raises_when_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(supabase_module.settings, "supabase_secret_key", None)

    with pytest.raises(ValueError, match="SUPABASE_SECRET_KEY"):
        supabase_module.get_supabase_secret_key()


def test_get_supabase_client_caches_instance(monkeypatch: pytest.MonkeyPatch) -> None:
    supabase_module._supabase_client = None
    monkeypatch.setattr(supabase_module, "get_supabase_url", lambda: BASE_URL)
    monkeypatch.setattr(supabase_module, "get_supabase_secret_key", lambda: SECRET_KEY)

    mock_client = MagicMock()

    with patch("supabase.create_client", return_value=mock_client) as mock_create:
        first = supabase_module.get_supabase_client()
        second = supabase_module.get_supabase_client()

    assert first is second
    mock_create.assert_called_once_with(BASE_URL, SECRET_KEY)


@pytest.mark.asyncio
async def test_create_signed_storage_url_returns_signed_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(supabase_module, "get_supabase_url", lambda: BASE_URL)
    monkeypatch.setattr(supabase_module, "get_supabase_secret_key", lambda: SECRET_KEY)

    response = DummyResponse(payload=SIGNED_RESPONSE)
    dummy_client = DummyAsyncClient(response)

    with patch("local_pulse.shared.supabase_client.httpx.AsyncClient", return_value=dummy_client):
        result = await supabase_module.create_signed_storage_url(BUCKET_NAME, OBJECT_PATH)

    assert result == SIGNED_URL
    dummy_client.post.assert_awaited_once()


@pytest.mark.asyncio
async def test_create_signed_storage_url_raises_when_missing_signed_url(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(supabase_module, "get_supabase_url", lambda: BASE_URL)
    monkeypatch.setattr(supabase_module, "get_supabase_secret_key", lambda: SECRET_KEY)

    response = DummyResponse(payload={})
    dummy_client = DummyAsyncClient(response)

    with (
        patch("local_pulse.shared.supabase_client.httpx.AsyncClient", return_value=dummy_client),
        pytest.raises(ValueError, match="signedURL"),
    ):
        await supabase_module.create_signed_storage_url(BUCKET_NAME, OBJECT_PATH)


@pytest.mark.asyncio
async def test_upload_storage_object_posts_payload(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(supabase_module, "get_supabase_url", lambda: BASE_URL)
    monkeypatch.setattr(supabase_module, "get_supabase_secret_key", lambda: SECRET_KEY)

    response = DummyResponse(payload={})
    dummy_client = DummyAsyncClient(response)

    with patch("local_pulse.shared.supabase_client.httpx.AsyncClient", return_value=dummy_client):
        await supabase_module.upload_storage_object(
            BUCKET_NAME,
            OBJECT_PATH,
            b"data",
            "image/jpeg",
        )

    dummy_client.post.assert_awaited_once()


@pytest.mark.asyncio
async def test_delete_storage_object_calls_delete(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(supabase_module, "get_supabase_url", lambda: BASE_URL)
    monkeypatch.setattr(supabase_module, "get_supabase_secret_key", lambda: SECRET_KEY)

    response = DummyResponse(payload={})
    dummy_client = DummyAsyncClient(response)

    with patch("local_pulse.shared.supabase_client.httpx.AsyncClient", return_value=dummy_client):
        await supabase_module.delete_storage_object(BUCKET_NAME, OBJECT_PATH)

    dummy_client.delete.assert_awaited_once()


@pytest.mark.asyncio
async def test_create_signed_upload_storage_url_returns_upload_metadata(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(supabase_module, "get_supabase_url", lambda: BASE_URL)
    monkeypatch.setattr(supabase_module, "get_supabase_secret_key", lambda: SECRET_KEY)

    response = DummyResponse(
        payload={
            "signedUrl": SIGNED_PATH,
            "token": "upload-token",
            "path": OBJECT_PATH,
        }
    )
    dummy_client = DummyAsyncClient(response)

    with patch("local_pulse.shared.supabase_client.httpx.AsyncClient", return_value=dummy_client):
        result = await supabase_module.create_signed_upload_storage_url(BUCKET_NAME, OBJECT_PATH)

    assert result == {
        "upload_url": SIGNED_URL,
        "token": "upload-token",
        "path": OBJECT_PATH,
    }


@pytest.mark.asyncio
async def test_get_storage_object_info_returns_payload(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(supabase_module, "get_supabase_url", lambda: BASE_URL)
    monkeypatch.setattr(supabase_module, "get_supabase_secret_key", lambda: SECRET_KEY)

    payload = {"name": "poster.jpg", "size": 1024}
    response = DummyResponse(payload=payload, status_code=200)
    dummy_client = DummyAsyncClient(response)

    with patch("local_pulse.shared.supabase_client.httpx.AsyncClient", return_value=dummy_client):
        result = await supabase_module.get_storage_object_info(BUCKET_NAME, OBJECT_PATH)

    assert result == payload
    dummy_client.get.assert_awaited_once()


@pytest.mark.asyncio
async def test_get_storage_object_info_raises_not_found(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(supabase_module, "get_supabase_url", lambda: BASE_URL)
    monkeypatch.setattr(supabase_module, "get_supabase_secret_key", lambda: SECRET_KEY)

    response = DummyResponse(payload={}, status_code=404)
    dummy_client = DummyAsyncClient(response)

    with (
        patch("local_pulse.shared.supabase_client.httpx.AsyncClient", return_value=dummy_client),
        pytest.raises(FileNotFoundError, match=f"{BUCKET_NAME}/{OBJECT_PATH}"),
    ):
        await supabase_module.get_storage_object_info(BUCKET_NAME, OBJECT_PATH)


@pytest.mark.asyncio
async def test_update_user_metadata_calls_put(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(supabase_module, "get_supabase_url", lambda: BASE_URL)
    monkeypatch.setattr(supabase_module, "get_supabase_secret_key", lambda: SECRET_KEY)

    response = DummyResponse(payload={})
    dummy_client = DummyAsyncClient(response)

    with patch("local_pulse.shared.supabase_client.httpx.AsyncClient", return_value=dummy_client):
        await supabase_module.update_user_metadata(USER_ID, USER_METADATA)

    dummy_client.put.assert_awaited_once()
