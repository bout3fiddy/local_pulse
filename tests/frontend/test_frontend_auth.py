"""Tests for frontend auth helpers."""

from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

from apps.frontend.api import auth as frontend_auth

AUTH_HEADER = "Bearer test-token"
MIXED_CASE_EMAIL = "User@Example.com"


@pytest.mark.asyncio
async def test_verify_auth_token_requires_authorization_header() -> None:
    with pytest.raises(HTTPException) as exc_info:
        await frontend_auth.verify_auth_token(None)

    assert exc_info.value.status_code == 401
    assert exc_info.value.detail == "Missing Authorization header"


@pytest.mark.asyncio
async def test_verify_auth_token_returns_normalized_email(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        frontend_auth,
        "get_current_user",
        AsyncMock(return_value={"email": MIXED_CASE_EMAIL}),
    )

    email = await frontend_auth.verify_auth_token(AUTH_HEADER)

    assert email == "user@example.com"


@pytest.mark.asyncio
async def test_verify_auth_token_rejects_missing_email_claim(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        frontend_auth,
        "get_current_user",
        AsyncMock(return_value={"email": ""}),
    )

    with pytest.raises(HTTPException) as exc_info:
        await frontend_auth.verify_auth_token(AUTH_HEADER)

    assert exc_info.value.status_code == 401
    assert exc_info.value.detail == "Token missing email claim"


@pytest.mark.asyncio
async def test_verify_auth_token_propagates_http_exception(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    expected = HTTPException(status_code=401, detail="Unauthorized")
    monkeypatch.setattr(frontend_auth, "get_current_user", AsyncMock(side_effect=expected))

    with pytest.raises(HTTPException) as exc_info:
        await frontend_auth.verify_auth_token(AUTH_HEADER)

    assert exc_info.value.detail == "Unauthorized"


@pytest.mark.asyncio
async def test_verify_auth_token_wraps_generic_exception(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        frontend_auth,
        "get_current_user",
        AsyncMock(side_effect=RuntimeError("boom")),
    )

    with pytest.raises(HTTPException) as exc_info:
        await frontend_auth.verify_auth_token(AUTH_HEADER)

    assert exc_info.value.status_code == 401
    assert exc_info.value.detail == "Invalid or expired token. Please sign in again."


@pytest.mark.asyncio
async def test_get_optional_user_email_returns_none_when_header_missing() -> None:
    result = await frontend_auth.get_optional_user_email(None)

    assert result is None


@pytest.mark.asyncio
async def test_get_optional_user_email_returns_normalized_email(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        frontend_auth,
        "get_current_user",
        AsyncMock(return_value={"email": MIXED_CASE_EMAIL}),
    )

    result = await frontend_auth.get_optional_user_email(AUTH_HEADER)

    assert result == "user@example.com"


@pytest.mark.asyncio
async def test_get_optional_user_email_raises_when_auth_backend_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        frontend_auth,
        "get_current_user",
        AsyncMock(side_effect=RuntimeError("boom")),
    )

    with pytest.raises(HTTPException) as exc_info:
        await frontend_auth.get_optional_user_email(AUTH_HEADER)

    assert exc_info.value.status_code == 503
    assert exc_info.value.detail == "Optional authentication unavailable"


@pytest.mark.asyncio
async def test_get_optional_user_email_handles_http_exception(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    monkeypatch.setattr(
        frontend_auth,
        "get_current_user",
        AsyncMock(side_effect=HTTPException(status_code=401, detail="bad token")),
    )

    result = await frontend_auth.get_optional_user_email(AUTH_HEADER)

    assert result is None
    assert "Optional auth rejected token" in caplog.text
