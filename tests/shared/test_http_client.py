"""Tests for shared HTTP client utilities."""

from unittest.mock import AsyncMock

import httpx
import pytest

from local_pulse.shared.http_client import (
    HttpRequestError,
    HttpStatusError,
    async_http_client,
    handle_http_error,
    upload_file,
)


@pytest.mark.asyncio
async def test_upload_file_posts_multipart() -> None:
    client = AsyncMock()

    await upload_file(
        client,
        "https://service.example/upload",
        b"payload",
        filename="poster.png",
        content_type="image/png",
    )

    args, kwargs = client.post.call_args
    assert args[0] == "https://service.example/upload"
    assert kwargs["files"]["file"] == ("poster.png", b"payload", "image/png")


@pytest.mark.asyncio
async def test_upload_file_passes_params() -> None:
    client = AsyncMock()

    await upload_file(
        client,
        "https://service.example/v1/upload",
        b"data",
        filename="poster.jpg",
        content_type="image/jpeg",
        params={"key": "value"},
    )

    _, kwargs = client.post.call_args
    assert kwargs["params"] == {"key": "value"}


@pytest.mark.asyncio
async def test_async_http_client_respects_follow_redirects() -> None:
    async with async_http_client(timeout=1.0, follow_redirects=False) as client:
        assert isinstance(client, httpx.AsyncClient)
        assert client.follow_redirects is False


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
