"""Tests for SSRF-safe URL validation."""


from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from unittest.mock import AsyncMock, patch

import pytest

from local_pulse.shared import url_validator
from local_pulse.shared.url_validator import (
    URLValidationError,
    _is_local_urls_allowed,
    safe_fetch,
    validate_url_safe,
)


@dataclass
class DummyResponse:
    is_redirect: bool = False
    is_permanent_redirect: bool = False
    headers: dict[str, str] = field(default_factory=dict)
    content: bytes = b""


class DummyAsyncClient:
    def __init__(self, responses: list[DummyResponse]) -> None:
        self.get = AsyncMock(side_effect=responses)

    async def __aenter__(self) -> "DummyAsyncClient":
        return self

    async def __aexit__(
        self, exc_type: object | None, exc: BaseException | None, tb: object | None
    ) -> bool:
        return False


def test_validate_url_safe_blocks_encoded_private_ip(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(url_validator, "_resolve_hostname", lambda _hostname: ["127.0.0.1"])

    with pytest.raises(URLValidationError, match="restricted IP"):
        validate_url_safe("http://%31%32%37.0.0.1", allow_local_urls=False)


def test_validate_url_safe_blocks_metadata_hostname() -> None:
    with pytest.raises(URLValidationError, match="hostname is not allowed"):
        validate_url_safe("http://metadata.google.internal")


def test_validate_url_safe_allows_public_https(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(url_validator, "_resolve_hostname", lambda _hostname: ["93.184.216.34"])

    assert (
        validate_url_safe("https://example.com", allow_local_urls=False) == "https://example.com"
    )


def test_validate_url_safe_rejects_invalid_scheme() -> None:
    with pytest.raises(URLValidationError, match="scheme"):
        validate_url_safe("ftp://example.com", allow_local_urls=False)


def test_validate_url_safe_requires_hostname() -> None:
    with pytest.raises(URLValidationError, match="hostname"):
        validate_url_safe("http:///path", allow_local_urls=False)


def test_validate_url_safe_allows_public_ip(monkeypatch: pytest.MonkeyPatch) -> None:
    def _fail_resolution(_hostname: str) -> list[str]:
        raise AssertionError("Should not resolve hostname for literal IP")

    monkeypatch.setattr(url_validator, "_resolve_hostname", _fail_resolution)

    assert validate_url_safe("http://8.8.8.8", allow_local_urls=False) == "http://8.8.8.8"


def test_validate_url_safe_blocks_private_resolution(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(url_validator, "_resolve_hostname", lambda _hostname: ["10.0.0.1"])

    with pytest.raises(URLValidationError, match="restricted IP"):
        validate_url_safe("http://example.com", allow_local_urls=False)


def test_validate_url_safe_allows_localhost_when_enabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(url_validator, "_resolve_hostname", lambda _hostname: ["127.0.0.1"])

    with patch.object(url_validator.settings, "local_mode", True):
        assert (
            validate_url_safe("http://localhost", allow_local_urls=True) == "http://localhost"
        )


def test_safe_fetch_follows_relative_redirect(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []

    def _fake_get(url: str, *args: object, **kwargs: object) -> DummyResponse:
        calls.append(url)
        if len(calls) == 1:
            return DummyResponse(is_redirect=True, headers={"Location": "/next"})
        return DummyResponse(content=b"ok")

    monkeypatch.setattr(url_validator.requests, "get", _fake_get)

    response = safe_fetch(
        "https://example.com/start",
        validator=lambda url: url,
    )

    assert response.content == b"ok"
    assert calls == ["https://example.com/start", "https://example.com/next"]


def test_safe_fetch_raises_on_missing_location(monkeypatch: pytest.MonkeyPatch) -> None:
    def _fake_get(url: str, *args: object, **kwargs: object) -> DummyResponse:
        return DummyResponse(is_redirect=True, headers={})

    monkeypatch.setattr(url_validator.requests, "get", _fake_get)

    with pytest.raises(URLValidationError, match="Location"):
        safe_fetch(
            "https://example.com/start",
            validator=lambda url: url,
            max_redirects=1,
        )


def test_safe_fetch_raises_on_too_many_redirects(monkeypatch: pytest.MonkeyPatch) -> None:
    def _fake_get(url: str, *args: object, **kwargs: object) -> DummyResponse:
        return DummyResponse(is_redirect=True, headers={"Location": "https://example.com/next"})

    monkeypatch.setattr(url_validator.requests, "get", _fake_get)

    with pytest.raises(URLValidationError, match="Too many redirects"):
        safe_fetch(
            "https://example.com/start",
            validator=lambda url: url,
            max_redirects=0,
        )


@pytest.mark.asyncio
async def test_async_safe_fetch_follows_relative_redirect(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []
    first = DummyResponse(is_redirect=True, headers={"Location": "/next"})
    second = DummyResponse(content=b"ok")
    dummy_client = DummyAsyncClient([])
    responses = [first, second]

    @asynccontextmanager
    async def _fake_async_http_client(*, timeout: int, follow_redirects: bool):
        assert timeout == url_validator.DEFAULT_TIMEOUT
        assert follow_redirects is False
        yield dummy_client

    async def _recorded_get(url: str, *args: object, **kwargs: object) -> DummyResponse:
        calls.append(url)
        return responses.pop(0)

    dummy_client.get = AsyncMock(side_effect=_recorded_get)
    monkeypatch.setattr(url_validator, "async_http_client", _fake_async_http_client)

    response = await url_validator.async_safe_fetch(
        "https://example.com/start",
        validator=lambda url: url,
    )

    assert response.content == b"ok"
    assert calls == ["https://example.com/start", "https://example.com/next"]


@pytest.mark.asyncio
async def test_async_safe_fetch_raises_on_missing_location(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    first = DummyResponse(is_redirect=True, headers={})
    dummy_client = DummyAsyncClient([first])

    @asynccontextmanager
    async def _fake_async_http_client(*, timeout: int, follow_redirects: bool):
        assert timeout == url_validator.DEFAULT_TIMEOUT
        assert follow_redirects is False
        yield dummy_client

    monkeypatch.setattr(url_validator, "async_http_client", _fake_async_http_client)

    with pytest.raises(URLValidationError, match="Location"):
        await url_validator.async_safe_fetch(
            "https://example.com/start",
            validator=lambda url: url,
            max_redirects=1,
        )


class TestIsLocalUrlsAllowed:
    """Tests for production-environment localhost blocking via local_mode."""

    def test_blocks_localhost_when_local_mode_false(self) -> None:
        with patch.object(url_validator.settings, "local_mode", False):
            assert _is_local_urls_allowed() is False

    def test_allows_localhost_when_local_mode_true(self) -> None:
        with (
            patch.object(url_validator.settings, "local_mode", True),
            patch.object(url_validator.settings, "allow_local_urls", True),
        ):
            assert _is_local_urls_allowed() is True

    def test_override_ignored_in_production_mode(self) -> None:
        with patch.object(url_validator.settings, "local_mode", False):
            assert _is_local_urls_allowed(allow_local_override=True) is False

    def test_override_respected_in_local_mode(self) -> None:
        with patch.object(url_validator.settings, "local_mode", True):
            assert _is_local_urls_allowed(allow_local_override=True) is True
            assert _is_local_urls_allowed(allow_local_override=False) is False

    def test_allow_local_urls_setting_ignored_in_production(self) -> None:
        with (
            patch.object(url_validator.settings, "local_mode", False),
            patch.object(url_validator.settings, "allow_local_urls", True),
        ):
            assert _is_local_urls_allowed() is False

    def test_allow_local_urls_setting_respected_in_local_mode(self) -> None:
        with (
            patch.object(url_validator.settings, "local_mode", True),
            patch.object(url_validator.settings, "allow_local_urls", False),
        ):
            assert _is_local_urls_allowed() is False
