"""Provider-agnostic object storage client protocol and factory."""

from typing import Any, Protocol


class ObjectStorageClient(Protocol):
    """Protocol for object storage operations (signed URLs, uploads, deletes)."""

    async def create_signed_url(
        self,
        bucket: str,
        object_path: str,
        expires_in_seconds: int | None = None,
    ) -> str: ...

    async def create_signed_upload_url(
        self,
        bucket: str,
        object_path: str,
        expires_in_seconds: int | None = None,
    ) -> dict[str, str]: ...

    async def upload_object(
        self,
        bucket: str,
        object_path: str,
        content: bytes,
        content_type: str,
    ) -> None: ...

    async def delete_object(self, bucket: str, object_path: str) -> None: ...

    async def get_object_info(self, bucket: str, object_path: str) -> dict[str, Any]: ...


def get_object_storage_client() -> ObjectStorageClient:
    """Return the configured object storage client."""
    from local_pulse.shared.providers.r2_object_storage import R2ObjectStorageClient

    return R2ObjectStorageClient()
