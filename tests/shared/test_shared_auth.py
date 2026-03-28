"""Tests for local_pulse.shared.auth utilities."""

from unittest.mock import AsyncMock, patch

import pytest
from fastapi import HTTPException

from local_pulse.shared.auth_provider import AuthTokenClaims
from tests.constants import HTTP_UNAUTHORIZED

AUTH_HEADER_PREFIX = "Bearer "
TEST_TOKEN = "test-token"
TEST_USER_ID = "user-123"
TEST_EMAIL = "user@example.com"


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


def _mock_claims(
    user_id: str = TEST_USER_ID,
    email: str | None = TEST_EMAIL,
    session_id: str | None = None,
) -> AuthTokenClaims:
    return AuthTokenClaims(user_id=user_id, email=email, session_id=session_id)


@pytest.mark.asyncio
async def test_get_current_user_returns_user_dict() -> None:
    user_dict = {"id": TEST_USER_ID, "email": TEST_EMAIL}

    with patch(
        "local_pulse.shared.auth._resolve_user_from_token",
        new_callable=AsyncMock,
        return_value=user_dict,
    ):
        from local_pulse.shared.auth import get_current_user

        result = await get_current_user(f"{AUTH_HEADER_PREFIX}{TEST_TOKEN}")

    assert result["id"] == TEST_USER_ID
    assert result["email"] == TEST_EMAIL


@pytest.mark.asyncio
async def test_get_current_user_rejects_verification_failure() -> None:
    with patch(
        "local_pulse.shared.auth._verify_token",
        new_callable=AsyncMock,
        side_effect=ValueError("Token verification failed"),
    ):
        from local_pulse.shared.auth import get_current_user

        with pytest.raises(HTTPException) as exc_info:
            await get_current_user(f"{AUTH_HEADER_PREFIX}{TEST_TOKEN}")

    assert exc_info.value.status_code == HTTP_UNAUTHORIZED
    assert exc_info.value.detail == "Authentication failed"


@pytest.mark.asyncio
async def test_get_current_user_handles_infrastructure_errors() -> None:
    with patch(
        "local_pulse.shared.auth._verify_token",
        new_callable=AsyncMock,
        side_effect=RuntimeError("connection error"),
    ):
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
        patch(
            "local_pulse.shared.auth._verify_token",
            new_callable=AsyncMock,
        ) as mock_verify,
    ):
        from local_pulse.shared.auth import get_current_user

        result = await get_current_user(None)

    assert result == bypass_user
    mock_verify.assert_not_called()


@pytest.mark.asyncio
async def test_get_optional_user_returns_none_on_http_exception() -> None:
    with patch(
        "local_pulse.shared.auth._resolve_user_from_token",
        new_callable=AsyncMock,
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
    expected = {"id": TEST_USER_ID, "email": TEST_EMAIL}

    with patch(
        "local_pulse.shared.auth._resolve_user_from_token",
        new_callable=AsyncMock,
        return_value=expected,
    ):
        from local_pulse.shared.auth import get_optional_user

        result = await get_optional_user(f"{AUTH_HEADER_PREFIX}{TEST_TOKEN}")

    assert result == expected


@pytest.mark.asyncio
async def test_authenticate_user_email_uses_verified_email() -> None:
    with patch(
        "local_pulse.shared.auth._verify_token",
        new_callable=AsyncMock,
        return_value=_mock_claims(email=" User@Example.com "),
    ):
        from local_pulse.shared.auth import authenticate_user_email

        result = await authenticate_user_email(f"{AUTH_HEADER_PREFIX}{TEST_TOKEN}.jwt.value")

    assert result == TEST_EMAIL


@pytest.mark.asyncio
async def test_authenticate_user_email_maps_verification_errors_to_sign_in_prompt() -> None:
    with patch(
        "local_pulse.shared.auth._verify_token",
        new_callable=AsyncMock,
        side_effect=RuntimeError("jwks unavailable"),
    ):
        from local_pulse.shared.auth import authenticate_user_email

        with pytest.raises(HTTPException) as exc_info:
            await authenticate_user_email(f"{AUTH_HEADER_PREFIX}{TEST_TOKEN}.jwt.value")

    assert exc_info.value.status_code == HTTP_UNAUTHORIZED
    assert exc_info.value.detail == "Invalid or expired token. Please sign in again."


@pytest.mark.asyncio
async def test_resolve_user_from_access_token_attaches_internal_user_id() -> None:
    with (
        patch(
            "local_pulse.shared.auth._verify_token",
            new_callable=AsyncMock,
            return_value=_mock_claims(user_id="provider-user-123"),
        ),
        patch(
            "local_pulse.shared.auth._get_auth_db_pool",
            new_callable=AsyncMock,
            return_value=object(),
        ),
        patch(
            "local_pulse.shared.auth._resolve_internal_user_id",
            new_callable=AsyncMock,
            return_value="550e8400-e29b-41d4-a716-446655440000",
        ) as mock_resolve,
    ):
        from local_pulse.shared.auth import resolve_user_from_access_token

        result = await resolve_user_from_access_token(f"{TEST_TOKEN}.jwt.value")

    assert result["id"] == "550e8400-e29b-41d4-a716-446655440000"
    assert result["email"] == TEST_EMAIL
    mock_resolve.assert_awaited_once()


@pytest.mark.asyncio
async def test_resolve_user_from_access_token_uses_fallback_email() -> None:
    pool = object()
    with (
        patch(
            "local_pulse.shared.auth._verify_token",
            new_callable=AsyncMock,
            return_value=_mock_claims(user_id="provider-user-123", email=""),
        ),
        patch(
            "local_pulse.shared.auth._get_auth_db_pool",
            new_callable=AsyncMock,
            return_value=pool,
        ),
        patch(
            "local_pulse.shared.auth._resolve_internal_user_id",
            new_callable=AsyncMock,
            return_value="550e8400-e29b-41d4-a716-446655440000",
        ) as mock_resolve,
    ):
        from local_pulse.shared.auth import resolve_user_from_access_token

        result = await resolve_user_from_access_token(
            f"{TEST_TOKEN}.jwt.value",
            fallback_email="User@Example.com",
        )

    assert result["id"] == "550e8400-e29b-41d4-a716-446655440000"
    assert result["email"] == TEST_EMAIL
    mock_resolve.assert_awaited_once_with(
        pool,
        "provider-user-123",
        TEST_EMAIL,
    )


@pytest.mark.asyncio
async def test_resolve_user_from_access_token_uses_mapped_email_when_claim_missing() -> None:
    pool = object()

    with (
        patch(
            "local_pulse.shared.auth._verify_token",
            new_callable=AsyncMock,
            return_value=_mock_claims(user_id="provider-user-123", email=""),
        ),
        patch(
            "local_pulse.shared.auth._get_auth_db_pool",
            new_callable=AsyncMock,
            return_value=pool,
        ),
        patch(
            "local_pulse.shared.auth._get_identity_map_entry",
            new_callable=AsyncMock,
            return_value={
                "legacy_user_id": "550e8400-e29b-41d4-a716-446655440000",
                "email": TEST_EMAIL,
            },
        ) as mock_get_identity_map_entry,
    ):
        from local_pulse.shared.auth import resolve_user_from_access_token

        result = await resolve_user_from_access_token(f"{TEST_TOKEN}.jwt.value")

    assert result["id"] == "550e8400-e29b-41d4-a716-446655440000"
    assert result["email"] == TEST_EMAIL
    mock_get_identity_map_entry.assert_awaited_once_with(pool, "provider-user-123")
