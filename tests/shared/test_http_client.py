"""Tests for shared HTTP client utilities."""

from unittest.mock import AsyncMock, patch

import httpx
import pytest

from local_pulse.shared.http_client import (
    HttpRequestError,
    HttpStatusError,
    async_http_client,
    get_gcp_auth_headers,
    handle_http_error,
    upload_file_with_auth,
)


@pytest.mark.asyncio
async def test_upload_file_with_auth_uses_target_url_for_token() -> None:
    client = AsyncMock()

    with patch("local_pulse.shared.http_client.get_gcp_auth_headers") as mock_headers:
        mock_headers.return_value = {"Authorization": "Bearer token"}

        await upload_file_with_auth(
            client,
            "https://service.example/upload",
            b"payload",
            filename="poster.png",
            content_type="image/png",
            target_url="https://service.example",
        )

        mock_headers.assert_called_once_with("https://service.example", require_auth=True)
        args, kwargs = client.post.call_args
        assert args[0] == "https://service.example/upload"
        assert kwargs["files"]["file"] == ("poster.png", b"payload", "image/png")
        assert kwargs["headers"] == {"Authorization": "Bearer token"}


@pytest.mark.asyncio
async def test_upload_file_with_auth_defaults_auth_url_to_base_path() -> None:
    client = AsyncMock()

    with patch("local_pulse.shared.http_client.get_gcp_auth_headers") as mock_headers:
        mock_headers.return_value = {}

        await upload_file_with_auth(
            client,
            "https://service.example/v1/upload",
            b"data",
            filename="poster.jpg",
            content_type="image/jpeg",
        )

        mock_headers.assert_called_once_with("https://service.example/v1", require_auth=True)
        args, _ = client.post.call_args
        assert args[0] == "https://service.example/v1/upload"


@pytest.mark.asyncio
async def test_async_http_client_respects_follow_redirects() -> None:
    async with async_http_client(timeout=1.0, follow_redirects=False) as client:
        assert isinstance(client, httpx.AsyncClient)
        assert client.follow_redirects is False


def test_get_gcp_auth_headers_returns_empty_when_no_token() -> None:
    with patch("local_pulse.shared.http_client.get_gcp_identity_token", return_value=None):
        assert get_gcp_auth_headers("https://service.example") == {}


def test_get_gcp_auth_headers_includes_token() -> None:
    with patch("local_pulse.shared.http_client.get_gcp_identity_token", return_value="token"):
        assert get_gcp_auth_headers("https://service.example") == {"Authorization": "Bearer token"}


def test_handle_http_error_wraps_request_error() -> None:
    request = httpx.Request("GET", "https://service.example")
    error = httpx.RequestError("boom", request=request)

    with pytest.raises(HttpRequestError) as exc_info:
        handle_http_error(error, "fetch data")

    assert "fetch data" in str(exc_info.value)


def test_handle_http_error_wraps_status_error() -> None:
    request = httpx.Request("GET", "https://service.example")
    response = httpx.Response(500, request=request)
    error = httpx.HTTPStatusError("bad", request=request, response=response)

    with pytest.raises(HttpStatusError) as exc_info:
        handle_http_error(error, "fetch data")

    assert exc_info.value.status_code == 500


def test_handle_http_error_reraises_unknown_error() -> None:
    error = RuntimeError("boom")

    with pytest.raises(RuntimeError):
        handle_http_error(error, "fetch data")
