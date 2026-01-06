"""
Tests for Ingestion Service Authentication and Authorization

Purpose:
    Tests for apps/ingestion/api/auth.py covering:
    - authenticate_token: JWT token verification via Supabase
    - authorize_upload: Email whitelist authorization

@summary: Authentication and authorization tests for ingestion service
"""

from unittest.mock import MagicMock, Mock, patch

import pytest
from fastapi import HTTPException

from apps.shared.error_messages import AuthErrorMessages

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

    with patch("apps.shared.supabase_client.get_supabase_client", return_value=mock_client):
        from apps.ingestion.api.auth import authenticate_token

        result = await authenticate_token("Bearer valid-token-123")

        assert result == "test@example.com"
        mock_client.auth.get_user.assert_called_once_with("valid-token-123")


@pytest.mark.asyncio
async def test_authenticate_token_missing_header() -> None:
    """Missing Authorization header raises 401."""
    from apps.ingestion.api.auth import authenticate_token

    with pytest.raises(HTTPException) as exc_info:
        await authenticate_token(None)

    assert exc_info.value.status_code == 401
    assert exc_info.value.detail == AuthErrorMessages.MISSING_AUTH_HEADER


@pytest.mark.asyncio
async def test_authenticate_token_empty_header() -> None:
    """Empty Authorization header raises 401."""
    from apps.ingestion.api.auth import authenticate_token

    with pytest.raises(HTTPException) as exc_info:
        await authenticate_token("")

    assert exc_info.value.status_code == 401
    assert exc_info.value.detail == AuthErrorMessages.MISSING_AUTH_HEADER


@pytest.mark.asyncio
async def test_authenticate_token_invalid_format_no_bearer() -> None:
    """Authorization header without 'Bearer' prefix raises 401."""
    from apps.ingestion.api.auth import authenticate_token

    with pytest.raises(HTTPException) as exc_info:
        await authenticate_token("Basic some-token")

    assert exc_info.value.status_code == 401
    assert exc_info.value.detail == AuthErrorMessages.INVALID_AUTH_FORMAT


@pytest.mark.asyncio
async def test_authenticate_token_invalid_format_missing_token() -> None:
    """Authorization header with only 'Bearer' (no token) raises 401."""
    from apps.ingestion.api.auth import authenticate_token

    with pytest.raises(HTTPException) as exc_info:
        await authenticate_token("Bearer")

    assert exc_info.value.status_code == 401
    assert exc_info.value.detail == AuthErrorMessages.INVALID_AUTH_FORMAT


@pytest.mark.asyncio
async def test_authenticate_token_invalid_format_extra_parts() -> None:
    """Authorization header with extra parts raises 401."""
    from apps.ingestion.api.auth import authenticate_token

    with pytest.raises(HTTPException) as exc_info:
        await authenticate_token("Bearer token extra-part")

    assert exc_info.value.status_code == 401
    assert exc_info.value.detail == AuthErrorMessages.INVALID_AUTH_FORMAT


@pytest.mark.asyncio
async def test_authenticate_token_expired() -> None:
    """Expired/invalid token (no user returned) raises 401."""
    mock_response = Mock()
    mock_response.user = None

    mock_client = Mock()
    mock_client.auth.get_user.return_value = mock_response

    with patch("apps.shared.supabase_client.get_supabase_client", return_value=mock_client):
        from apps.ingestion.api.auth import authenticate_token

        with pytest.raises(HTTPException) as exc_info:
            await authenticate_token("Bearer expired-token")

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

    with patch("apps.shared.supabase_client.get_supabase_client", return_value=mock_client):
        from apps.ingestion.api.auth import authenticate_token

        with pytest.raises(HTTPException) as exc_info:
            await authenticate_token("Bearer token-without-email")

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

    with patch("apps.shared.supabase_client.get_supabase_client", return_value=mock_client):
        from apps.ingestion.api.auth import authenticate_token

        with pytest.raises(HTTPException) as exc_info:
            await authenticate_token("Bearer token-empty-email")

        assert exc_info.value.status_code == 401
        assert exc_info.value.detail == AuthErrorMessages.TOKEN_MISSING_EMAIL


@pytest.mark.asyncio
async def test_authenticate_token_supabase_error() -> None:
    """Supabase client error raises 401."""
    mock_client = Mock()
    mock_client.auth.get_user.side_effect = Exception("Supabase connection failed")

    with patch("apps.shared.supabase_client.get_supabase_client", return_value=mock_client):
        from apps.ingestion.api.auth import authenticate_token

        with pytest.raises(HTTPException) as exc_info:
            await authenticate_token("Bearer valid-token")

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

    with patch("apps.shared.supabase_client.get_supabase_client", return_value=mock_client):
        from apps.ingestion.api.auth import authenticate_token

        # Test with lowercase 'bearer'
        result = await authenticate_token("bearer valid-token")
        assert result == "user@example.com"


# =============================================================================
# authorize_upload Tests (Item 8)
# =============================================================================


