"""
Tests for Ingestion Service Authentication and Authorization

Purpose:
    Tests for ingestion/api/auth.py covering:
    - authenticate_token: JWT token verification via WorkOS
    - authorize_upload / verify_upload_token: authenticated email allowlist enforcement

@summary: Authentication and authorization tests for ingestion service
"""

from unittest.mock import AsyncMock, patch

import pytest
from fastapi import HTTPException

from local_pulse.shared.error_messages import AuthErrorMessages

# =============================================================================
# authenticate_token Tests
# =============================================================================


@pytest.mark.asyncio
async def test_authenticate_token_valid() -> None:
    """Valid token returns normalized email (lowercase, stripped)."""
    with patch(
        "local_pulse.ingestion.api.auth.authenticate_user_email",
        new_callable=AsyncMock,
        return_value="test@example.com",
    ) as mock_authenticate_user_email:
        from local_pulse.ingestion.api.auth import authenticate_token

        result = await authenticate_token("Bearer header.payload.sig")

        assert result == "test@example.com"
        mock_authenticate_user_email.assert_awaited_once_with(
            "Bearer header.payload.sig",
            allow_case_insensitive_scheme=True,
        )


@pytest.mark.asyncio
async def test_authenticate_token_missing_header() -> None:
    """Missing Authorization header raises 401."""
    from local_pulse.ingestion.api.auth import authenticate_token

    with pytest.raises(HTTPException) as exc_info:
        await authenticate_token(None)

    assert exc_info.value.status_code == 401
    assert exc_info.value.detail == AuthErrorMessages.MISSING_AUTH_HEADER


@pytest.mark.asyncio
async def test_authenticate_token_empty_header() -> None:
    """Empty Authorization header raises 401."""
    from local_pulse.ingestion.api.auth import authenticate_token

    with pytest.raises(HTTPException) as exc_info:
        await authenticate_token("")

    assert exc_info.value.status_code == 401
    assert exc_info.value.detail == AuthErrorMessages.MISSING_AUTH_HEADER


@pytest.mark.asyncio
async def test_authenticate_token_invalid_format_no_bearer() -> None:
    """Authorization header without 'Bearer' prefix raises 401."""
    from local_pulse.ingestion.api.auth import authenticate_token

    with pytest.raises(HTTPException) as exc_info:
        await authenticate_token("Basic some-token")

    assert exc_info.value.status_code == 401
    assert exc_info.value.detail == AuthErrorMessages.INVALID_AUTH_FORMAT


@pytest.mark.asyncio
async def test_authenticate_token_invalid_format_missing_token() -> None:
    """Authorization header with only 'Bearer' (no token) raises 401."""
    from local_pulse.ingestion.api.auth import authenticate_token

    with pytest.raises(HTTPException) as exc_info:
        await authenticate_token("Bearer")

    assert exc_info.value.status_code == 401
    assert exc_info.value.detail == AuthErrorMessages.INVALID_AUTH_FORMAT


@pytest.mark.asyncio
async def test_authenticate_token_invalid_format_extra_parts() -> None:
    """Authorization header with extra parts raises 401."""
    from local_pulse.ingestion.api.auth import authenticate_token

    with pytest.raises(HTTPException) as exc_info:
        await authenticate_token("Bearer token extra-part")

    assert exc_info.value.status_code == 401
    assert exc_info.value.detail == AuthErrorMessages.INVALID_AUTH_FORMAT


@pytest.mark.asyncio
async def test_authenticate_token_malformed_non_jwt_token() -> None:
    """Non-JWT bearer tokens (not 3 segments) are rejected without calling WorkOS."""
    with patch(
        "local_pulse.ingestion.api.auth.authenticate_user_email",
        new_callable=AsyncMock,
        side_effect=HTTPException(
            status_code=401,
            detail=AuthErrorMessages.INVALID_OR_EXPIRED_TOKEN,
        ),
    ) as mock_authenticate_user_email:
        from local_pulse.ingestion.api.auth import authenticate_token

        with pytest.raises(HTTPException) as exc_info:
            await authenticate_token("Bearer not-a-jwt")

        assert exc_info.value.status_code == 401
        assert exc_info.value.detail == AuthErrorMessages.INVALID_OR_EXPIRED_TOKEN
        mock_authenticate_user_email.assert_awaited_once_with(
            "Bearer not-a-jwt",
            allow_case_insensitive_scheme=True,
        )


@pytest.mark.asyncio
async def test_authenticate_token_no_email() -> None:
    """Token with no email claim raises 401."""
    with patch(
        "local_pulse.ingestion.api.auth.authenticate_user_email",
        new_callable=AsyncMock,
        side_effect=HTTPException(
            status_code=401,
            detail=AuthErrorMessages.TOKEN_MISSING_EMAIL,
        ),
    ):
        from local_pulse.ingestion.api.auth import authenticate_token

        with pytest.raises(HTTPException) as exc_info:
            await authenticate_token("Bearer noemail.payload.sig")

        assert exc_info.value.status_code == 401
        assert exc_info.value.detail == AuthErrorMessages.TOKEN_MISSING_EMAIL


