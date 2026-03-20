"""Helpers for authenticated email allowlists.

Access policy:
  - Unset / empty  → 503 (feature not configured, fail-closed)
  - "*"            → open access for all authenticated users
  - "a@b.com,c@d"  → only listed emails allowed
"""

from __future__ import annotations

from fastapi import HTTPException

from local_pulse.shared.error_messages import AuthErrorMessages
from local_pulse.shared.settings import settings

_WILDCARD = "*"


def _parse_allowed_emails(raw_allowlist: str | None = None) -> set[str]:
    raw = raw_allowlist if raw_allowlist is not None else settings.upload_allowed_emails
    if not raw:
        return set()
    return {entry.strip().lower() for entry in raw.split(",") if entry and entry.strip()}


def require_allowed_email(
    email: str,
    *,
    raw_allowlist: str | None = None,
    forbidden_detail: str = "Upload access is not enabled for this account",
) -> str:
    allowed_emails = _parse_allowed_emails(raw_allowlist)
    normalized_email = email.strip().lower()

    # Not configured → fail-closed
    if not allowed_emails:
        raise HTTPException(status_code=503, detail=AuthErrorMessages.UPLOAD_NOT_CONFIGURED)

    # Explicit wildcard → open access for all authenticated users
    if _WILDCARD in allowed_emails:
        return normalized_email

    if normalized_email not in allowed_emails:
        raise HTTPException(status_code=403, detail=forbidden_detail)
    return normalized_email
