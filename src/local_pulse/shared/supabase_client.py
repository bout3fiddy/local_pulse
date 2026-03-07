"""
Supabase client singleton for auth and database operations.

Uses service role key for backend operations (bypasses RLS).
"""

import logging
import urllib.parse
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import httpx

from local_pulse.shared.path_utils import normalize_storage_key
from local_pulse.shared.settings import settings
from local_pulse.shared.status_constants import DRAFT_SIGNED_URL_TTL_SECONDS

if TYPE_CHECKING:
    from supabase import Client

logger = logging.getLogger(__name__)

SUPABASE_STORAGE_TIMEOUT_SECONDS = 30.0
HTTP_NOT_FOUND = 404

_supabase_client: "Client | None" = None


@dataclass(frozen=True)
class SupabaseStorageObjectRef:
    """Normalized storage path + URL pair for one storage object request."""

    safe_path: str
    url: str


class SupabaseStorageClient:
    """Shared primitives for Supabase storage request assembly and dispatch."""

    def __init__(self, *, base_url: str, secret_key: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.secret_key = secret_key

    @classmethod
    def from_settings(cls) -> "SupabaseStorageClient":
        return cls(
            base_url=get_supabase_url(),
            secret_key=get_supabase_secret_key(),
        )

    def auth_headers(
        self,
        *,
        content_type: str | None = None,
        upsert: bool = False,
    ) -> dict[str, str]:
        headers = {
            "apikey": self.secret_key,
            "Authorization": f"Bearer {self.secret_key}",
        }
        if content_type:
            headers["Content-Type"] = content_type
        if upsert:
            headers["x-upsert"] = "true"
        return headers

    def storage_object_ref(
        self,
        *,
        route_prefix: str,
        bucket: str,
        object_path: str,
    ) -> SupabaseStorageObjectRef:
        safe_path = normalize_storage_key(object_path)
        encoded_path = urllib.parse.quote(safe_path, safe="/")
        return SupabaseStorageObjectRef(
            safe_path=safe_path,
            url=f"{self.base_url}/storage/v1/{route_prefix}/{bucket}/{encoded_path}",
        )

    def admin_user_url(self, user_id: str) -> str:
        return f"{self.base_url}/auth/v1/admin/users/{user_id}"

    async def dispatch(
        self,
        *,
        method: str,
        url: str,
        headers: dict[str, str],
        json_payload: dict[str, Any] | None = None,
        content: bytes | None = None,
    ) -> Any:
        request_method = method.lower()
        async with httpx.AsyncClient(timeout=SUPABASE_STORAGE_TIMEOUT_SECONDS) as client:
            request = getattr(client, request_method)
            request_kwargs: dict[str, Any] = {"headers": headers}
            if json_payload is not None:
                request_kwargs["json"] = json_payload
            if content is not None:
                request_kwargs["content"] = content
            return await request(url, **request_kwargs)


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
    storage_client = _build_storage_client()
    ttl_seconds = expires_in_seconds or DRAFT_SIGNED_URL_TTL_SECONDS
    object_ref = storage_client.storage_object_ref(
        route_prefix="object/sign",
        bucket=bucket,
        object_path=object_path,
    )
    response = await storage_client.dispatch(
        method="post",
        url=object_ref.url,
        headers=storage_client.auth_headers(),
        json_payload={"expiresIn": ttl_seconds},
    )

    response.raise_for_status()
    payload = response.json()
    # Supabase returns "signedURL" (capital URL), not "signedUrl"
    signed_path = payload.get("signedURL")
    if not signed_path:
        raise ValueError(f"Supabase signed URL response missing signedURL: {payload}")
    # signedURL is a relative path, prepend base URL
    return f"{storage_client.base_url}/storage/v1{signed_path}"


def _build_storage_signed_url(base_url: str, signed_path: str) -> str:
    if signed_path.startswith(("http://", "https://")):
        return signed_path
    if signed_path.startswith("/object/"):
        return f"{base_url}/storage/v1{signed_path}"
    if signed_path.startswith("/"):
        return f"{base_url}{signed_path}"
    return f"{base_url}/storage/v1/{signed_path.lstrip('/')}"


def _build_storage_client() -> SupabaseStorageClient:
    return SupabaseStorageClient.from_settings()


async def create_signed_upload_storage_url(
    bucket: str,
    object_path: str,
    expires_in_seconds: int | None = None,
) -> dict[str, str]:
    """
    Create a signed upload URL for direct client uploads.

    Returns a dict with at least `upload_url`.
    """
    storage_client = _build_storage_client()
    ttl_seconds = expires_in_seconds or DRAFT_SIGNED_URL_TTL_SECONDS
    object_ref = storage_client.storage_object_ref(
        route_prefix="object/upload/sign",
        bucket=bucket,
        object_path=object_path,
    )
    response = await storage_client.dispatch(
        method="post",
        url=object_ref.url,
        headers=storage_client.auth_headers(),
        json_payload={"expiresIn": ttl_seconds},
    )

    response.raise_for_status()
    payload = response.json()
    signed_path = payload.get("signedURL") or payload.get("signedUrl") or payload.get("url")
    if not signed_path:
        raise ValueError(f"Supabase signed upload response missing URL field: {payload}")

    result = {"upload_url": _build_storage_signed_url(storage_client.base_url, str(signed_path))}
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
    storage_client = _build_storage_client()
    object_ref = storage_client.storage_object_ref(
        route_prefix="object",
        bucket=bucket,
        object_path=object_path,
    )
    response = await storage_client.dispatch(
        method="post",
        url=object_ref.url,
        headers=storage_client.auth_headers(content_type=content_type, upsert=True),
        content=content,
    )

    response.raise_for_status()


async def delete_storage_object(
    bucket: str,
    object_path: str,
) -> None:
    storage_client = _build_storage_client()
    object_ref = storage_client.storage_object_ref(
        route_prefix="object",
        bucket=bucket,
        object_path=object_path,
    )
    response = await storage_client.dispatch(
        method="delete",
        url=object_ref.url,
        headers=storage_client.auth_headers(),
    )

    response.raise_for_status()


async def get_storage_object_info(bucket: str, object_path: str) -> dict[str, Any]:
    """Fetch object metadata from Supabase Storage."""
    storage_client = _build_storage_client()
    object_ref = storage_client.storage_object_ref(
        route_prefix="object/info",
        bucket=bucket,
        object_path=object_path,
    )
    response = await storage_client.dispatch(
        method="get",
        url=object_ref.url,
        headers=storage_client.auth_headers(),
    )

    if response.status_code == HTTP_NOT_FOUND:
        raise FileNotFoundError(f"Storage object not found: {bucket}/{object_ref.safe_path}")
    response.raise_for_status()
    payload = response.json()
    if not isinstance(payload, dict):
        raise ValueError("Unexpected storage object info response shape")
    return payload


async def update_user_metadata(
    user_id: str,
    user_metadata: dict[str, Any],
) -> None:
    storage_client = _build_storage_client()
    response = await storage_client.dispatch(
        method="put",
        url=storage_client.admin_user_url(user_id),
        headers=storage_client.auth_headers(),
        json_payload={"user_metadata": user_metadata},
    )

    response.raise_for_status()
