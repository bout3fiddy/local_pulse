"""Authentication configuration routes for admin analytics."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from apps.admin_platform.config import get_settings
from apps.shared.auth import get_auth_bypass_user
from apps.shared.settings import settings

router = APIRouter()


@router.get("/api/auth/config")
async def get_auth_config() -> dict[str, Any]:
    """Return Supabase auth config for admin analytics."""
    resolved = get_settings()
    bypass_user = get_auth_bypass_user()
    config: dict[str, Any] = {
        "provider": "supabase",
        "supabase_url": resolved.supabase_browser_url or resolved.supabase_url,
        "supabase_anon_key": resolved.supabase_publishable_key,
    }
    if bypass_user:
        config["auth_bypass"] = True
        config["auth_bypass_user"] = {"id": bypass_user["id"], "email": bypass_user["email"]}
        config["auth_bypass_token"] = settings.auth_bypass_token
    return config
