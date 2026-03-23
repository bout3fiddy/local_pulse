"""Authentication configuration and OAuth callback routes."""

import logging
import re
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request, Response
from fastapi.responses import RedirectResponse
from workos import WorkOSClient

from local_pulse.public_runtime.config import get_auth_config_values
from local_pulse.shared.auth import get_auth_bypass_user, resolve_user_from_access_token
from local_pulse.shared.auth_config import build_auth_config_payload
from local_pulse.shared.settings import settings
from local_pulse.shared.workos_auth import is_workos_token_validation_error, verify_workos_token

logger = logging.getLogger(__name__)
router = APIRouter()

_SESSION_COOKIE_NAME = "wos-session"
_SESSION_COOKIE_MAX_AGE = 60 * 60 * 24 * 7  # 7 days
_workos_client: WorkOSClient | None = None
_ALLOWED_POST_AUTH_EXACT_PATHS = {
    "/",
    "/about",
    "/dev",
    "/mcp-api",
    "/privacy",
    "/terms",
}
_ALLOWED_POST_AUTH_PATTERNS = (
    re.compile(r"^/cities/[^/?#]+/?$"),
    re.compile(r"^/events/e/[^/?#]+/?$"),
    re.compile(r"^/events/[^/?#]+/e/[^/?#]+/?$"),
)


class SessionRefreshServerError(RuntimeError):
    """Raised when the server cannot safely complete a session refresh."""


def _unseal_session_payload(session: Any, sealed_session: str) -> dict[str, Any]:
    """Unseal a WorkOS session cookie payload for manual refresh fallback."""
    if not settings.workos_cookie_password:
        raise SessionRefreshServerError(
            "WORKOS_COOKIE_PASSWORD is required to unseal WorkOS sessions"
        )

    unseal_data = getattr(session, "unseal_data", None)
    if not callable(unseal_data):
        raise SessionRefreshServerError("Loaded WorkOS session cannot unseal session data")

    payload = unseal_data(sealed_session, settings.workos_cookie_password)
    if not isinstance(payload, dict):
        raise SessionRefreshServerError("Unsealed WorkOS session payload is invalid")
    return payload


def _get_workos_client() -> WorkOSClient:
    global _workos_client
    if _workos_client is None:
        _workos_client = WorkOSClient(
            api_key=settings.workos_api_key,
            client_id=settings.workos_client_id,
        )
    return _workos_client


def _sanitize_post_auth_redirect(redirect_url: str | None) -> str:
    """Allow only routable public frontend paths after login."""
    if not redirect_url:
        return "/"
    if not redirect_url.startswith("/") or redirect_url.startswith("//"):
        return "/"

    path_only = redirect_url.split("?", 1)[0].split("#", 1)[0] or "/"
    normalized_path = path_only[:-1] if path_only != "/" and path_only.endswith("/") else path_only
    if normalized_path in _ALLOWED_POST_AUTH_EXACT_PATHS:
        return redirect_url
    if any(pattern.fullmatch(path_only) for pattern in _ALLOWED_POST_AUTH_PATTERNS):
        return redirect_url
    return "/"


def _set_session_cookie(response: Response, sealed_session: str) -> None:
    """Set the encrypted session cookie on a response."""
    response.set_cookie(
        key=_SESSION_COOKIE_NAME,
        value=sealed_session,
        path="/",
        httponly=True,
        secure=True,
        samesite="lax",
        max_age=_SESSION_COOKIE_MAX_AGE,
    )


def _clear_session_cookie(response: Response) -> None:
    """Remove the sealed session cookie from the response."""
    response.delete_cookie(_SESSION_COOKIE_NAME, path="/")


def _unauthenticated_refresh_response() -> Response:
    """Return a no-content refresh response for anonymous/expired sessions."""
    response = Response(status_code=204)
    _clear_session_cookie(response)
    return response


