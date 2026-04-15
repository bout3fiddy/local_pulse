"""Cloudflare R2 implementation of ObjectStorageClient."""

from typing import Any

from local_pulse.shared import r2_client


class R2ObjectStorageClient:
    """Wraps r2_client module functions as an ObjectStorageClient implementation."""

    async def create_signed_url(
        self,
        bucket: str,
        object_path: str,
        expires_in_seconds: int | None = None,
    ) -> str:
        return await r2_client.create_signed_storage_url(bucket, object_path, expires_in_seconds)

    async def create_signed_upload_url(
        self,
        bucket: str,
        object_path: str,
        expires_in_seconds: int | None = None,
    ) -> dict[str, str]:
        return await r2_client.create_signed_upload_storage_url(
            bucket, object_path, expires_in_seconds
        )

    async def upload_object(
        self,
        bucket: str,
        object_path: str,
        content: bytes,
        content_type: str,
    ) -> None:
        await r2_client.upload_storage_object(bucket, object_path, content, content_type)

    async def delete_object(self, bucket: str, object_path: str) -> None:
        await r2_client.delete_storage_object(bucket, object_path)

    async def copy_object(
        self,
        src_bucket: str,
        src_object_path: str,
        dst_bucket: str,
        dst_object_path: str,
    ) -> None:
        await r2_client.copy_storage_object(
            src_bucket,
            src_object_path,
            dst_bucket,
            dst_object_path,
        )

    async def download_object(self, bucket: str, object_path: str) -> bytes:
        return await r2_client.download_storage_object(bucket, object_path)

    async def get_object_info(self, bucket: str, object_path: str) -> dict[str, Any]:
        return await r2_client.get_storage_object_info(bucket, object_path)
