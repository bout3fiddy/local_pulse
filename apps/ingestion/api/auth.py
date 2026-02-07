"""
Authentication and Authorization

Purpose:
    JWT token verification via Supabase and upload authorization.

@summary: Authentication and authorization dependencies
"""

import logging

from fastapi import Header, HTTPException

from apps.shared import supabase_client
from apps.shared.auth import get_auth_bypass_email
from apps.shared.constants import BEARER_TOKEN_PARTS
from apps.shared.error_messages import AuthErrorMessages

logger = logging.getLogger(__name__)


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
    # Fast, local validation before calling Supabase. Supabase access tokens are JWTs (3 segments).
    jwt_segment_count = 3
    if len(token.split(".")) != jwt_segment_count:
        # This is client input, not a server-side auth outage, so keep it at warning level.
        logger.warning("❌ Token verification failed: token is malformed (not a JWT)")
        raise HTTPException(status_code=401, detail=AuthErrorMessages.INVALID_OR_EXPIRED_TOKEN)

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
