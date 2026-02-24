"""Authentication configuration routes."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from apps.frontend.config import get_auth_config_values
from apps.shared.auth import get_auth_bypass_user
from apps.shared.auth_config import build_auth_config_payload
from apps.shared.settings import settings

router = APIRouter()


@router.get("/api/auth/config")
async def get_auth_config() -> dict[str, Any]:
    """
    Get authentication configuration for frontend.

    Returns Supabase auth configuration.
    """
    return build_auth_config_payload(
        values=get_auth_config_values(),
        bypass_user=get_auth_bypass_user(),
        bypass_token=settings.auth_bypass_token,
    )
