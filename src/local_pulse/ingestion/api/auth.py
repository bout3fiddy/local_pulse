"""
Authentication and Authorization

Purpose:
    JWT token verification via WorkOS and upload authorization.

@summary: Authentication and authorization dependencies
"""

import logging

from asyncpg import Pool
from fastapi import Depends, Header, HTTPException

from local_pulse.ingestion.api.state import get_db_pool
from local_pulse.shared.auth import authenticate_user_email
from local_pulse.shared.cli.token_settings import get_cli_token_settings
from local_pulse.shared.cli.tokens import (
    TOKEN_PREFIX,
    CLITokenAuthError,
    authenticate_cli_bearer_token,
)
from local_pulse.shared.email_allowlist import require_allowed_email

logger = logging.getLogger(__name__)
_AUTH_HEADER_PARTS = 2


def _is_cli_bearer_token(authorization: str | None) -> bool:
    if not authorization:
        return False
    parts = authorization.strip().split(" ", 1)
    if len(parts) != _AUTH_HEADER_PARTS or parts[0].lower() != "bearer":
        return False
    return parts[1].strip().startswith(f"{TOKEN_PREFIX}_")


async def _authenticate_cli_token(authorization: str | None, *, db_pool: Pool) -> str:
    token_settings = get_cli_token_settings()
    try:
        principal = await authenticate_cli_bearer_token(
            pool=db_pool,
            authorization=authorization,
            required_scope=token_settings.write_scope,
        )
    except CLITokenAuthError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    return principal.user_email


async def authenticate_token(
    authorization: str | None = Header(None, alias="Authorization"),
    db_pool: Pool | None = Depends(get_db_pool),  # noqa: B008
) -> str:
    """
    Authenticate WorkOS JWT token and return verified email.

    This only performs authentication (who are you?), not authorization (what can you do?).

    @param authorization: Authorization header value
    @return: Verified user email address
    @raises HTTPException: If token is missing or invalid
    """
    if _is_cli_bearer_token(authorization):
        if db_pool is None:
            raise HTTPException(status_code=500, detail="Database unavailable")
        return await _authenticate_cli_token(authorization, db_pool=db_pool)
    return await authenticate_user_email(
        authorization,
        allow_case_insensitive_scheme=True,
    )


async def verify_upload_token(
    authorization: str | None = Header(None, alias="Authorization"),
    db_pool: Pool | None = Depends(get_db_pool),  # noqa: B008
) -> str:
    """Authenticate the caller and enforce the upload allowlist."""
    email = await authenticate_token(authorization, db_pool)
    return authorize_upload(email)


def authorize_upload(
    email: str,
) -> str:
    """
    Restrict uploads to an explicit authenticated email allowlist.

    @param email: Authenticated user's email
    """
    return require_allowed_email(email)
