"""
Supabase client singleton for auth and database operations.

Uses service role key for backend operations (bypasses RLS).
"""

import logging
from typing import TYPE_CHECKING

from apps.shared.gcp_secrets import get_secret

if TYPE_CHECKING:
    from supabase import Client

logger = logging.getLogger(__name__)

_supabase_client: "Client | None" = None


def get_supabase_url() -> str:
    """Get Supabase URL from env or Secret Manager."""
    url = get_secret("SUPABASE_URL")
    if not url:
        raise ValueError("SUPABASE_URL not found in environment or Secret Manager")
    return url


def get_supabase_secret_key() -> str:
    """Get Supabase service role key from env or Secret Manager."""
    key = get_secret("SUPABASE_SECRET_KEY")
    if not key:
        raise ValueError("SUPABASE_SECRET_KEY not found in environment or Secret Manager")
    return key


def get_supabase_client() -> "Client":
    """Get or create Supabase client singleton."""
    global _supabase_client

    if _supabase_client is not None:
        return _supabase_client

    url = get_supabase_url()
    key = get_supabase_secret_key()

    from supabase import create_client

    _supabase_client = create_client(url, key)

    logger.info(f"Supabase client initialized: {url}")

    return _supabase_client
