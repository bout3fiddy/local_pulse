"""
Tests for Ingestion Service Authentication and Authorization

Purpose:
    Tests for apps/ingestion/api/auth.py covering:
    - authenticate_token: JWT token verification via Supabase
    - authorize_upload: Upload authorization (now allows any authenticated user)

@summary: Authentication and authorization tests for ingestion service
"""

from unittest.mock import Mock, patch

import pytest
from fastapi import HTTPException

from local_pulse.shared.error_messages import AuthErrorMessages

# =============================================================================
# authenticate_token Tests (Item 7)
# =============================================================================


@pytest.mark.asyncio
async def test_authenticate_token_valid() -> None:
    """Valid token returns normalized email (lowercase, stripped)."""
    mock_user = Mock()
    mock_user.email = "  Test@Example.com  "
    mock_response = Mock()
    mock_response.user = mock_user

    mock_client = Mock()
    mock_client.auth.get_user.return_value = mock_response

    with patch("local_pulse.shared.supabase_client.get_supabase_client", return_value=mock_client):
        from local_pulse.ingestion.api.auth import authenticate_token

        # Supabase access tokens are JWTs (3 dot-separated segments). Our auth layer
        # fast-fails malformed tokens before calling Supabase.
        result = await authenticate_token("Bearer header.payload.sig")

        assert result == "test@example.com"
        mock_client.auth.get_user.assert_called_once_with("header.payload.sig")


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
    """Non-JWT bearer tokens (not 3 segments) are rejected without calling Supabase."""
    with patch("local_pulse.shared.supabase_client.get_supabase_client") as get_supabase_client:
        from local_pulse.ingestion.api.auth import authenticate_token

        with pytest.raises(HTTPException) as exc_info:
            await authenticate_token("Bearer not-a-jwt")

        assert exc_info.value.status_code == 401
        assert exc_info.value.detail == AuthErrorMessages.INVALID_OR_EXPIRED_TOKEN
        get_supabase_client.assert_not_called()


@pytest.mark.asyncio
async def test_authenticate_token_expired() -> None:
    """Expired/invalid token (no user returned) raises 401."""
    mock_response = Mock()
    mock_response.user = None

    mock_client = Mock()
    mock_client.auth.get_user.return_value = mock_response

    with patch("local_pulse.shared.supabase_client.get_supabase_client", return_value=mock_client):
        from local_pulse.ingestion.api.auth import authenticate_token

        with pytest.raises(HTTPException) as exc_info:
            await authenticate_token("Bearer expired.payload.sig")

        assert exc_info.value.status_code == 401
        assert exc_info.value.detail == AuthErrorMessages.INVALID_OR_EXPIRED_TOKEN


@pytest.mark.asyncio
async def test_authenticate_token_no_email() -> None:
    """Token with no email claim raises 401."""
    mock_user = Mock()
    mock_user.email = None
    mock_response = Mock()
    mock_response.user = mock_user

    mock_client = Mock()
    mock_client.auth.get_user.return_value = mock_response

    with patch("local_pulse.shared.supabase_client.get_supabase_client", return_value=mock_client):
        from local_pulse.ingestion.api.auth import authenticate_token

        with pytest.raises(HTTPException) as exc_info:
            await authenticate_token("Bearer noemail.payload.sig")

        assert exc_info.value.status_code == 401
        assert exc_info.value.detail == AuthErrorMessages.TOKEN_MISSING_EMAIL


@pytest.mark.asyncio
async def test_authenticate_token_empty_email() -> None:
    """Token with empty email raises 401."""
    mock_user = Mock()
    mock_user.email = ""
    mock_response = Mock()
    mock_response.user = mock_user

    mock_client = Mock()
    mock_client.auth.get_user.return_value = mock_response

    with patch("local_pulse.shared.supabase_client.get_supabase_client", return_value=mock_client):
        from local_pulse.ingestion.api.auth import authenticate_token

        with pytest.raises(HTTPException) as exc_info:
            await authenticate_token("Bearer emptyemail.payload.sig")

        assert exc_info.value.status_code == 401
        assert exc_info.value.detail == AuthErrorMessages.TOKEN_MISSING_EMAIL


@pytest.mark.asyncio
async def test_authenticate_token_supabase_error() -> None:
    """Supabase client error raises 401."""
    mock_client = Mock()
    mock_client.auth.get_user.side_effect = Exception("Supabase connection failed")

    with patch("local_pulse.shared.supabase_client.get_supabase_client", return_value=mock_client):
        from local_pulse.ingestion.api.auth import authenticate_token

        with pytest.raises(HTTPException) as exc_info:
            await authenticate_token("Bearer valid.payload.sig")

        assert exc_info.value.status_code == 401
        assert exc_info.value.detail == AuthErrorMessages.TOKEN_EXPIRED_SIGN_IN


@pytest.mark.asyncio
async def test_authenticate_token_bearer_case_insensitive() -> None:
    """'Bearer' prefix check is case-insensitive."""
    mock_user = Mock()
    mock_user.email = "user@example.com"
    mock_response = Mock()
    mock_response.user = mock_user

    mock_client = Mock()
    mock_client.auth.get_user.return_value = mock_response

    with patch("local_pulse.shared.supabase_client.get_supabase_client", return_value=mock_client):
        from local_pulse.ingestion.api.auth import authenticate_token

        # Test with lowercase 'bearer'
        result = await authenticate_token("bearer valid.payload.sig")
        assert result == "user@example.com"


# =============================================================================
# authorize_upload Tests (Item 8)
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
    mock_response = Mock()
    mock_response.user = None

    mock_client = Mock()
    mock_client.auth.get_user.return_value = mock_response

    with patch("local_pulse.shared.supabase_client.get_supabase_client", return_value=mock_client):
        from local_pulse.shared.auth import get_current_user

        with pytest.raises(HTTPException) as exc_info:
            await get_current_user("Bearer invalid-token")

    assert exc_info.value.status_code == 401
    assert "Invalid or expired token" in str(exc_info.value.detail)


@pytest.mark.asyncio
async def test_get_optional_user_returns_none_on_missing_token() -> None:
    from local_pulse.shared.auth import get_optional_user

    result = await get_optional_user(None)

    assert result is None
