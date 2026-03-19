"""Website-authenticated CLI token endpoints."""

from collections.abc import Mapping
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from local_pulse.public_runtime.api._route_helpers import (
    get_current_runtime_user as get_current_user,
)
from local_pulse.public_runtime.api._route_helpers import require_db_pool
from local_pulse.public_runtime.database import db
from local_pulse.shared.cli.token_settings import get_cli_token_settings
from local_pulse.shared.cli.tokens import (
    CLI_TOKEN_PREFIX,
    build_plaintext_token,
    generate_token_secret,
    hash_token_secret,
)

router = APIRouter()


class CreateCliTokenRequest(BaseModel):
    """Request body for token creation."""

    model_config = ConfigDict(str_strip_whitespace=True)
    name: str = Field(default="Primary CLI Token", min_length=1, max_length=120)


def _isoformat_or_none(value: Any) -> str | None:
    if value is None:
        return None
    return value.isoformat()


def _serialize_cli_token_row(row: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "id": str(row["id"]),
        "name": row["name"],
        "scopes": row["scopes"] or [],
        "token_prefix": row["token_prefix"],
        "expires_at": _isoformat_or_none(row.get("expires_at")),
        "created_at": _isoformat_or_none(row.get("created_at")),
        "last_used_at": _isoformat_or_none(row.get("last_used_at")),
    }


def _serialize_created_cli_token_response(
    *,
    row: Mapping[str, Any],
    plaintext_token: str,
) -> dict[str, Any]:
    token_payload = _serialize_cli_token_row(row)
    return {
        "token": plaintext_token,
        "token_id": token_payload["id"],
        "name": token_payload["name"],
        "scopes": token_payload["scopes"],
        "token_prefix": token_payload["token_prefix"],
        "expires_at": token_payload["expires_at"],
        "created_at": token_payload["created_at"],
    }


def _require_user_id(user: dict[str, Any]) -> UUID:
    raw_user_id = user.get("id")
    if not raw_user_id:
        raise HTTPException(status_code=401, detail="Token missing user id claim")
    try:
        return UUID(str(raw_user_id))
    except ValueError as exc:
        raise HTTPException(status_code=401, detail="Token contains invalid user id") from exc


async def _resolve_auth_user_id_for_cli(
    conn: Any,
    *,
    user: dict[str, Any],
) -> UUID:
    user_id = _require_user_id(user)

    # Check user_profiles first (onboarded users)
    resolved_user_id = await conn.fetchval(
        """
        SELECT id
        FROM user_profiles
        WHERE id = $1
        LIMIT 1
        """,
        user_id,
    )
    if resolved_user_id:
        return UUID(str(resolved_user_id))

    # Check user_identity_map (WorkOS users who signed in but haven't onboarded)
    identity_user_id = await conn.fetchval(
        """
        SELECT legacy_user_id
        FROM user_identity_map
        WHERE legacy_user_id = $1
        LIMIT 1
        """,
        user_id,
    )
    if identity_user_id:
        return UUID(str(identity_user_id))

    # Fallback: look up by email in user_profiles or user_identity_map
    # (covers auth-bypass users and edge cases where UUID doesn't match)
    user_email = user.get("email")
    if isinstance(user_email, str) and user_email.strip():
        stripped_email = user_email.strip()
        email_user_id = await conn.fetchval(
            """
            SELECT id
            FROM user_profiles
            WHERE lower(email) = lower($1)
            LIMIT 1
            """,
            stripped_email,
        )
        if email_user_id:
            return UUID(str(email_user_id))

        identity_email_id = await conn.fetchval(
            """
            SELECT legacy_user_id
            FROM user_identity_map
            WHERE lower(email) = lower($1)
            LIMIT 1
            """,
            stripped_email,
        )
        if identity_email_id:
            return UUID(str(identity_email_id))

    raise HTTPException(
        status_code=401,
        detail="User not found. Sign in first.",
    )


