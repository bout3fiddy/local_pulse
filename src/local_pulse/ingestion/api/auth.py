"""
Authentication and Authorization

Purpose:
    JWT token verification via WorkOS and upload authorization.

@summary: Authentication and authorization dependencies
"""

import logging

from fastapi import Header

from local_pulse.shared.auth import authenticate_user_email
from local_pulse.shared.email_allowlist import require_allowed_email

logger = logging.getLogger(__name__)


async def authenticate_token(
    authorization: str | None = Header(None, alias="Authorization"),
) -> str:
    """
    Authenticate WorkOS JWT token and return verified email.

    This only performs authentication (who are you?), not authorization (what can you do?).

    @param authorization: Authorization header value
    @return: Verified user email address
    @raises HTTPException: If token is missing or invalid
    """
    return await authenticate_user_email(
        authorization,
        allow_case_insensitive_scheme=True,
    )


async def verify_upload_token(
    authorization: str | None = Header(None, alias="Authorization"),
) -> str:
    """Authenticate the caller and enforce the upload allowlist."""
    email = await authenticate_token(authorization)
    return authorize_upload(email)


def authorize_upload(
    email: str,
) -> str:
    """
    Restrict uploads to an explicit authenticated email allowlist.

    @param email: Authenticated user's email
    """
    return require_allowed_email(email)
