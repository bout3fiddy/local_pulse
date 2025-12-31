"""
Supabase client singleton for auth and database operations.

Uses service role key for backend operations (bypasses RLS).
"""

import logging
import urllib.parse
from typing import TYPE_CHECKING

import httpx

from apps.shared.constants import DRAFT_SIGNED_URL_TTL_SECONDS
from apps.shared.gcp_secrets import get_secret
from apps.shared.path_utils import normalize_storage_key

if TYPE_CHECKING:
    from supabase import Client

logger = logging.getLogger(__name__)

SUPABASE_STORAGE_TIMEOUT_SECONDS = 30.0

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


async def create_signed_storage_url(
    bucket: str,
    object_path: str,
    expires_in_seconds: int | None = None,
) -> str:
    safe_path = normalize_storage_key(object_path)
    ttl_seconds = expires_in_seconds or DRAFT_SIGNED_URL_TTL_SECONDS
    base_url = get_supabase_url().rstrip("/")
    secret_key = get_supabase_secret_key()
    encoded_path = urllib.parse.quote(safe_path, safe="/")
    url = f"{base_url}/storage/v1/object/sign/{bucket}/{encoded_path}"
    headers = {
        "apikey": secret_key,
        "Authorization": f"Bearer {secret_key}",
    }

    async with httpx.AsyncClient(timeout=SUPABASE_STORAGE_TIMEOUT_SECONDS) as client:
        response = await client.post(url, headers=headers, json={"expiresIn": ttl_seconds})

    response.raise_for_status()
    payload = response.json()
    # Supabase returns "signedURL" (capital URL), not "signedUrl"
    signed_path = payload.get("signedURL")
    if not signed_path:
        raise ValueError(f"Supabase signed URL response missing signedURL: {payload}")
    # signedURL is a relative path, prepend base URL
    return f"{base_url}/storage/v1{signed_path}"