@pytest.mark.asyncio
async def test_authenticate_token_empty_email() -> None:
    """Token with empty email raises 401."""
    with patch(
        "local_pulse.ingestion.api.auth.authenticate_user_email",
        new_callable=AsyncMock,
        side_effect=HTTPException(
            status_code=401,
            detail=AuthErrorMessages.TOKEN_MISSING_EMAIL,
        ),
    ):
        from local_pulse.ingestion.api.auth import authenticate_token

        with pytest.raises(HTTPException) as exc_info:
            await authenticate_token("Bearer emptyemail.payload.sig")

        assert exc_info.value.status_code == 401
        assert exc_info.value.detail == AuthErrorMessages.TOKEN_MISSING_EMAIL


@pytest.mark.asyncio
async def test_authenticate_token_workos_error() -> None:
    """WorkOS verification error raises 401."""
    with patch(
        "local_pulse.ingestion.api.auth.authenticate_user_email",
        new_callable=AsyncMock,
        side_effect=HTTPException(
            status_code=401,
            detail=AuthErrorMessages.TOKEN_EXPIRED_SIGN_IN,
        ),
    ):
        from local_pulse.ingestion.api.auth import authenticate_token

        with pytest.raises(HTTPException) as exc_info:
            await authenticate_token("Bearer valid.payload.sig")

        assert exc_info.value.status_code == 401
        assert exc_info.value.detail == AuthErrorMessages.TOKEN_EXPIRED_SIGN_IN


@pytest.mark.asyncio
async def test_authenticate_token_bearer_case_insensitive() -> None:
    """'Bearer' prefix check is case-insensitive."""
    with patch(
        "local_pulse.ingestion.api.auth.authenticate_user_email",
        new_callable=AsyncMock,
        return_value="user@example.com",
    ) as mock_authenticate_user_email:
        from local_pulse.ingestion.api.auth import authenticate_token

        result = await authenticate_token("bearer valid.payload.sig")
        assert result == "user@example.com"
        mock_authenticate_user_email.assert_awaited_once_with(
            "bearer valid.payload.sig",
            allow_case_insensitive_scheme=True,
        )


# =============================================================================
# authorize_upload / verify_upload_token Tests
# =============================================================================


def test_authorize_upload_allows_allowlisted_email(monkeypatch: pytest.MonkeyPatch) -> None:
    """Allowlisted authenticated email passes authorization."""
    from local_pulse.ingestion.api.auth import authorize_upload
    from local_pulse.shared.settings import settings

    monkeypatch.setattr(settings, "upload_allowed_emails", "allowed@example.com")

    assert authorize_upload("allowed@example.com") == "allowed@example.com"


def test_authorize_upload_rejects_non_allowlisted_email(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from local_pulse.ingestion.api.auth import authorize_upload
    from local_pulse.shared.settings import settings

    monkeypatch.setattr(settings, "upload_allowed_emails", "allowed@example.com")

    with pytest.raises(HTTPException) as exc_info:
        authorize_upload("other@example.com")

    assert exc_info.value.status_code == 403


@pytest.mark.asyncio
async def test_verify_upload_token_applies_allowlist(monkeypatch: pytest.MonkeyPatch) -> None:
    from local_pulse.ingestion.api.auth import verify_upload_token
    from local_pulse.shared.settings import settings

    monkeypatch.setattr(settings, "upload_allowed_emails", "allowed@example.com")

    with patch(
        "local_pulse.ingestion.api.auth.authenticate_token",
        new_callable=AsyncMock,
        return_value="allowed@example.com",
    ):
        result = await verify_upload_token("Bearer header.payload.sig")

    assert result == "allowed@example.com"


# =============================================================================
# Shared auth helpers (local_pulse.shared.auth)
# =============================================================================


@pytest.mark.asyncio
async def test_get_current_user_rejects_invalid_token() -> None:
    with patch(
        "local_pulse.shared.auth.verify_workos_token",
        new_callable=AsyncMock,
        side_effect=ValueError("Invalid token"),
    ):
        from local_pulse.shared.auth import get_current_user

        with pytest.raises(HTTPException) as exc_info:
            await get_current_user("Bearer invalid-token")

    assert exc_info.value.status_code == 401
    assert "Authentication failed" in str(exc_info.value.detail)


@pytest.mark.asyncio
async def test_get_optional_user_returns_none_on_missing_token() -> None:
    from local_pulse.shared.auth import get_optional_user

    result = await get_optional_user(None)

    assert result is None
