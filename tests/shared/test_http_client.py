"""Tests for shared HTTP client utilities."""

import os

import httpx
import pytest

from local_pulse.shared.http_client import (
    HttpRequestError,
    HttpStatusError,
    async_http_client,
    handle_http_error,
)

_PROXY_VARS = ("ALL_PROXY", "all_proxy", "HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy")


@pytest.mark.asyncio
async def test_async_http_client_respects_follow_redirects(monkeypatch: pytest.MonkeyPatch) -> None:
    for var in _PROXY_VARS:
        monkeypatch.delenv(var, raising=False)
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