def _extract_refresh_access_token(session: Any, refresh_result: Any) -> str:
    """
    Resolve the refreshed WorkOS access token across SDK response shapes.

    Recent workos-python releases return a sealed-session refresh payload without
    exposing `access_token` on the top-level result. Older responses included it.
    """
    access_token = getattr(refresh_result, "access_token", None)
    if isinstance(access_token, str) and access_token.strip():
        return access_token

    sealed_session = _extract_refresh_sealed_session(refresh_result)
    session_payload = _unseal_session_payload(session, sealed_session)
    resolved_access_token = session_payload.get("access_token")
    if not isinstance(resolved_access_token, str) or not resolved_access_token.strip():
        raise SessionRefreshServerError("Refreshed sealed session missing access_token")
    return resolved_access_token


def _extract_refresh_sealed_session(refresh_result: Any) -> str:
    """Resolve the refreshed sealed session across WorkOS response shapes."""
    sealed_session = getattr(refresh_result, "sealed_session", None)
    if not isinstance(sealed_session, str) or not sealed_session.strip():
        raise SessionRefreshServerError("Refresh result missing sealed session")
    return sealed_session


def _extract_refresh_token(session: Any, sealed_session: str) -> str:
    """Resolve the refresh token from a sealed WorkOS session cookie."""
    session_payload = _unseal_session_payload(session, sealed_session)
    refresh_token = session_payload.get("refresh_token")
    if not isinstance(refresh_token, str) or not refresh_token.strip():
        raise SessionRefreshServerError("Sealed session missing refresh_token")
    return refresh_token


def _refresh_session_via_refresh_token(
    *,
    workos: WorkOSClient,
    session: Any,
    sealed_session: str,
) -> Any:
    """Fallback refresh flow for SDK versions that fail inside Session.refresh()."""
    refresh_token = _extract_refresh_token(session, sealed_session)
    return workos.user_management.authenticate_with_refresh_token(
        refresh_token=refresh_token,
        session={
            "seal_session": True,
            "cookie_password": settings.workos_cookie_password,
        },
    )


