"""
Supabase client singleton for auth and database operations.

Uses service role key for backend operations (bypasses RLS).
"""

import logging
import urllib.parse
from typing import TYPE_CHECKING, Any

import httpx

from apps.shared.constants import DRAFT_SIGNED_URL_TTL_SECONDS
from apps.shared.path_utils import normalize_storage_key
from apps.shared.settings import settings

if TYPE_CHECKING:
    from supabase import Client

logger = logging.getLogger(__name__)

SUPABASE_STORAGE_TIMEOUT_SECONDS = 30.0
HTTP_NOT_FOUND = 404

_supabase_client: "Client | None" = None


def get_supabase_url() -> str:
    """Get Supabase URL from env or Secret Manager."""
    url = settings.supabase_url
    if not url:
        raise ValueError("SUPABASE_URL not found in environment or Secret Manager")
    return url


def get_supabase_secret_key() -> str:
    """Get Supabase service role key from env or Secret Manager."""
    key = settings.supabase_secret_key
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


def _build_storage_signed_url(base_url: str, signed_path: str) -> str:
    if signed_path.startswith(("http://", "https://")):
        return signed_path
    if signed_path.startswith("/object/"):
        return f"{base_url}/storage/v1{signed_path}"
    if signed_path.startswith("/"):
        return f"{base_url}{signed_path}"
    return f"{base_url}/storage/v1/{signed_path.lstrip('/')}"


async def create_signed_upload_storage_url(
    bucket: str,
    object_path: str,
    expires_in_seconds: int | None = None,
) -> dict[str, str]:
    """
    Create a signed upload URL for direct client uploads.

    Returns a dict with at least `upload_url`.
    """
    safe_path = normalize_storage_key(object_path)
    ttl_seconds = expires_in_seconds or DRAFT_SIGNED_URL_TTL_SECONDS
    base_url = get_supabase_url().rstrip("/")
    secret_key = get_supabase_secret_key()
    encoded_path = urllib.parse.quote(safe_path, safe="/")
    url = f"{base_url}/storage/v1/object/upload/sign/{bucket}/{encoded_path}"
    headers = {
        "apikey": secret_key,
        "Authorization": f"Bearer {secret_key}",
    }

    async with httpx.AsyncClient(timeout=SUPABASE_STORAGE_TIMEOUT_SECONDS) as client:
        response = await client.post(url, headers=headers, json={"expiresIn": ttl_seconds})

    response.raise_for_status()
    payload = response.json()
    signed_path = payload.get("signedURL") or payload.get("signedUrl") or payload.get("url")
    if not signed_path:
        raise ValueError(f"Supabase signed upload response missing URL field: {payload}")

    result = {"upload_url": _build_storage_signed_url(base_url, str(signed_path))}
    token = payload.get("token")
    if isinstance(token, str) and token:
        result["token"] = token
    path = payload.get("path")
    if isinstance(path, str) and path:
        result["path"] = path
    return result


async def upload_storage_object(
    bucket: str,
    object_path: str,
    content: bytes,
    content_type: str,
) -> None:
    safe_path = normalize_storage_key(object_path)
    base_url = get_supabase_url().rstrip("/")
    secret_key = get_supabase_secret_key()
    encoded_path = urllib.parse.quote(safe_path, safe="/")
    url = f"{base_url}/storage/v1/object/{bucket}/{encoded_path}"
    headers = {
        "apikey": secret_key,
        "Authorization": f"Bearer {secret_key}",
        "Content-Type": content_type,
        "x-upsert": "true",
    }

    async with httpx.AsyncClient(timeout=SUPABASE_STORAGE_TIMEOUT_SECONDS) as client:
        response = await client.post(url, headers=headers, content=content)

    response.raise_for_status()


async def delete_storage_object(
    bucket: str,
    object_path: str,
) -> None:
    safe_path = normalize_storage_key(object_path)
    base_url = get_supabase_url().rstrip("/")
    secret_key = get_supabase_secret_key()
    encoded_path = urllib.parse.quote(safe_path, safe="/")
    url = f"{base_url}/storage/v1/object/{bucket}/{encoded_path}"
    headers = {
        "apikey": secret_key,
        "Authorization": f"Bearer {secret_key}",
    }

    async with httpx.AsyncClient(timeout=SUPABASE_STORAGE_TIMEOUT_SECONDS) as client:
        response = await client.delete(url, headers=headers)

    response.raise_for_status()


async def get_storage_object_info(bucket: str, object_path: str) -> dict[str, Any]:
    """Fetch object metadata from Supabase Storage."""
    safe_path = normalize_storage_key(object_path)
    base_url = get_supabase_url().rstrip("/")
    secret_key = get_supabase_secret_key()
    encoded_path = urllib.parse.quote(safe_path, safe="/")
    url = f"{base_url}/storage/v1/object/info/{bucket}/{encoded_path}"
    headers = {
        "apikey": secret_key,
        "Authorization": f"Bearer {secret_key}",
    }

    async with httpx.AsyncClient(timeout=SUPABASE_STORAGE_TIMEOUT_SECONDS) as client:
        response = await client.get(url, headers=headers)

    if response.status_code == HTTP_NOT_FOUND:
        raise FileNotFoundError(f"Storage object not found: {bucket}/{safe_path}")
    response.raise_for_status()
    payload = response.json()
    if not isinstance(payload, dict):
        raise ValueError("Unexpected storage object info response shape")
    return payload


async def update_user_metadata(
    user_id: str,
    user_metadata: dict[str, Any],
) -> None:
    base_url = get_supabase_url().rstrip("/")
    secret_key = get_supabase_secret_key()
    url = f"{base_url}/auth/v1/admin/users/{user_id}"
    headers = {
        "apikey": secret_key,
        "Authorization": f"Bearer {secret_key}",
    }

    async with httpx.AsyncClient(timeout=SUPABASE_STORAGE_TIMEOUT_SECONDS) as client:
        response = await client.put(url, headers=headers, json={"user_metadata": user_metadata})

    response.raise_for_status()
