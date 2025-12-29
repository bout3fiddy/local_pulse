"""
Authentication and Authorization

Purpose:
    JWT token verification via Supabase and upload authorization.

@summary: Authentication and authorization dependencies
"""

import logging
import os

from fastapi import Header, HTTPException

from apps.ingestion.api.email_whitelist import EmailWhitelistService
from apps.shared.constants import BEARER_TOKEN_PARTS

logger = logging.getLogger(__name__)

# Global whitelist service instance
_email_whitelist_service = EmailWhitelistService()


def get_email_whitelist_service() -> EmailWhitelistService:
    """Dependency injection for EmailWhitelistService."""
    return _email_whitelist_service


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
    if not authorization:
        logger.warning("❌ Missing Authorization header")
        raise HTTPException(status_code=401, detail="Missing Authorization header")

    parts = authorization.split(" ")
    if len(parts) != BEARER_TOKEN_PARTS or parts[0].lower() != "bearer":
        logger.warning("❌ Invalid Authorization header format")
        raise HTTPException(
            status_code=401, detail="Invalid Authorization header format. Expected: Bearer <token>"
        )

    token = parts[1]

    try:
        from apps.shared.supabase_client import get_supabase_client

        supabase = get_supabase_client()
        response = supabase.auth.get_user(token)

        if not response.user:
            logger.warning("❌ Invalid or expired token")
            raise HTTPException(status_code=401, detail="Invalid or expired token")

        email = response.user.email
        if not email:
            logger.warning("❌ Token missing email claim")
            raise HTTPException(status_code=401, detail="Token missing email claim")

        return email.lower().strip()

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Token verification failed: {e}", exc_info=True)
        raise HTTPException(
            status_code=401, detail="Invalid or expired token. Please sign in again."
        ) from e


def authorize_upload(
    email: str,
    whitelist_service: EmailWhitelistService | None = None,
) -> None:
    """
    Check if authenticated user is authorized to upload.

    @param email: Authenticated user's email
    @param whitelist_service: Optional service override for testing
    @raises HTTPException: If user is not authorized
    """
    if os.getenv("LOCAL_MODE") == "true":
        return

    service = whitelist_service or _email_whitelist_service
    allowed_emails = service.get_allowed_emails()

    if not allowed_emails:
        logger.error("❌ No allowed emails configured - denying all uploads")
        raise HTTPException(
            status_code=403, detail="Upload feature is not configured. Contact administrator."
        )

    if email not in allowed_emails:
        logger.warning("❌ Upload denied: email not in whitelist")
        raise HTTPException(
            status_code=403, detail="Your email is not authorized to upload posters."
        )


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
