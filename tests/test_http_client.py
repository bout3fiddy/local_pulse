"""Tests for shared HTTP client utilities."""

from unittest.mock import AsyncMock, patch

import httpx
import pytest

from apps.shared.http_client import async_http_client, upload_file_with_auth


@pytest.mark.asyncio
async def test_upload_file_with_auth_uses_target_url_for_token() -> None:
    client = AsyncMock()

    with patch("apps.shared.http_client.get_gcp_auth_headers") as mock_headers:
        mock_headers.return_value = {"Authorization": "Bearer token"}

        await upload_file_with_auth(
            client,
            "https://service.example/upload",
            b"payload",
            filename="poster.png",
            content_type="image/png",
            target_url="https://service.example",
        )

        mock_headers.assert_called_once_with("https://service.example")
        args, kwargs = client.post.call_args
        assert args[0] == "https://service.example/upload"
        assert kwargs["files"]["file"] == ("poster.png", b"payload", "image/png")
        assert kwargs["headers"] == {"Authorization": "Bearer token"}


@pytest.mark.asyncio
async def test_upload_file_with_auth_defaults_auth_url_to_base_path() -> None:
    client = AsyncMock()

    with patch("apps.shared.http_client.get_gcp_auth_headers") as mock_headers:
        mock_headers.return_value = {}

        await upload_file_with_auth(
            client,
            "https://service.example/v1/upload",
            b"data",
            filename="poster.jpg",
            content_type="image/jpeg",
        )

        mock_headers.assert_called_once_with("https://service.example/v1")
        args, _ = client.post.call_args
        assert args[0] == "https://service.example/v1/upload"


@pytest.mark.asyncio
async def test_async_http_client_respects_follow_redirects() -> None:
    async with async_http_client(timeout=1.0, follow_redirects=False) as client:
        assert isinstance(client, httpx.AsyncClient)
        assert client.follow_redirects is False
