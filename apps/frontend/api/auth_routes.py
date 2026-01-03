"""Authentication configuration routes."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from apps.frontend.config import get_supabase_anon_key, get_supabase_browser_url

router = APIRouter()


@router.get("/api/auth/config")
async def get_auth_config() -> dict[str, Any]:
    """
    Get authentication configuration for frontend.

    Returns Supabase auth configuration.
    """
    return {
        "provider": "supabase",
        "supabase_url": get_supabase_browser_url(),
        "supabase_anon_key": get_supabase_anon_key(),
    }
