"""
Authentication helper for frontend API endpoints.

Provides token verification for edit endpoints.
Supports both web JWTs and CLI tokens (``lp_cli_*``).
"""

import logging

from fastapi import Header, HTTPException

from local_pulse.public_runtime.database import db
from local_pulse.shared.auth import (
    extract_bearer_token,
    get_current_user,
    normalize_email_claim,
    require_email_claim,
)
from local_pulse.shared.cli.token_settings import get_cli_token_settings
from local_pulse.shared.cli.tokens import (
    CLITokenAuthError,
    authenticate_cli_bearer_token,
    is_cli_plaintext_token,
)

logger = logging.getLogger(__name__)


async def _resolve_cli_email(authorization: str) -> str:
    """Authenticate a CLI bearer token and return the owner's email."""
    pool = db.pool
    if not pool:
        raise HTTPException(status_code=500, detail="Database unavailable")
    settings = get_cli_token_settings()
    principal = await authenticate_cli_bearer_token(
        pool=pool,
        authorization=authorization,
        required_scope=settings.write_scope,
    )
    return principal.user_email


async def verify_auth_token(
    authorization: str | None = Header(None, alias="Authorization"),
) -> str:
    """Verify a web JWT or CLI token and return user email.

    Accepts ``Authorization: Bearer <jwt>`` (web sessions) and
    ``Authorization: Bearer lp_cli_<id>_<secret>`` (CLI tokens).
    Returns the verified email string for use in edit endpoints.
    """
    if not authorization:
        raise HTTPException(status_code=401, detail="Missing Authorization header")

    try:
        token = extract_bearer_token(authorization)

        if is_cli_plaintext_token(token):
            return await _resolve_cli_email(authorization)

        user = await get_current_user(authorization)
        return require_email_claim(
            user.get("email"), missing_email_detail="Token missing email claim"
        )
    except HTTPException:
        raise
    except CLITokenAuthError as e:
        raise HTTPException(status_code=401, detail=str(e)) from e
    except Exception as e:
        logger.error("Token verification failed: %s", e)
        raise HTTPException(
            status_code=401, detail="Invalid or expired token. Please sign in again."
        ) from e


async def get_optional_user_email(
    authorization: str | None = Header(None, alias="Authorization"),
) -> str | None:
    """Best-effort auth that returns None when token is missing or invalid.

    Supports both web JWTs and CLI tokens.
    Used for endpoints that are public but may reveal additional data to owners.
    """
    if not authorization:
        return None

    try:
        token = extract_bearer_token(authorization)

        if is_cli_plaintext_token(token):
            return await _resolve_cli_email(authorization)

        user = await get_current_user(authorization)
        return normalize_email_claim(user.get("email"))
    except HTTPException as exc:
        logger.info("Optional auth rejected token: %s", exc.detail)
        return None
    except Exception as exc:
        logger.error("Optional auth backend failed unexpectedly: %s", exc, exc_info=True)
        return None