def _serialize_refresh_user_timestamp(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        return value
    isoformat = getattr(value, "isoformat", None)
    if callable(isoformat):
        return isoformat()
    return None


async def _resolve_refresh_user(
    access_token: str,
    *,
    fallback_email: str | None = None,
) -> dict[str, Any]:
    """
    Resolve the frontend auth user after refresh.

    Prefer the internal user mapping, but fall back to verified WorkOS claims when
    downstream user-resolution infrastructure is temporarily unavailable. This keeps
    a successfully refreshed session usable instead of turning it into a broken
    login state.
    """
    try:
        return await resolve_user_from_access_token(access_token, fallback_email=fallback_email)
    except HTTPException:
        raise
    except Exception as exc:
        if is_workos_token_validation_error(exc):
            raise
        logger.warning(
            "Refresh user resolution failed; falling back to WorkOS claims: %s",
            exc,
            exc_info=True,
        )
        fallback_user = await verify_workos_token(access_token)
        # The fallback token verifier only knows the WorkOS subject, not the
        # internal UUID-backed user id expected by the frontend runtime.
        fallback_user = {**fallback_user, "id": ""}
        if fallback_email and not fallback_user.get("email"):
            fallback_user = {**fallback_user, "email": fallback_email}
        return fallback_user


@router.get("/api/auth/config")
async def get_auth_config(request: Request) -> dict[str, Any]:
    """
    Get authentication configuration for frontend.

    Returns WorkOS auth configuration.
    """
    return build_auth_config_payload(
        values=get_auth_config_values(),
        bypass_user=get_auth_bypass_user(),
        bypass_token=settings.auth_bypass_token,
        session_cookie_present=bool(request.cookies.get(_SESSION_COOKIE_NAME)),
    )


@router.get("/auth/callback")
async def auth_callback(
    code: str = Query(...),
    state: str | None = Query(None),
) -> Response:
    """Handle WorkOS OAuth callback: exchange code for session."""
    try:
        workos = _get_workos_client()
        auth_response = workos.user_management.authenticate_with_code(
            code=code,
            session={
                "seal_session": True,
                "cookie_password": settings.workos_cookie_password,
            },
        )
        redirect_url = _sanitize_post_auth_redirect(state)
        response = RedirectResponse(url=redirect_url, status_code=302)
        _set_session_cookie(response, auth_response.sealed_session)
        return response
    except Exception as exc:
        logger.error("Auth callback failed: %s", exc)
        return RedirectResponse(url="/?auth_error=1", status_code=302)


@router.get("/auth/logout")
async def auth_logout(
    request: Request,
) -> Response:
    """Log out: clear session cookie and redirect to WorkOS logout."""
    workos = _get_workos_client()
    cookie = request.cookies.get(_SESSION_COOKIE_NAME)
    redirect_url = "/"
    if cookie and settings.workos_cookie_password:
        try:
            session = workos.user_management.load_sealed_session(
                sealed_session=cookie,
                cookie_password=settings.workos_cookie_password,
            )
            redirect_url = session.get_logout_url(
                return_to=settings.site_url,
            )
        except Exception as exc:
            logger.warning("Auth logout fallback to local redirect: %s", exc, exc_info=True)
    response = RedirectResponse(url=redirect_url, status_code=302)
    _clear_session_cookie(response)
    return response


@router.post("/auth/refresh", response_model=None)
async def auth_refresh(request: Request, response: Response) -> Response | dict[str, Any]:
    """Refresh the WorkOS session and return a new access token."""
    cookie = request.cookies.get(_SESSION_COOKIE_NAME)
    if not cookie:
        return _unauthenticated_refresh_response()
    if not settings.workos_cookie_password:
        logger.error("Session refresh unavailable: WORKOS_COOKIE_PASSWORD is not configured")
        raise HTTPException(status_code=500, detail="Session refresh unavailable")

    workos = _get_workos_client()
    try:
        session = workos.user_management.load_sealed_session(
            sealed_session=cookie,
            cookie_password=settings.workos_cookie_password,
        )
    except HTTPException:
        raise
    except Exception as exc:
        logger.info("Session refresh treated as signed-out state: %s", exc)
        return _unauthenticated_refresh_response()

    result: Any
    fallback_to_manual_refresh = False
    try:
        result = session.refresh()
        if not result.authenticated:
            fallback_reason = getattr(result, "reason", None)
            fallback_to_manual_refresh = isinstance(fallback_reason, str) and bool(
                fallback_reason.strip()
            )
            if not fallback_to_manual_refresh:
                return _unauthenticated_refresh_response()
    except HTTPException:
        raise
    except Exception as exc:
        logger.warning("Session.refresh() failed; retrying via refresh token: %s", exc)
        fallback_to_manual_refresh = True
        result = None

    if fallback_to_manual_refresh:
        try:
            result = _refresh_session_via_refresh_token(
                workos=workos,
                session=session,
                sealed_session=cookie,
            )
        except HTTPException:
            raise
        except SessionRefreshServerError as exc:
            logger.error("Session refresh unavailable: %s", exc, exc_info=True)
            raise HTTPException(status_code=500, detail="Session refresh unavailable") from exc
        except Exception as exc:
            logger.info("Manual session refresh treated as signed-out state: %s", exc)
            return _unauthenticated_refresh_response()

    try:
        access_token = _extract_refresh_access_token(session, result)
        refreshed_sealed_session = _extract_refresh_sealed_session(result)
    except SessionRefreshServerError as exc:
        logger.error("Session refresh unavailable: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Session refresh unavailable") from exc

    refreshed_user = getattr(result, "user", None)
    refreshed_user_email = getattr(refreshed_user, "email", None)
    try:
        resolved_user = await _resolve_refresh_user(
            access_token,
            fallback_email=refreshed_user_email,
        )
    except HTTPException:
        raise
    except Exception as exc:
        if is_workos_token_validation_error(exc):
            logger.info("Refreshed access token invalid; treating session as signed out: %s", exc)
            return _unauthenticated_refresh_response()
        logger.error("Session refresh unavailable: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Session refresh unavailable") from exc
    _set_session_cookie(response, refreshed_sealed_session)
    return {
        "access_token": access_token,
        "expires_in": 300,
        "user": {
            "id": str(resolved_user.get("id") or ""),
            "email": str(resolved_user.get("email") or ""),
            "created_at": _serialize_refresh_user_timestamp(
                getattr(refreshed_user, "created_at", None)
            ),
            "last_sign_in_at": _serialize_refresh_user_timestamp(
                getattr(refreshed_user, "last_sign_in_at", None)
            ),
        },
    }