def test_authorize_upload_allowed_email() -> None:
    """Whitelisted email passes authorization (no exception)."""
    from apps.ingestion.api.auth import authorize_upload
    from apps.ingestion.api.email_whitelist import EmailWhitelistService

    mock_service = MagicMock(spec=EmailWhitelistService)
    mock_service.get_allowed_emails.return_value = ["allowed@example.com"]

    # Should not raise any exception
    authorize_upload("allowed@example.com", whitelist_service=mock_service)


def test_authorize_upload_denied_email() -> None:
    """Non-whitelisted email raises 403."""
    from apps.ingestion.api.auth import authorize_upload
    from apps.ingestion.api.email_whitelist import EmailWhitelistService

    mock_service = MagicMock(spec=EmailWhitelistService)
    mock_service.get_allowed_emails.return_value = ["allowed@example.com"]

    with pytest.raises(HTTPException) as exc_info:
        authorize_upload("denied@example.com", whitelist_service=mock_service)

    assert exc_info.value.status_code == 403
    assert exc_info.value.detail == AuthErrorMessages.EMAIL_NOT_AUTHORIZED


def test_authorize_upload_empty_whitelist() -> None:
    """Empty whitelist raises 403 with configuration error message."""
    from apps.ingestion.api.auth import authorize_upload
    from apps.ingestion.api.email_whitelist import EmailWhitelistService

    mock_service = MagicMock(spec=EmailWhitelistService)
    mock_service.get_allowed_emails.return_value = []

    with pytest.raises(HTTPException) as exc_info:
        authorize_upload("any@example.com", whitelist_service=mock_service)

    assert exc_info.value.status_code == 403
    assert exc_info.value.detail == AuthErrorMessages.UPLOAD_NOT_CONFIGURED


def test_authorize_upload_local_mode_bypass() -> None:
    """LOCAL_MODE=true bypasses authorization check."""
    from apps.ingestion.api.auth import authorize_upload
    from apps.ingestion.api.email_whitelist import EmailWhitelistService

    mock_service = MagicMock(spec=EmailWhitelistService)
    # Even with empty whitelist, LOCAL_MODE should bypass
    mock_service.get_allowed_emails.return_value = []

    with patch.dict("os.environ", {"LOCAL_MODE": "true"}):
        # Should not raise any exception
        authorize_upload("any@example.com", whitelist_service=mock_service)
        # Service should not be called in LOCAL_MODE
        mock_service.get_allowed_emails.assert_not_called()


def test_authorize_upload_local_mode_false() -> None:
    """LOCAL_MODE=false does not bypass authorization."""
    from apps.ingestion.api.auth import authorize_upload
    from apps.ingestion.api.email_whitelist import EmailWhitelistService

    mock_service = MagicMock(spec=EmailWhitelistService)
    mock_service.get_allowed_emails.return_value = []

    with patch.dict("os.environ", {"LOCAL_MODE": "false"}, clear=False):
        with pytest.raises(HTTPException) as exc_info:
            authorize_upload("any@example.com", whitelist_service=mock_service)

        assert exc_info.value.status_code == 403


def test_authorize_upload_uses_global_service_by_default() -> None:
    """When no whitelist_service provided, uses global service."""
    from apps.ingestion.api.auth import authorize_upload

    with patch("apps.ingestion.api.auth._email_whitelist_service") as mock_global_service:
        mock_global_service.get_allowed_emails.return_value = ["user@example.com"]

        # Should not raise, uses global service
        authorize_upload("user@example.com")
        mock_global_service.get_allowed_emails.assert_called_once()


def test_authorize_upload_multiple_emails_in_whitelist() -> None:
    """Email in multi-email whitelist passes authorization."""
    from apps.ingestion.api.auth import authorize_upload
    from apps.ingestion.api.email_whitelist import EmailWhitelistService

    mock_service = MagicMock(spec=EmailWhitelistService)
    mock_service.get_allowed_emails.return_value = [
        "first@example.com",
        "second@example.com",
        "third@example.com",
    ]

    # All whitelisted emails should pass
    authorize_upload("first@example.com", whitelist_service=mock_service)
    authorize_upload("second@example.com", whitelist_service=mock_service)
    authorize_upload("third@example.com", whitelist_service=mock_service)


# =============================================================================
# Shared auth helpers (apps.shared.auth)
# =============================================================================


@pytest.mark.asyncio
async def test_get_current_user_rejects_invalid_token() -> None:
    mock_response = Mock()
    mock_response.user = None

    mock_client = Mock()
    mock_client.auth.get_user.return_value = mock_response

    with patch("apps.shared.supabase_client.get_supabase_client", return_value=mock_client):
        from apps.shared.auth import get_current_user

        with pytest.raises(HTTPException) as exc_info:
            await get_current_user("Bearer invalid-token")

    assert exc_info.value.status_code == 401
    assert "Invalid or expired token" in str(exc_info.value.detail)


@pytest.mark.asyncio
async def test_get_optional_user_returns_none_on_missing_token() -> None:
    from apps.shared.auth import get_optional_user

    result = await get_optional_user(None)

    assert result is None
