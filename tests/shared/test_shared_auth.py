"""Tests for local_pulse.shared.auth utilities."""

from __future__ import annotations

import os
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from fastapi import HTTPException

from tests.constants import HTTP_UNAUTHORIZED

AUTH_HEADER_PREFIX = "Bearer "
TEST_TOKEN = "test-token"
TEST_AUDIENCE = "https://example.com/service"
TEST_USER_ID = "user-123"
TEST_EMAIL = "user@example.com"


def test_get_gcp_identity_token_returns_token() -> None:
    token_value = "token-value"

    with (
        patch.dict(os.environ, {"K_SERVICE": "test-service"}, clear=False),
        patch("local_pulse.shared.auth.default", return_value=(None, None)),
        patch("local_pulse.shared.auth.id_token.fetch_id_token", return_value=token_value) as mock_fetch,
    ):
        from local_pulse.shared.auth import get_gcp_identity_token

        result = get_gcp_identity_token(TEST_AUDIENCE)

    assert result == token_value
    assert mock_fetch.call_count == 1
    assert mock_fetch.call_args.args[1] == TEST_AUDIENCE


def test_get_gcp_identity_token_handles_errors() -> None:
    with patch("local_pulse.shared.auth.default", side_effect=RuntimeError("no creds")):
        from local_pulse.shared.auth import get_gcp_identity_token

        assert get_gcp_identity_token(TEST_AUDIENCE) is None


def test_auth_bypass_disabled_in_tests(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AUTH_BYPASS", "true")
    monkeypatch.setenv("LOCAL_MODE", "true")
    monkeypatch.delenv("AUTH_BYPASS_IN_TESTS", raising=False)

    from local_pulse.shared.auth import get_auth_bypass_user

    assert get_auth_bypass_user() is None


@pytest.mark.asyncio
async def test_get_current_user_requires_authorization_header() -> None:
    from local_pulse.shared.auth import get_current_user

    with pytest.raises(HTTPException) as exc_info:
        await get_current_user(None)

    assert exc_info.value.status_code == HTTP_UNAUTHORIZED
    assert exc_info.value.detail == "Missing Authorization header"


@pytest.mark.asyncio
async def test_get_current_user_rejects_invalid_format() -> None:
    from local_pulse.shared.auth import get_current_user

    with pytest.raises(HTTPException) as exc_info:
        await get_current_user(TEST_TOKEN)

    assert exc_info.value.status_code == HTTP_UNAUTHORIZED
    assert "Invalid Authorization header format" in exc_info.value.detail


def test_extract_bearer_token_accepts_case_insensitive_scheme() -> None:
    from local_pulse.shared.auth import extract_bearer_token

    token = extract_bearer_token("bearer test-token", allow_case_insensitive_scheme=True)

    assert token == "test-token"


def test_extract_bearer_token_requires_nonempty_token_when_requested() -> None:
    from local_pulse.shared.auth import extract_bearer_token

    with pytest.raises(HTTPException) as exc_info:
        extract_bearer_token("Bearer ", require_token=True)

    assert exc_info.value.status_code == HTTP_UNAUTHORIZED
    assert "Invalid Authorization header format" in str(exc_info.value.detail)


def test_require_email_claim_normalizes_email() -> None:
    from local_pulse.shared.auth import require_email_claim

    assert require_email_claim("  User@Example.com ") == TEST_EMAIL


def test_require_email_claim_rejects_missing_email() -> None:
    from local_pulse.shared.auth import require_email_claim

    with pytest.raises(HTTPException) as exc_info:
        require_email_claim(None)

    assert exc_info.value.status_code == HTTP_UNAUTHORIZED
    assert "Token missing email claim" in str(exc_info.value.detail)


@pytest.mark.asyncio
async def test_get_current_user_returns_user_dict() -> None:
    mock_user = SimpleNamespace(id=TEST_USER_ID, email=TEST_EMAIL, user_metadata=None)
    mock_response = MagicMock(user=mock_user)
    mock_client = MagicMock()
    mock_client.auth.get_user.return_value = mock_response

    with patch("local_pulse.shared.supabase_client.get_supabase_client", return_value=mock_client):
        from local_pulse.shared.auth import get_current_user

        result = await get_current_user(f"{AUTH_HEADER_PREFIX}{TEST_TOKEN}")

    assert result["id"] == TEST_USER_ID
    assert result["email"] == TEST_EMAIL
    assert result["user_metadata"] == {}


@pytest.mark.asyncio
async def test_get_current_user_rejects_missing_supabase_user() -> None:
    mock_response = MagicMock(user=None)
    mock_client = MagicMock()
    mock_client.auth.get_user.return_value = mock_response

    with patch("local_pulse.shared.supabase_client.get_supabase_client", return_value=mock_client):
        from local_pulse.shared.auth import get_current_user

        with pytest.raises(HTTPException) as exc_info:
            await get_current_user(f"{AUTH_HEADER_PREFIX}{TEST_TOKEN}")

    assert exc_info.value.status_code == HTTP_UNAUTHORIZED
    assert exc_info.value.detail == "Invalid or expired token"


@pytest.mark.asyncio
async def test_get_current_user_handles_supabase_errors() -> None:
    mock_client = MagicMock()
    mock_client.auth.get_user.side_effect = RuntimeError("boom")

    with patch("local_pulse.shared.supabase_client.get_supabase_client", return_value=mock_client):
        from local_pulse.shared.auth import get_current_user

        with pytest.raises(HTTPException) as exc_info:
            await get_current_user(f"{AUTH_HEADER_PREFIX}{TEST_TOKEN}")

    assert exc_info.value.status_code == HTTP_UNAUTHORIZED
    assert exc_info.value.detail == "Authentication failed"


@pytest.mark.asyncio
async def test_get_current_user_returns_bypass_user_when_active() -> None:
    bypass_user = {"id": "bypass-id", "email": "bypass@example.com", "user_metadata": {"auth_bypass": True}}

    with (
        patch("local_pulse.shared.auth.get_auth_bypass_user", return_value=bypass_user),
        patch("local_pulse.shared.supabase_client.get_supabase_client") as get_client,
    ):
        from local_pulse.shared.auth import get_current_user

        result = await get_current_user(None)

    assert result == bypass_user
    get_client.assert_not_called()


@pytest.mark.asyncio
async def test_get_optional_user_returns_none_on_http_exception() -> None:
    with patch(
        "local_pulse.shared.auth._resolve_user_from_supabase_token",
        side_effect=HTTPException(status_code=401),
    ):
        from local_pulse.shared.auth import get_optional_user

        result = await get_optional_user(f"{AUTH_HEADER_PREFIX}{TEST_TOKEN}")

    assert result is None


@pytest.mark.asyncio
async def test_get_optional_user_returns_none_without_header() -> None:
    from local_pulse.shared.auth import get_optional_user

    result = await get_optional_user(None)

    assert result is None


@pytest.mark.asyncio
async def test_get_optional_user_returns_none_on_invalid_header() -> None:
    from local_pulse.shared.auth import get_optional_user

    result = await get_optional_user(TEST_TOKEN)

    assert result is None


@pytest.mark.asyncio
async def test_get_optional_user_returns_user() -> None:
    expected = {"id": TEST_USER_ID, "email": TEST_EMAIL, "user_metadata": {}}

    with patch("local_pulse.shared.auth._resolve_user_from_supabase_token", return_value=expected):
        from local_pulse.shared.auth import get_optional_user

        result = await get_optional_user(f"{AUTH_HEADER_PREFIX}{TEST_TOKEN}")

    assert result == expected
