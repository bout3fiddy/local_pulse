"""
Tests for Ingestion Service Authentication and Authorization

Purpose:
    Tests for ingestion/api/auth.py covering:
    - authenticate_token: JWT token verification via WorkOS
    - authorize_upload: Upload authorization (now allows any authenticated user)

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
    user_dict = {
        "id": "user-id",
        "email": "  Test@Example.com  ",
        "user_metadata": {},
    }

    with patch(
        "local_pulse.ingestion.api.auth.verify_workos_token",
        new_callable=AsyncMock,
        return_value=user_dict,
    ):
        from local_pulse.ingestion.api.auth import authenticate_token

        # WorkOS access tokens are JWTs (3 dot-separated segments). Our auth layer
        # fast-fails malformed tokens before calling WorkOS.
        result = await authenticate_token("Bearer header.payload.sig")

        assert result == "test@example.com"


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
        "local_pulse.ingestion.api.auth.verify_workos_token",
        new_callable=AsyncMock,
    ) as mock_verify:
        from local_pulse.ingestion.api.auth import authenticate_token

        with pytest.raises(HTTPException) as exc_info:
            await authenticate_token("Bearer not-a-jwt")

        assert exc_info.value.status_code == 401
        assert exc_info.value.detail == AuthErrorMessages.INVALID_OR_EXPIRED_TOKEN
        mock_verify.assert_not_called()


@pytest.mark.asyncio
async def test_authenticate_token_no_email() -> None:
    """Token with no email claim raises 401."""
    user_dict = {"id": "user-id", "email": None, "user_metadata": {}}

    with patch(
        "local_pulse.ingestion.api.auth.verify_workos_token",
        new_callable=AsyncMock,
        return_value=user_dict,
    ):
        from local_pulse.ingestion.api.auth import authenticate_token

        with pytest.raises(HTTPException) as exc_info:
            await authenticate_token("Bearer noemail.payload.sig")

        assert exc_info.value.status_code == 401
        assert exc_info.value.detail == AuthErrorMessages.TOKEN_MISSING_EMAIL


@pytest.mark.asyncio
async def test_authenticate_token_empty_email() -> None:
    """Token with empty email raises 401."""
    user_dict = {"id": "user-id", "email": "", "user_metadata": {}}

    with patch(
        "local_pulse.ingestion.api.auth.verify_workos_token",
        new_callable=AsyncMock,
        return_value=user_dict,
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
        "local_pulse.ingestion.api.auth.verify_workos_token",
        new_callable=AsyncMock,
        side_effect=Exception("connection failed"),
    ):
        from local_pulse.ingestion.api.auth import authenticate_token

        with pytest.raises(HTTPException) as exc_info:
            await authenticate_token("Bearer valid.payload.sig")

        assert exc_info.value.status_code == 401
        assert exc_info.value.detail == AuthErrorMessages.TOKEN_EXPIRED_SIGN_IN


@pytest.mark.asyncio
async def test_authenticate_token_bearer_case_insensitive() -> None:
    """'Bearer' prefix check is case-insensitive."""
    user_dict = {"id": "user-id", "email": "user@example.com", "user_metadata": {}}

    with patch(
        "local_pulse.ingestion.api.auth.verify_workos_token",
        new_callable=AsyncMock,
        return_value=user_dict,
    ):
        from local_pulse.ingestion.api.auth import authenticate_token

        result = await authenticate_token("bearer valid.payload.sig")
        assert result == "user@example.com"


# =============================================================================
# authorize_upload Tests
# =============================================================================


def test_authorize_upload_allows_any_email() -> None:
    """Any authenticated email passes authorization (no exception)."""
    from local_pulse.ingestion.api.auth import authorize_upload

    authorize_upload("allowed@example.com")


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
