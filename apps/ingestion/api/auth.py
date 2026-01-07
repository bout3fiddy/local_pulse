"""
Authentication and Authorization

Purpose:
    JWT token verification via Supabase and upload authorization.

@summary: Authentication and authorization dependencies
"""

import json
import logging

from fastapi import Header, HTTPException

from apps.shared import supabase_client
from apps.shared.auth import get_auth_bypass_email
from apps.shared.constants import BEARER_TOKEN_PARTS
from apps.shared.error_messages import AuthErrorMessages
from apps.shared.settings import settings

logger = logging.getLogger(__name__)


_admin_allowlist_cache: list[str] | None = None


def _parse_admin_allowlist(raw: str) -> list[str]:
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, list):
            return [str(email).lower().strip() for email in parsed if email]
        logger.error("❌ WHITELIST_USERS must be a JSON array or comma-separated list")
        return []
    except json.JSONDecodeError:
        cleaned = raw.strip().strip("[]")
        if "," in cleaned or "@" in cleaned:
            emails = [e.strip().lower() for e in cleaned.split(",") if e.strip() and "@" in e]
            if emails:
                return emails
        logger.error("❌ Failed to parse WHITELIST_USERS")
        return []


def get_admin_allowlist() -> list[str]:
    global _admin_allowlist_cache
    if _admin_allowlist_cache is not None:
        return _admin_allowlist_cache

    raw_allowlist = settings.whitelist_users_raw
    if not raw_allowlist:
        _admin_allowlist_cache = []
        return _admin_allowlist_cache

    _admin_allowlist_cache = _parse_admin_allowlist(raw_allowlist)
    return _admin_allowlist_cache


def is_admin_uploader(email: str) -> bool:
    normalized = email.lower().strip()
    return normalized in get_admin_allowlist()


async def authenticate_token(
    authorization: str | None = Header(None, alias="Authorization"),
) -> str:
    """
    Authenticate Supabase JWT token and return verified email.

    This only performs authentication (who are you?), not authorization (what can you do?).

    @param authorization: Authorization header value
    @return: Verified user email address
    @raises HTTPException: If token is missing or invalid
    """
    bypass_email = get_auth_bypass_email()
    if bypass_email:
        return bypass_email

    if not authorization:
        logger.warning("❌ Missing Authorization header")
        raise HTTPException(status_code=401, detail=AuthErrorMessages.MISSING_AUTH_HEADER)

    parts = authorization.split(" ")
    if len(parts) != BEARER_TOKEN_PARTS or parts[0].lower() != "bearer":
        logger.warning("❌ Invalid Authorization header format")
        raise HTTPException(status_code=401, detail=AuthErrorMessages.INVALID_AUTH_FORMAT)

    token = parts[1]

    try:
        supabase = supabase_client.get_supabase_client()
        response = supabase.auth.get_user(token)

        if not response.user:
            logger.warning("❌ Invalid or expired token")
            raise HTTPException(status_code=401, detail=AuthErrorMessages.INVALID_OR_EXPIRED_TOKEN)

        email = response.user.email
        if not email:
            logger.warning("❌ Token missing email claim")
            raise HTTPException(status_code=401, detail=AuthErrorMessages.TOKEN_MISSING_EMAIL)

        return email.lower().strip()

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Token verification failed: {e}", exc_info=True)
        raise HTTPException(status_code=401, detail=AuthErrorMessages.TOKEN_EXPIRED_SIGN_IN) from e


def authorize_upload(
    email: str,
) -> None:
    """
    Allow any authenticated user to upload.

    @param email: Authenticated user's email
    """
    _ = email


async def verify_upload_token(
    authorization: str | None = Header(None, alias="Authorization"),
) -> str:
    """
    Verify Supabase JWT token and check upload authorization.

    Combines authentication and authorization for backwards compatibility.
    """
    email = await authenticate_token(authorization)
    authorize_upload(email)
    return email


# Alias for backward compatibility
verify_firebase_token = verify_upload_token
