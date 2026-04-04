"""Tests for frontend auth helpers."""

import os
from unittest.mock import AsyncMock

os.environ.setdefault("DATABASE_URL", "postgresql://user:pass@localhost:5432/localpulse")

import pytest
from fastapi import HTTPException

from local_pulse.public_runtime.api import auth as frontend_auth
from local_pulse.shared.cli.tokens import CliPrincipal, CLITokenAuthError

AUTH_HEADER = "Bearer test-token"
CLI_AUTH_HEADER = "Bearer lp_cli_00000000-0000-0000-0000-000000000000_secret"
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
async def test_get_optional_user_email_returns_none_when_auth_backend_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        frontend_auth,
        "get_current_user",
        AsyncMock(side_effect=RuntimeError("boom")),
    )

    result = await frontend_auth.get_optional_user_email(AUTH_HEADER)

    assert result is None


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


# ---------------------------------------------------------------------------
# CLI token path
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_verify_auth_token_accepts_cli_token(monkeypatch: pytest.MonkeyPatch) -> None:
    principal = CliPrincipal(
        user_id="uid", user_email="cli@example.com", token_id="tid", scope="write"
    )
    monkeypatch.setattr(
        frontend_auth,
        "authenticate_cli_bearer_token",
        AsyncMock(return_value=principal),
    )
    mock_pool = object()
    monkeypatch.setattr(frontend_auth.db, "pool", mock_pool)

    email = await frontend_auth.verify_auth_token(CLI_AUTH_HEADER)

    assert email == "cli@example.com"


@pytest.mark.asyncio
async def test_verify_auth_token_rejects_expired_cli_token(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        frontend_auth,
        "authenticate_cli_bearer_token",
        AsyncMock(side_effect=CLITokenAuthError("Token expired")),
    )
    mock_pool = object()
    monkeypatch.setattr(frontend_auth.db, "pool", mock_pool)

    with pytest.raises(HTTPException) as exc_info:
        await frontend_auth.verify_auth_token(CLI_AUTH_HEADER)

    assert exc_info.value.status_code == 401
    assert "Token expired" in exc_info.value.detail


@pytest.mark.asyncio
async def test_verify_auth_token_cli_requires_db_pool(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(frontend_auth.db, "pool", None)

    with pytest.raises(HTTPException) as exc_info:
        await frontend_auth.verify_auth_token(CLI_AUTH_HEADER)

    assert exc_info.value.status_code == 500
    assert exc_info.value.detail == "Database unavailable"


@pytest.mark.asyncio
async def test_get_optional_user_email_accepts_cli_token(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    principal = CliPrincipal(
        user_id="uid", user_email="cli@example.com", token_id="tid", scope="write"
    )
    monkeypatch.setattr(
        frontend_auth,
        "authenticate_cli_bearer_token",
        AsyncMock(return_value=principal),
    )
    mock_pool = object()
    monkeypatch.setattr(frontend_auth.db, "pool", mock_pool)

    result = await frontend_auth.get_optional_user_email(CLI_AUTH_HEADER)

    assert result == "cli@example.com"


@pytest.mark.asyncio
async def test_get_optional_user_email_returns_none_for_bad_cli_token(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        frontend_auth,
        "authenticate_cli_bearer_token",
        AsyncMock(side_effect=CLITokenAuthError("Token expired")),
    )
    mock_pool = object()
    monkeypatch.setattr(frontend_auth.db, "pool", mock_pool)

    result = await frontend_auth.get_optional_user_email(CLI_AUTH_HEADER)

    assert result is None
