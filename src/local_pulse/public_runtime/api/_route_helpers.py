"""Shared route orchestration helpers for frontend API routes.

Centralizes db-pool checks, user-auth extraction, timed JSON response
envelopes, and cache-control header construction so that individual route
modules stay thin endpoint declarations.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from typing import Any, TypeVar

from fastapi import Header, HTTPException
from fastapi.responses import JSONResponse

from local_pulse.public_runtime.api.error_responses import raise_internal_error
from local_pulse.public_runtime.database import db
from local_pulse.public_runtime.utils.perf_logging import log_timing, log_timing_always, start_timer
from local_pulse.shared.auth import (
    extract_bearer_token,
    get_auth_bypass_user,
    require_email_claim,
    resolve_user_from_access_token,
)
from local_pulse.shared.auth_provider import AuthInfrastructureError
from local_pulse.shared.boundary_validators import BoundaryValidationError, validate_media_type
from local_pulse.shared.cli.token_settings import get_cli_token_settings
from local_pulse.shared.cli.tokens import (
    CLITokenAuthError,
    authenticate_cli_bearer_token,
    is_cli_plaintext_token,
)
from local_pulse.shared.error_messages import AuthErrorMessages
from local_pulse.shared.token_verifier import is_token_validation_error

logger = logging.getLogger(__name__)
T = TypeVar("T")


# ---------------------------------------------------------------------------
# DB pool guard
# ---------------------------------------------------------------------------


def require_db_pool() -> None:
    """Raise 500 if the database connection pool is not available."""
    if not db.pool:
        raise HTTPException(status_code=500, detail="Database unavailable")


def validate_media_type_or_400(value: str) -> str:
    """Validate a media type string or raise HTTP 400."""
    try:
        return validate_media_type(value)
    except BoundaryValidationError as exc:
        raise HTTPException(status_code=400, detail="Invalid media type") from exc


# ---------------------------------------------------------------------------
# Auth / user extraction
# ---------------------------------------------------------------------------


def require_user_email(user: dict) -> str:
    """Extract user email from auth payload or raise 401."""
    user_email = user.get("email")
    if not user_email:
        raise HTTPException(status_code=401, detail="Token missing email claim")
    return user_email


def require_user_id(user: dict) -> str:
    """Extract user id from auth payload or raise 401."""
    user_id = user.get("id")
    if not user_id:
        raise HTTPException(status_code=401, detail="Token missing user id")
    return user_id


async def _resolve_runtime_user_from_token(token: str) -> dict[str, Any]:
    if is_cli_plaintext_token(token):
        return await _resolve_cli_token_user(token)

    try:
        user = await resolve_user_from_access_token(token)
        email = require_email_claim(
            user.get("email"),
            missing_email_detail=AuthErrorMessages.TOKEN_MISSING_EMAIL,
        )
        user["email"] = email
        return user
    except HTTPException:
        raise
    except Exception as exc:
        if is_token_validation_error(exc):
            logger.warning("Auth verification failed: %s", exc, exc_info=True)
            raise HTTPException(status_code=401, detail="Authentication failed") from exc
        if isinstance(exc, AuthInfrastructureError):
            logger.error("Auth infrastructure error: %s", exc, exc_info=True)
            raise HTTPException(status_code=500, detail="Authentication unavailable") from exc
        logger.error("Auth infrastructure error: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Database unavailable") from exc


async def _resolve_cli_token_user(token: str) -> dict[str, Any]:
    """Authenticate a CLI token and return a user dict compatible with runtime routes."""
    pool = db.pool
    if not pool:
        raise HTTPException(status_code=500, detail="Database unavailable")
    token_settings = get_cli_token_settings()
    try:
        principal = await authenticate_cli_bearer_token(
            pool=pool,
            authorization=f"Bearer {token}",
            required_scope=token_settings.write_scope,
        )
    except CLITokenAuthError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    return {"id": principal.user_id, "email": principal.user_email}


async def get_current_runtime_user(
    authorization: str | None = Header(None, alias="Authorization"),
) -> dict[str, Any]:
    """Authenticate a frontend caller and resolve the internal UUID-backed user id."""
    bypass_user = get_auth_bypass_user()
    if bypass_user:
        return bypass_user

    token = extract_bearer_token(
        authorization,
        missing_auth_detail=AuthErrorMessages.MISSING_AUTH_HEADER,
        invalid_format_detail=AuthErrorMessages.INVALID_AUTH_FORMAT,
    )
    return await _resolve_runtime_user_from_token(token)


async def get_optional_runtime_user(
    authorization: str | None = Header(None, alias="Authorization"),
) -> dict[str, Any] | None:
    """Best-effort frontend auth that resolves internal UUID-backed user ids."""
    bypass_user = get_auth_bypass_user()
    if bypass_user:
        return bypass_user

    if not authorization:
        return None

    try:
        token = extract_bearer_token(
            authorization,
            missing_auth_detail=AuthErrorMessages.MISSING_AUTH_HEADER,
            invalid_format_detail=AuthErrorMessages.INVALID_AUTH_FORMAT,
        )
        return await _resolve_runtime_user_from_token(token)
    except HTTPException:
        return None


# ---------------------------------------------------------------------------
# Timed JSON response envelope
# ---------------------------------------------------------------------------


def json_with_cache(content: object, *, cache_control: str) -> JSONResponse:
    """Build a JSONResponse with a Cache-Control header."""
    return JSONResponse(content=content, headers={"Cache-Control": cache_control})


async def run_timed_json_route(
    *,
    fetch_data: Callable[[], Awaitable[T]],
    to_response: Callable[[T], JSONResponse],
    db_timing_label: str,
    total_timing_label: str,
    error_log_message: str,
    error_detail: str,
) -> JSONResponse:
    """Execute a fetch-then-serialize route with timing and error handling."""
    total_start = start_timer()
    try:
        db_start = start_timer()
        data = await fetch_data()
        log_timing(logger=logger, label=db_timing_label, start=db_start)
        response = to_response(data)
        log_timing_always(logger=logger, label=total_timing_label, start=total_start)
        return response
    except HTTPException:
        raise
    except Exception as exc:
        raise_internal_error(
            logger=logger,
            exc=exc,
            log_message=error_log_message,
            detail=error_detail,
        )
