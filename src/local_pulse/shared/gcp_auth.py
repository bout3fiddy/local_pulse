"""Google Cloud authentication helpers (ADC-first)."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Sequence

from google.auth import default
from google.auth.transport.requests import Request

logger = logging.getLogger(__name__)

AUTHORIZATION_HEADER = "Authorization"


def build_authorization_header(token: str, *, scheme: str = "Bearer") -> dict[str, str]:
    """
    Build a standard Authorization header for outbound HTTP calls.

    Empty/whitespace-only tokens return an empty dict to allow optional-auth flows.
    """
    normalized_token = token.strip()
    if not normalized_token:
        return {}
    return {AUTHORIZATION_HEADER: f"{scheme} {normalized_token}"}


def _sync_access_token(scopes: Sequence[str]) -> str:
    credentials, _ = default(scopes=list(scopes))
    credentials.refresh(Request())
    token = getattr(credentials, "token", None)
    if not token:
        raise RuntimeError("Google credentials did not return an access token")
    return token


async def get_access_token(scopes: Sequence[str]) -> str:
    """Return an OAuth2 access token using ADC (async wrapper)."""
    return await asyncio.to_thread(_sync_access_token, scopes)


def build_auth_headers(token: str, quota_project: str | None = None) -> dict[str, str]:
    """Build auth headers for Google APIs, optionally setting a quota project."""
    headers = build_authorization_header(token)
    headers["Content-Type"] = "application/json"
    if quota_project:
        headers["X-Goog-User-Project"] = quota_project
    return headers
