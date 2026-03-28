"""Authentication utilities for FastAPI services."""

import asyncio
import logging
import uuid
from typing import Any

from fastapi import Header, HTTPException

from local_pulse.shared.auth_provider import (
    AuthTokenClaims,
    get_auth_provider,
)
from local_pulse.shared.database import DatabasePool
from local_pulse.shared.error_messages import AuthErrorMessages
from local_pulse.shared.settings import settings
from local_pulse.shared.token_verifier import JWTVerifier

logger = logging.getLogger(__name__)
_AUTH_BYPASS_WARNING_EMITTED = False
_BEARER_SCHEME = "bearer"
_AUTH_HEADER_PARTS = 2
_JWT_SEGMENT_COUNT = 3
_AUTH_DB_POOL_MANAGER: DatabasePool | None = None
_AUTH_DB_POOL_LOCK: asyncio.Lock | None = None
_verifier: JWTVerifier | None = None


def _get_verifier() -> JWTVerifier:
    global _verifier
    if _verifier is None:
        _verifier = JWTVerifier(get_auth_provider())
    return _verifier


async def _verify_token(token: str) -> AuthTokenClaims:
    """Verify a JWT using the configured auth provider."""
    return await _get_verifier().verify_token(token)


def normalize_email_claim(email: object) -> str | None:
    if not isinstance(email, str):
        return None
    normalized = email.lower().strip()
    return normalized or None


def require_email_claim(
    email: object,
    *,
    missing_email_detail: str = AuthErrorMessages.TOKEN_MISSING_EMAIL,
) -> str:
    normalized = normalize_email_claim(email)
    if normalized:
        return normalized
    raise HTTPException(status_code=401, detail=missing_email_detail)


def extract_bearer_token(
    authorization: str | None,
    *,
    missing_auth_detail: str = AuthErrorMessages.MISSING_AUTH_HEADER,
    invalid_format_detail: str = AuthErrorMessages.INVALID_AUTH_FORMAT,
    allow_case_insensitive_scheme: bool = False,
    require_token: bool = False,
) -> str:
    if not authorization:
        raise HTTPException(status_code=401, detail=missing_auth_detail)

    parts = authorization.split(" ")
    if len(parts) != _AUTH_HEADER_PARTS:
        raise HTTPException(status_code=401, detail=invalid_format_detail)

    scheme, token = parts
    valid_scheme = (
        scheme.lower() == _BEARER_SCHEME if allow_case_insensitive_scheme else scheme == "Bearer"
    )
    if not valid_scheme:
        raise HTTPException(status_code=401, detail=invalid_format_detail)
    if require_token and not token:
        raise HTTPException(status_code=401, detail=invalid_format_detail)
    return token


def _get_auth_db_pool_lock() -> asyncio.Lock:
    global _AUTH_DB_POOL_LOCK
    if _AUTH_DB_POOL_LOCK is None:
        _AUTH_DB_POOL_LOCK = asyncio.Lock()
    return _AUTH_DB_POOL_LOCK


async def _get_auth_db_pool() -> Any:
    global _AUTH_DB_POOL_MANAGER
    if _AUTH_DB_POOL_MANAGER is not None:
        return _AUTH_DB_POOL_MANAGER.pool

    async with _get_auth_db_pool_lock():
        if _AUTH_DB_POOL_MANAGER is None:
            manager = DatabasePool(application_name="local_pulse_auth")
            await manager.initialize()
            _AUTH_DB_POOL_MANAGER = manager

    return _AUTH_DB_POOL_MANAGER.pool


async def _attach_internal_user_id(
    claims: AuthTokenClaims,
    *,
    fallback_email: str | None = None,
) -> dict[str, Any]:
    """Map provider user ID to internal UUID via user_identity_map."""
    normalized_email = normalize_email_claim(claims.get("email")) or normalize_email_claim(
        fallback_email
    )
    provider_user_id = str(claims.get("user_id") or "").strip()
    if not provider_user_id:
        result: dict[str, Any] = {"id": "", "email": normalized_email or ""}
        return result

    pool = await _get_auth_db_pool()
    if not normalized_email:
        mapped_identity = await _get_identity_map_entry(pool, provider_user_id)
        if not mapped_identity:
            return {"id": provider_user_id, "email": ""}

        mapped_user_id = mapped_identity.get("legacy_user_id")
        mapped_email = mapped_identity.get("email")
        return {
            "id": str(mapped_user_id) if mapped_user_id else provider_user_id,
            "email": mapped_email or "",
        }

    internal_user_id = await _resolve_internal_user_id(pool, provider_user_id, normalized_email)
    return {"id": str(internal_user_id), "email": normalized_email}


