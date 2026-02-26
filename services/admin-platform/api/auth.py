"""Admin auth dependencies."""

from __future__ import annotations

import logging

from fastapi import Header, HTTPException

from local_pulse.shared.auth import get_current_user, normalize_email_claim
from local_pulse.shared.settings import settings

logger = logging.getLogger(__name__)


async def require_admin_user(
    authorization: str | None = Header(None, alias="Authorization"),
) -> dict:
    user = await get_current_user(authorization)
    email = normalize_email_claim(user.get("email")) or ""

    if settings.local_mode and settings.auth_bypass:
        return user

    if not settings.analytics_admin_emails:
        logger.error("Admin allowlist is empty; denying access")
        raise HTTPException(status_code=403, detail="Admin access required")

    if not email or email not in settings.analytics_admin_emails:
        logger.warning("Admin access denied for email=%s", email)
        raise HTTPException(status_code=403, detail="Admin access required")

    return user
