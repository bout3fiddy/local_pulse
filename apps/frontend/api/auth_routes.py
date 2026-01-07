"""Authentication configuration routes."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from apps.frontend.config import get_supabase_anon_key, get_supabase_browser_url
from apps.shared.auth import get_auth_bypass_user
from apps.shared.settings import settings

router = APIRouter()


@router.get("/api/auth/config")
async def get_auth_config() -> dict[str, Any]:
    """
    Get authentication configuration for frontend.

    Returns Supabase auth configuration.
    """
    bypass_user = get_auth_bypass_user()
    config: dict[str, Any] = {
        "provider": "supabase",
        "supabase_url": get_supabase_browser_url(),
        "supabase_anon_key": get_supabase_anon_key(),
    }
    if bypass_user:
        config["auth_bypass"] = True
        config["auth_bypass_user"] = {"id": bypass_user["id"], "email": bypass_user["email"]}
        config["auth_bypass_token"] = settings.auth_bypass_token
    return config
