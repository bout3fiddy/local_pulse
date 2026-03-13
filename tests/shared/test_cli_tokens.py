"""Unit tests for CLI token parsing and authentication."""

from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, Mock
from uuid import UUID

import pytest

from local_pulse.shared.cli import tokens

TOKEN_ID = UUID("11111111-1111-1111-1111-111111111111")
VALID_SECRET = "super-secret-value"
VALID_HASH = tokens.hash_token_secret(VALID_SECRET)


def _build_token(plain_secret: str = VALID_SECRET, *, prefix: str = "lp_cli") -> str:
    return f"{prefix}_{TOKEN_ID}_{plain_secret}"


def _build_pool(
    *,
    scopes: list[str] | None = None,
    expires_at: datetime | None = None,
    revoked_at: datetime | None = None,
    token_hash: str = VALID_HASH,
) -> Mock:
    pool = Mock()
    pool.fetchrow = AsyncMock(
        return_value={
            "id": TOKEN_ID,
            "user_id": "00000000-0000-0000-0000-000000000123",
            "token_hash": token_hash,
            "scopes": scopes if scopes is not None else ["write"],
            "expires_at": expires_at
            if expires_at is not None
            else datetime.now(timezone.utc) + timedelta(hours=1),
            "revoked_at": revoked_at,
        }
    )
    pool.fetchval = AsyncMock(return_value="User@Example.com ")
    pool.execute = AsyncMock(return_value="UPDATE 1")
    return pool


def test_parse_plaintext_token_rejects_empty_secret() -> None:
    with pytest.raises(tokens.CLITokenAuthError) as exc_info:
        tokens.parse_plaintext_token("lp_cli_11111111-1111-1111-1111-111111111111_  ")
    assert str(exc_info.value) == "Invalid CLI token format"


def test_parse_plaintext_token_accepts_legacy_prefix() -> None:
    token_id, secret = tokens.parse_plaintext_token(_build_token(prefix="lp_mcp"))
    assert token_id == TOKEN_ID
    assert secret == VALID_SECRET


@pytest.mark.asyncio
async def test_authenticate_cli_bearer_token_returns_principal_and_touches_usage() -> None:
    pool = _build_pool()

    principal = await tokens.authenticate_cli_bearer_token(
        pool=pool,
        authorization=f"Bearer {_build_token()}",
        required_scope="write",
    )

    assert principal.user_id == "00000000-0000-0000-0000-000000000123"
    assert principal.user_email == "user@example.com"
    assert principal.token_id == str(TOKEN_ID)
    assert principal.scope == "write"
    pool.execute.assert_awaited_once()
    pool.fetchval.assert_awaited_once()
    email_query = pool.fetchval.await_args.args[0]
    assert "user_profiles" in email_query
    assert "user_identity_map" in email_query
    assert "auth.users" not in email_query


@pytest.mark.asyncio
async def test_authenticate_cli_bearer_token_rejects_missing_scope() -> None:
    pool = _build_pool(scopes=["read"])

    with pytest.raises(tokens.CLITokenAuthError) as exc_info:
        await tokens.authenticate_cli_bearer_token(
            pool=pool,
            authorization=f"Bearer {_build_token()}",
            required_scope="write",
        )
    assert str(exc_info.value) == "CLI token missing required scope"

    pool.execute.assert_not_awaited()
    pool.fetchval.assert_not_awaited()


@pytest.mark.asyncio
async def test_authenticate_cli_bearer_token_rejects_expired_token() -> None:
    pool = _build_pool(expires_at=datetime.now(timezone.utc) - timedelta(seconds=1))

    with pytest.raises(tokens.CLITokenAuthError) as exc_info:
        await tokens.authenticate_cli_bearer_token(
            pool=pool,
            authorization=f"Bearer {_build_token()}",
            required_scope="write",
        )
    assert str(exc_info.value) == "CLI token has expired"

    pool.execute.assert_not_awaited()


@pytest.mark.asyncio
async def test_authenticate_cli_bearer_token_rejects_revoked_token() -> None:
    pool = _build_pool(revoked_at=datetime.now(timezone.utc))

    with pytest.raises(tokens.CLITokenAuthError) as exc_info:
        await tokens.authenticate_cli_bearer_token(
            pool=pool,
            authorization=f"Bearer {_build_token()}",
            required_scope="write",
        )
    assert str(exc_info.value) == "CLI token has been revoked"

    pool.execute.assert_not_awaited()


@pytest.mark.asyncio
async def test_authenticate_cli_bearer_token_rejects_hash_mismatch() -> None:
    pool = _build_pool(token_hash=tokens.hash_token_secret("different-secret"))

    with pytest.raises(tokens.CLITokenAuthError) as exc_info:
        await tokens.authenticate_cli_bearer_token(
            pool=pool,
            authorization=f"Bearer {_build_token()}",
            required_scope="write",
        )
    assert str(exc_info.value) == "Invalid CLI token"

    pool.execute.assert_not_awaited()


@pytest.mark.asyncio
async def test_authenticate_cli_bearer_token_rejects_missing_header() -> None:
    pool = _build_pool()

    with pytest.raises(tokens.CLITokenAuthError) as exc_info:
        await tokens.authenticate_cli_bearer_token(
            pool=pool,
            authorization=None,
            required_scope="write",
        )
    assert str(exc_info.value) == "Missing Authorization header"

    pool.fetchrow.assert_not_awaited()


@pytest.mark.asyncio
async def test_authenticate_cli_bearer_token_rejects_missing_user_email_mapping() -> None:
    pool = _build_pool()
    pool.fetchval = AsyncMock(return_value=None)

    with pytest.raises(tokens.CLITokenAuthError) as exc_info:
        await tokens.authenticate_cli_bearer_token(
            pool=pool,
            authorization=f"Bearer {_build_token()}",
            required_scope="write",
        )
    assert str(exc_info.value) == "Token user account no longer exists"

    pool.execute.assert_not_awaited()
