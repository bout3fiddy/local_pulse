"""
Authentication helper for frontend API endpoints.

Provides token verification for edit endpoints.
"""

import logging

from fastapi import Header, HTTPException

from apps.shared.auth import get_current_user

logger = logging.getLogger(__name__)


def _normalize_email(email: object) -> str | None:
    if not isinstance(email, str):
        return None
    normalized = email.lower().strip()
    return normalized or None


async def verify_auth_token(
    authorization: str | None = Header(None, alias="Authorization"),
) -> str:
    """
    Verify Supabase JWT token and return user email.

    Reuses logic from apps/shared/auth.py but returns email string directly
    for use in edit endpoints.

    @type authorization: Optional[str]
    @param authorization: Authorization header (Bearer token)

    @rtype: str
    @return: Verified user email address

    @raises HTTPException: 401 if not authenticated
    """
    if not authorization:
        raise HTTPException(status_code=401, detail="Missing Authorization header")

    try:
        user = await get_current_user(authorization)
        email = _normalize_email(user.get("email"))
        if not email:
            raise HTTPException(status_code=401, detail="Token missing email claim")
        return email
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Token verification failed: {e}")
        raise HTTPException(
            status_code=401, detail="Invalid or expired token. Please sign in again."
        ) from e


async def get_optional_user_email(
    authorization: str | None = Header(None, alias="Authorization"),
) -> str | None:
    """
    Best-effort auth that returns None when token is missing or invalid.

    Used for endpoints that are public but may reveal additional data to owners.
    """
    if not authorization:
        return None

    try:
        user = await get_current_user(authorization)
        return _normalize_email(user.get("email"))
    except HTTPException as exc:
        logger.info("Optional auth rejected token: %s", exc.detail)
        return None
    except Exception as exc:
        logger.error("Optional auth backend failed unexpectedly: %s", exc, exc_info=True)
        raise HTTPException(status_code=503, detail="Optional authentication unavailable") from exc