async def resolve_user_from_access_token(
    token: str,
    *,
    fallback_email: str | None = None,
) -> dict[str, Any]:
    claims = await _verify_token(token)
    logger.debug("Auth verified: %s", claims.get("email"))
    return await _attach_internal_user_id(claims, fallback_email=fallback_email)


async def authenticate_user_email(
    authorization: str | None,
    *,
    allow_case_insensitive_scheme: bool = False,
) -> str:
    bypass_email = get_auth_bypass_email()
    if bypass_email:
        return bypass_email

    token = extract_bearer_token(
        authorization,
        missing_auth_detail=AuthErrorMessages.MISSING_AUTH_HEADER,
        invalid_format_detail=AuthErrorMessages.INVALID_AUTH_FORMAT,
        allow_case_insensitive_scheme=allow_case_insensitive_scheme,
        require_token=True,
    )
    if len(token.split(".")) != _JWT_SEGMENT_COUNT:
        logger.warning("Auth verification failed: token is malformed (not a JWT)")
        raise HTTPException(status_code=401, detail=AuthErrorMessages.INVALID_OR_EXPIRED_TOKEN)

    try:
        claims = await _verify_token(token)
        return require_email_claim(
            claims.get("email"),
            missing_email_detail=AuthErrorMessages.TOKEN_MISSING_EMAIL,
        )
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Token verification failed: %s", exc, exc_info=True)
        raise HTTPException(
            status_code=401, detail=AuthErrorMessages.TOKEN_EXPIRED_SIGN_IN
        ) from exc


async def _resolve_user_from_token(token: str) -> dict[str, Any]:
    try:
        return await resolve_user_from_access_token(token)
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Auth error: %s", exc)
        raise HTTPException(status_code=401, detail="Authentication failed") from exc


def _auth_bypass_active() -> bool:
    return settings.auth_bypass and not (settings.is_test_env and not settings.auth_bypass_in_tests)


def _validate_auth_bypass_safety() -> None:
    if not settings.auth_bypass:
        return
    if not settings.local_mode:
        raise RuntimeError(
            "SECURITY ERROR: AUTH_BYPASS=true is set but LOCAL_MODE is not enabled. "
            "Auth bypass is only permitted in local development. "
            "Either disable AUTH_BYPASS or set LOCAL_MODE=true."
        )

    global _AUTH_BYPASS_WARNING_EMITTED
    if not _AUTH_BYPASS_WARNING_EMITTED:
        logger.warning(
            "SECURITY WARNING: Auth bypass is ACTIVE (LOCAL_MODE). "
            "All requests are treated as authenticated with the local bypass user."
        )
        _AUTH_BYPASS_WARNING_EMITTED = True


def get_auth_bypass_user() -> dict[str, Any] | None:
    if not _auth_bypass_active():
        return None
    _validate_auth_bypass_safety()
    if not settings.auth_bypass_user_email or not settings.auth_bypass_user_id:
        raise RuntimeError(
            "AUTH_BYPASS_USER_EMAIL and AUTH_BYPASS_USER_ID must be set when AUTH_BYPASS=true."
        )
    return {
        "id": settings.auth_bypass_user_id,
        "email": settings.auth_bypass_user_email,
        "user_metadata": {"auth_bypass": True},
    }


def get_auth_bypass_email() -> str | None:
    bypass_user = get_auth_bypass_user()
    if not bypass_user:
        return None
    email = bypass_user.get("email")
    if not email:
        raise RuntimeError("AUTH_BYPASS_USER_EMAIL must be set when AUTH_BYPASS=true.")
    return str(email).lower().strip()


async def get_current_user(
    authorization: str | None = Header(None, alias="Authorization"),
) -> dict[str, Any]:
    """Verify user authentication via JWT. Raises 401 if not authenticated."""
    bypass_user = get_auth_bypass_user()
    if bypass_user:
        return bypass_user

    token = extract_bearer_token(authorization)
    return await _resolve_user_from_token(token)


