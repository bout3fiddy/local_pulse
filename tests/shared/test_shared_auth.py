"""Tests for local_pulse.shared.auth utilities."""


from unittest.mock import AsyncMock, patch

import pytest
from fastapi import HTTPException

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


@pytest.mark.asyncio
async def test_get_current_user_returns_user_dict() -> None:
    user_dict = {"id": TEST_USER_ID, "email": TEST_EMAIL, "user_metadata": {}}

    with patch(
        "local_pulse.shared.auth.verify_workos_token",
        new_callable=AsyncMock,
        return_value=user_dict,
    ):
        from local_pulse.shared.auth import get_current_user

        result = await get_current_user(f"{AUTH_HEADER_PREFIX}{TEST_TOKEN}")

    assert result["id"] == TEST_USER_ID
    assert result["email"] == TEST_EMAIL
    assert result["user_metadata"] == {}


@pytest.mark.asyncio
async def test_get_current_user_rejects_verification_failure() -> None:
    with patch(
        "local_pulse.shared.auth.verify_workos_token",
        new_callable=AsyncMock,
        side_effect=ValueError("Token verification failed"),
    ):
        from local_pulse.shared.auth import get_current_user

        with pytest.raises(HTTPException) as exc_info:
            await get_current_user(f"{AUTH_HEADER_PREFIX}{TEST_TOKEN}")

    assert exc_info.value.status_code == HTTP_UNAUTHORIZED
    assert exc_info.value.detail == "Authentication failed"


@pytest.mark.asyncio
async def test_get_current_user_handles_workos_errors() -> None:
    with patch(
        "local_pulse.shared.auth.verify_workos_token",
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
            "local_pulse.shared.auth.verify_workos_token",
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
    expected = {"id": TEST_USER_ID, "email": TEST_EMAIL, "user_metadata": {}}

    with patch(
        "local_pulse.shared.auth._resolve_user_from_token",
        new_callable=AsyncMock,
        return_value=expected,
    ):
        from local_pulse.shared.auth import get_optional_user

        result = await get_optional_user(f"{AUTH_HEADER_PREFIX}{TEST_TOKEN}")

    assert result == expected


@pytest.mark.asyncio
async def test_authenticate_user_email_uses_verified_email_without_db_resolution() -> None:
    with (
        patch(
            "local_pulse.shared.auth.verify_workos_token",
            new_callable=AsyncMock,
            return_value={"email": " User@Example.com "},
        ),
        patch(
            "local_pulse.shared.auth.resolve_user_from_access_token",
            new_callable=AsyncMock,
            side_effect=RuntimeError("should not be called"),
        ) as mock_resolve_user,
    ):
        from local_pulse.shared.auth import authenticate_user_email

        result = await authenticate_user_email(f"{AUTH_HEADER_PREFIX}{TEST_TOKEN}.jwt.value")

    assert result == TEST_EMAIL
    mock_resolve_user.assert_not_awaited()


@pytest.mark.asyncio
async def test_authenticate_user_email_maps_verification_errors_to_sign_in_prompt() -> None:
    with patch(
        "local_pulse.shared.auth.verify_workos_token",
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
    verified_user = {
        "id": "workos-user-123",
        "workos_user_id": "workos-user-123",
        "email": "User@Example.com",
        "user_metadata": {},
    }

    with (
        patch(
            "local_pulse.shared.auth.verify_workos_token",
            new_callable=AsyncMock,
            return_value=verified_user,
        ),
        patch(
            "local_pulse.shared.auth._get_auth_db_pool",
            new_callable=AsyncMock,
            return_value=object(),
        ),
        patch(
            "local_pulse.shared.auth.resolve_internal_user_id",
            new_callable=AsyncMock,
            return_value="550e8400-e29b-41d4-a716-446655440000",
        ) as mock_resolve_internal_user_id,
    ):
        from local_pulse.shared.auth import resolve_user_from_access_token

        result = await resolve_user_from_access_token(f"{TEST_TOKEN}.jwt.value")

    assert result["id"] == "550e8400-e29b-41d4-a716-446655440000"
    assert result["email"] == TEST_EMAIL
    assert result["workos_user_id"] == "workos-user-123"
    mock_resolve_internal_user_id.assert_awaited_once()


@pytest.mark.asyncio
async def test_resolve_user_from_access_token_uses_fallback_email() -> None:
    verified_user = {
        "id": "workos-user-123",
        "workos_user_id": "workos-user-123",
        "email": "",
        "user_metadata": {},
    }

    pool = object()
    with (
        patch(
            "local_pulse.shared.auth.verify_workos_token",
            new_callable=AsyncMock,
            return_value=verified_user,
        ),
        patch(
            "local_pulse.shared.auth._get_auth_db_pool",
            new_callable=AsyncMock,
            return_value=pool,
        ),
        patch(
            "local_pulse.shared.auth.resolve_internal_user_id",
            new_callable=AsyncMock,
            return_value="550e8400-e29b-41d4-a716-446655440000",
        ) as mock_resolve_internal_user_id,
    ):
        from local_pulse.shared.auth import resolve_user_from_access_token

        result = await resolve_user_from_access_token(
            f"{TEST_TOKEN}.jwt.value",
            fallback_email="User@Example.com",
        )

    assert result["id"] == "550e8400-e29b-41d4-a716-446655440000"
    assert result["email"] == TEST_EMAIL
    mock_resolve_internal_user_id.assert_awaited_once_with(
        pool,
        "workos-user-123",
        TEST_EMAIL,
    )


@pytest.mark.asyncio
async def test_resolve_user_from_access_token_uses_mapped_email_when_claim_missing() -> None:
    verified_user = {
        "id": "workos-user-123",
        "workos_user_id": "workos-user-123",
        "email": "",
        "user_metadata": {},
    }
    pool = object()

    with (
        patch(
            "local_pulse.shared.auth.verify_workos_token",
            new_callable=AsyncMock,
            return_value=verified_user,
        ),
        patch(
            "local_pulse.shared.auth._get_auth_db_pool",
            new_callable=AsyncMock,
            return_value=pool,
        ),
        patch(
            "local_pulse.shared.auth.get_identity_map_entry",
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
    mock_get_identity_map_entry.assert_awaited_once_with(pool, "workos-user-123")