async def _lock_cli_token_quota_row(conn: Any, *, user_id: UUID) -> None:
    """Serialize token creation per user to enforce active-token quota atomically."""
    await conn.fetchval(
        """
        SELECT pg_advisory_xact_lock(
            ('x' || substring(md5($1::text), 1, 16))::bit(64)::bigint
        )
        """,
        user_id,
    )


@router.get("/api/cli/tokens")
async def list_cli_tokens(
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """List active CLI tokens for the authenticated user."""

    require_db_pool()

    async with db.pool.acquire() as conn:
        user_id = await _resolve_auth_user_id_for_cli(conn, user=user)
        rows = await conn.fetch(
            """
            SELECT id, name, scopes, token_prefix, expires_at, created_at, last_used_at
            FROM mcp_api_tokens
            WHERE user_id = $1
              AND revoked_at IS NULL
              AND expires_at > NOW()
            ORDER BY created_at DESC
            LIMIT 10
            """,
            user_id,
        )

    tokens = [_serialize_cli_token_row(row) for row in rows]
    return {"tokens": tokens}


@router.post("/api/cli/tokens")
async def create_cli_token(
    request: CreateCliTokenRequest,
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Create a new CLI token for the authenticated user."""

    token_settings = get_cli_token_settings()
    require_db_pool()

    async with db.pool.acquire() as conn, conn.transaction():
        user_id = await _resolve_auth_user_id_for_cli(conn, user=user)
        await _lock_cli_token_quota_row(conn, user_id=user_id)
        active_count = await conn.fetchval(
            """
            SELECT COUNT(*)
            FROM mcp_api_tokens
            WHERE user_id = $1
              AND revoked_at IS NULL
              AND expires_at > NOW()
            """,
            user_id,
        )
        if int(active_count or 0) >= token_settings.max_active_tokens_per_user:
            raise HTTPException(
                status_code=409,
                detail="Maximum active CLI tokens reached for this user",
            )

        token_id = uuid4()
        secret = generate_token_secret()
        token_hash = hash_token_secret(secret)
        token_prefix = f"{CLI_TOKEN_PREFIX}_{token_id}"
        expires_at = datetime.now(timezone.utc) + timedelta(days=token_settings.token_ttl_days)
        row = await conn.fetchrow(
            """
            INSERT INTO mcp_api_tokens (
                id, user_id, name, token_hash, token_prefix, scopes, expires_at, created_at
            )
            VALUES ($1, $2, $3, $4, $5, $6, $7, NOW())
            RETURNING id, name, scopes, token_prefix, expires_at, created_at
            """,
            token_id,
            user_id,
            request.name,
            token_hash,
            token_prefix,
            [token_settings.write_scope],
            expires_at,
        )
        if not row:
            raise HTTPException(status_code=500, detail="Failed to create CLI token")

    plaintext_token = build_plaintext_token(token_id, secret)
    return _serialize_created_cli_token_response(
        row=row,
        plaintext_token=plaintext_token,
    )


@router.delete("/api/cli/tokens/{token_id}")
async def revoke_cli_token(
    token_id: str,
    user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Revoke an active CLI token for the authenticated user."""

    if not db.pool:
        raise HTTPException(status_code=500, detail="Database unavailable")

    try:
        parsed_token_id = UUID(token_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="CLI token not found") from exc

    async with db.pool.acquire() as conn, conn.transaction():
        user_id = await _resolve_auth_user_id_for_cli(conn, user=user)
        revoked_token_id = await conn.fetchval(
            """
            UPDATE mcp_api_tokens
            SET revoked_at = NOW()
            WHERE id = $1
              AND user_id = $2
              AND revoked_at IS NULL
            RETURNING id
            """,
            parsed_token_id,
            user_id,
        )

    if not revoked_token_id:
        raise HTTPException(status_code=404, detail="CLI token not found")

    return {"revoked": True, "token_id": str(revoked_token_id)}
