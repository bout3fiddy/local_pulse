"""
Tests for Ingestion Service Authentication and Authorization

Purpose:
    Tests for ingestion/api/auth.py covering:
    - authenticate_token: JWT token verification
    - authorize_upload / verify_upload_token: authenticated email allowlist enforcement

@summary: Authentication and authorization tests for ingestion service
"""

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import HTTPException

from local_pulse.shared.cli.tokens import CLITokenAuthError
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
    """Non-JWT bearer tokens (not 3 segments) are rejected without calling the auth provider."""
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
async def test_authenticate_token_auth_provider_error() -> None:
    """Auth provider verification error raises 401."""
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


@pytest.mark.asyncio
async def test_authenticate_token_valid_cli_token() -> None:
    """CLI bearer tokens authenticate against the CLI token store."""
    with (
        patch(
            "local_pulse.ingestion.api.auth.authenticate_user_email",
            new_callable=AsyncMock,
        ) as mock_authenticate_user_email,
        patch(
            "local_pulse.ingestion.api.auth.authenticate_cli_bearer_token",
            new_callable=AsyncMock,
            return_value=type("Principal", (), {"user_email": "agent@example.com"})(),
        ) as mock_authenticate_cli_bearer_token,
    ):
        from local_pulse.ingestion.api.auth import authenticate_token

        db_pool = AsyncMock()
        result = await authenticate_token(
            "Bearer lp_cli_11111111-1111-1111-1111-111111111111_secret",
            db_pool,
        )

        assert result == "agent@example.com"
        mock_authenticate_user_email.assert_not_awaited()
        mock_authenticate_cli_bearer_token.assert_awaited_once()


@pytest.mark.asyncio
async def test_authenticate_token_invalid_mcp_token() -> None:
    """CLI token auth errors are surfaced as FastAPI HTTP exceptions."""
    with patch(
        "local_pulse.ingestion.api.auth.authenticate_cli_bearer_token",
        new_callable=AsyncMock,
        side_effect=CLITokenAuthError("Invalid CLI token"),
    ):
        from local_pulse.ingestion.api.auth import authenticate_token

        with pytest.raises(HTTPException) as exc_info:
            await authenticate_token(
                "Bearer lp_cli_11111111-1111-1111-1111-111111111111_secret",
                AsyncMock(),
            )

        assert exc_info.value.status_code == 401
        assert exc_info.value.detail == "Invalid CLI token"


@pytest.mark.asyncio
async def test_authenticate_token_accepts_mcp_bearer_token(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with patch(
        "local_pulse.ingestion.api.auth.authenticate_cli_bearer_token",
        new_callable=AsyncMock,
        return_value=SimpleNamespace(user_email="mcp@example.com"),
    ) as mock_authenticate_cli_bearer_token:
        from local_pulse.ingestion.api.auth import authenticate_token

        monkeypatch.setattr(
            "local_pulse.ingestion.api.auth.get_cli_token_settings",
            lambda: SimpleNamespace(write_scope="write"),
        )
        db_pool = object()

        result = await authenticate_token(
            "Bearer lp_cli_00000000-0000-0000-0000-000000000001_secret",
            db_pool=db_pool,
        )

        assert result == "mcp@example.com"
        mock_authenticate_cli_bearer_token.assert_awaited_once_with(
            pool=db_pool,
            authorization="Bearer lp_cli_00000000-0000-0000-0000-000000000001_secret",
            required_scope="write",
        )


@pytest.mark.asyncio
async def test_authenticate_token_mcp_bearer_token_without_db_pool(
) -> None:
    from local_pulse.ingestion.api.auth import authenticate_token

    with pytest.raises(HTTPException) as exc_info:
        await authenticate_token(
            "Bearer lp_cli_00000000-0000-0000-0000-000000000001_secret",
            db_pool=None,
        )

    assert exc_info.value.status_code == 500
    assert exc_info.value.detail == "Database unavailable"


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
        result = await verify_upload_token("Bearer header.payload.sig", AsyncMock())

    assert result == "allowed@example.com"


# =============================================================================
# Shared auth helpers (local_pulse.shared.auth)
# =============================================================================


@pytest.mark.asyncio
async def test_get_current_user_rejects_invalid_token() -> None:
    with patch(
        "local_pulse.shared.auth._verify_token",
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
