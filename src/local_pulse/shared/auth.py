"""Authentication utilities for FastAPI services."""

import logging
import os
from typing import Any

from fastapi import Header, HTTPException
from google.auth import default
from google.auth.transport.requests import Request
from google.oauth2 import id_token

from local_pulse.shared import supabase_client
from local_pulse.shared.error_messages import AuthErrorMessages
from local_pulse.shared.settings import settings

logger = logging.getLogger(__name__)
_AUTH_BYPASS_WARNING_EMITTED = False
_BEARER_SCHEME = "bearer"
_AUTH_HEADER_PARTS = 2


class IdentityTokenError(RuntimeError):
    """Raised when Cloud Run identity token retrieval fails in required mode."""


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


def _build_user_payload(user: Any) -> dict[str, Any]:
    return {"id": str(user.id), "email": user.email, "user_metadata": user.user_metadata or {}}


def _resolve_user_from_supabase_token(token: str) -> dict[str, Any]:
    try:
        supabase = supabase_client.get_supabase_client()
        response = supabase.auth.get_user(token)
        if not response.user:
            raise HTTPException(status_code=401, detail="Invalid or expired token")

        user = response.user
        logger.debug("✅ Auth verified: %s", user.email)
        return _build_user_payload(user)
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("❌ Auth error: %s", exc)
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


def get_gcp_identity_token(
    audience: str,
    *,
    required_in_cloud_run: bool = True,
) -> str | None:
    """
    Get Google Cloud identity token for service-to-service authentication.

    Used for authenticated calls between Cloud Run services.
    Returns None in local development (services are unauthenticated locally).

    @param audience: Target service URL for token audience validation.
    @return: Identity token or None if not in Cloud Run
    """
    if os.getenv("K_SERVICE") is None:
        return None
    try:
        default()
        request = Request()

        token = id_token.fetch_id_token(request, audience)
        return token
    except Exception as e:
        if required_in_cloud_run:
            logger.error("Failed to fetch Cloud Run identity token: %s", e, exc_info=True)
            raise IdentityTokenError("Failed to fetch Cloud Run identity token") from e
        logger.warning("Could not get identity token in optional mode: %s", e)
        return None


async def get_current_user(
    authorization: str | None = Header(None, alias="Authorization"),
) -> dict[str, Any]:
    """
    Verify user authentication via Supabase JWT.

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
    return _resolve_user_from_supabase_token(token)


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
        return _resolve_user_from_supabase_token(token)
    except HTTPException:
        return None