async def get_optional_user(
    authorization: str | None = Header(None, alias="Authorization"),
) -> dict[str, Any] | None:
    """Return user if authenticated, None otherwise (no error)."""
    bypass_user = get_auth_bypass_user()
    if bypass_user:
        return bypass_user

    if not authorization:
        return None

    try:
        token = extract_bearer_token(authorization)
        return await _resolve_user_from_token(token)
    except HTTPException:
        return None


# ---------------------------------------------------------------------------
# Identity mapping (provider user ID → internal UUID)
# ---------------------------------------------------------------------------


async def _resolve_internal_user_id(
    pool: Any,
    provider_user_id: str,
    email: str,
) -> str:
    """
    Resolve the internal user ID for a provider user.

    If the user has a legacy account (matched by email), return the legacy UUID.
    Otherwise, generate a new UUID. Creates or updates the mapping row.

    Handles provider migration: if an existing row has the same email but a
    different provider_user_id (e.g. old WorkOS ID), update it to the new ID.
    """
    # Fast path: exact provider_user_id match (no transaction needed)
    row = await pool.fetchrow(
        "SELECT legacy_user_id FROM user_identity_map WHERE provider_user_id = $1",
        provider_user_id,
    )
    if row and row["legacy_user_id"]:
        return str(row["legacy_user_id"])

    normalized_email = normalize_email_claim(email) or email.lower().strip()

    # Wrap the multi-step migration in a transaction to prevent race conditions
    # and unique constraint violations from concurrent first-login requests.
    async with pool.acquire() as conn, conn.transaction():
        # Issue both lookups concurrently — they're independent reads
        email_row, legacy_row = await asyncio.gather(
            conn.fetchrow(
                "SELECT provider_user_id, legacy_user_id FROM user_identity_map WHERE email = $1",
                normalized_email,
            ),
            conn.fetchrow(
                "SELECT id FROM user_profiles WHERE email = $1",
                normalized_email,
            ),
        )

        if email_row:
            # Provider migration: update the row to the new provider's user ID
            legacy_id = email_row["legacy_user_id"]
            await conn.execute(
                "UPDATE user_identity_map SET provider_user_id = $1 WHERE email = $2",
                provider_user_id,
                normalized_email,
            )
            if legacy_id:
                return str(legacy_id)

        legacy_id = legacy_row["id"] if legacy_row else None

        if not legacy_id:
            legacy_id = uuid.uuid4()

        if email_row:
            # Row exists (just updated provider_user_id above), set legacy_user_id
            await conn.execute(
                "UPDATE user_identity_map SET legacy_user_id = $1 WHERE provider_user_id = $2",
                legacy_id,
                provider_user_id,
            )
        elif row:
            # Row exists by provider_user_id but had no legacy_user_id
            await conn.execute(
                "UPDATE user_identity_map SET legacy_user_id = $1, email = $2 WHERE provider_user_id = $3",
                legacy_id,
                normalized_email,
                provider_user_id,
            )
        else:
            # New user, no existing mapping
            await conn.execute(
                """
                    INSERT INTO user_identity_map (provider_user_id, legacy_user_id, email)
                    VALUES ($1, $2, $3)
                    ON CONFLICT (provider_user_id) DO UPDATE
                    SET legacy_user_id = EXCLUDED.legacy_user_id, email = EXCLUDED.email
                    """,
                provider_user_id,
                legacy_id,
                normalized_email,
            )

    return str(legacy_id)


async def _get_identity_map_entry(
    pool: Any,
    provider_user_id: str,
) -> dict[str, str] | None:
    """Fetch the persisted identity mapping for a provider user."""
    row = await pool.fetchrow(
        "SELECT legacy_user_id, email FROM user_identity_map WHERE provider_user_id = $1",
        provider_user_id,
    )
    if not row:
        return None

    legacy_user_id = row["legacy_user_id"]
    email = row["email"]
    result: dict[str, str] = {}
    if legacy_user_id:
        result["legacy_user_id"] = str(legacy_user_id)
    normalized = normalize_email_claim(email)
    if normalized:
        result["email"] = normalized
    return result or None
