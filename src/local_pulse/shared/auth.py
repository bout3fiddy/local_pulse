"""Authentication utilities for FastAPI services."""

import asyncio
import logging
from typing import Any

from fastapi import Header, HTTPException

from local_pulse.shared.database import DatabasePool
from local_pulse.shared.error_messages import AuthErrorMessages
from local_pulse.shared.settings import settings
from local_pulse.shared.workos_auth import (
    get_identity_map_entry,
    resolve_internal_user_id,
    verify_workos_token,
)

logger = logging.getLogger(__name__)
_AUTH_BYPASS_WARNING_EMITTED = False
_BEARER_SCHEME = "bearer"
_AUTH_HEADER_PARTS = 2
_JWT_SEGMENT_COUNT = 3
_AUTH_DB_POOL_MANAGER: DatabasePool | None = None
_AUTH_DB_POOL_LOCK: asyncio.Lock | None = None


def _resolve_bypass_user() -> dict[str, Any] | None:
    return get_auth_bypass_user()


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


def _extract_bearer_token(authorization: str | None) -> str:
    return extract_bearer_token(
        authorization,
        missing_auth_detail=AuthErrorMessages.MISSING_AUTH_HEADER,
        invalid_format_detail=AuthErrorMessages.INVALID_AUTH_FORMAT,
    )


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
    user: dict[str, Any],
    *,
    fallback_email: str | None = None,
) -> dict[str, Any]:
    normalized_email = normalize_email_claim(user.get("email")) or normalize_email_claim(
        fallback_email
    )
    workos_user_id = str(user.get("workos_user_id") or "").strip()
    if not workos_user_id:
        if not normalized_email:
            return user
        resolved_user = dict(user)
        resolved_user["email"] = normalized_email
        return resolved_user

    pool = await _get_auth_db_pool()
    if not normalized_email:
        mapped_identity = await get_identity_map_entry(pool, workos_user_id)
        if not mapped_identity:
            return user

        resolved_user = dict(user)
        mapped_user_id = mapped_identity.get("legacy_user_id")
        mapped_email = mapped_identity.get("email")
        if mapped_user_id:
            resolved_user["id"] = mapped_user_id
        if mapped_email:
            resolved_user["email"] = mapped_email
        return resolved_user

    internal_user_id = await resolve_internal_user_id(pool, workos_user_id, normalized_email)
    resolved_user = dict(user)
    resolved_user["id"] = internal_user_id
    resolved_user["email"] = normalized_email
    return resolved_user


async def resolve_user_from_access_token(
    token: str,
    *,
    fallback_email: str | None = None,
) -> dict[str, Any]:
    user = await verify_workos_token(token)
    logger.debug("Auth verified: %s", user.get("email"))
    return await _attach_internal_user_id(user, fallback_email=fallback_email)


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
        user = await resolve_user_from_access_token(token)
        return require_email_claim(
            user.get("email"),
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
    """
    Verify user authentication via WorkOS JWT.

    @type authorization: Optional[str]
    @param authorization: Authorization header (Bearer token)

    @rtype: Dict[str, Any]
    @return: User dict with 'id', 'email', and optional 'user_metadata'

    @raises HTTPException: 401 if not authenticated
    """
    bypass_user = _resolve_bypass_user()
    if bypass_user:
        return bypass_user

    token = _extract_bearer_token(authorization)
    return await _resolve_user_from_token(token)


async def get_optional_user(
    authorization: str | None = Header(None, alias="Authorization"),
) -> dict[str, Any] | None:
    """
    Return user if authenticated, None otherwise (no error).

    Useful for routes that work for both authenticated and anonymous users.

    @type authorization: Optional[str]
    @param authorization: Authorization header (Bearer token)

    @rtype: Optional[Dict[str, Any]]
    @return: User dict if authenticated, None otherwise
    """
    bypass_user = _resolve_bypass_user()
    if bypass_user:
        return bypass_user

    if not authorization:
        return None

    try:
        token = _extract_bearer_token(authorization)
        return await _resolve_user_from_token(token)
    except HTTPException:
        return None
