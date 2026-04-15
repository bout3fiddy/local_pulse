"""Cloudflare R2 storage client for draft and avatar operations."""

import asyncio
import logging
import os
from typing import Any

from local_pulse.shared.path_utils import normalize_storage_key
from local_pulse.shared.settings import settings

logger = logging.getLogger(__name__)

R2_PRESIGNED_URL_DEFAULT_TTL = 3600
_r2_client: Any = None


def _get_r2_client() -> Any:
    """Get or create R2 S3-compatible client singleton."""
    global _r2_client

    if _r2_client is not None:
        return _r2_client

    import boto3

    account_id = settings.r2_account_id
    access_key_id = settings.r2_access_key_id
    secret_access_key = settings.r2_secret_access_key

    if not account_id:
        raise ValueError("R2_ACCOUNT_ID is required for R2 client")
    if not access_key_id:
        raise ValueError("R2_ACCESS_KEY_ID is required for R2 client")
    if not secret_access_key:
        raise ValueError("R2_SECRET_ACCESS_KEY is required for R2 client")

    endpoint_url = os.environ.get("AWS_ENDPOINT_URL") or (
        f"https://{account_id}.r2.cloudflarestorage.com"
    )
    _r2_client = boto3.client(
        "s3",
        endpoint_url=endpoint_url,
        aws_access_key_id=access_key_id,
        aws_secret_access_key=secret_access_key,
        region_name="auto",
    )

    logger.info("R2 client initialized: account=%s", account_id)
    return _r2_client


async def create_signed_storage_url(
    bucket: str,
    object_path: str,
    expires_in_seconds: int | None = None,
) -> str:
    """
    Create a presigned GET URL for reading a stored object.

    @param bucket: R2 bucket name
    @param object_path: Object key within the bucket
    @param expires_in_seconds: URL TTL in seconds
    @return: Presigned GET URL
    """
    safe_path = normalize_storage_key(object_path)
    ttl = expires_in_seconds or R2_PRESIGNED_URL_DEFAULT_TTL
    client = _get_r2_client()
    return await asyncio.to_thread(
        client.generate_presigned_url,
        "get_object",
        Params={"Bucket": bucket, "Key": safe_path},
        ExpiresIn=ttl,
    )


async def create_signed_upload_storage_url(
    bucket: str,
    object_path: str,
    expires_in_seconds: int | None = None,
) -> dict[str, str]:
    """
    Create a presigned PUT URL for direct client uploads.

    @param bucket: R2 bucket name
    @param object_path: Object key within the bucket
    @param expires_in_seconds: URL TTL in seconds
    @return: Dict with at least `upload_url`
    """
    safe_path = normalize_storage_key(object_path)
    ttl = expires_in_seconds or R2_PRESIGNED_URL_DEFAULT_TTL
    client = _get_r2_client()
    upload_url = await asyncio.to_thread(
        client.generate_presigned_url,
        "put_object",
        Params={"Bucket": bucket, "Key": safe_path},
        ExpiresIn=ttl,
    )
    return {"upload_url": upload_url, "path": safe_path}


async def upload_storage_object(
    bucket: str,
    object_path: str,
    content: bytes,
    content_type: str,
) -> None:
    """
    Upload an object directly to R2.

    @param bucket: R2 bucket name
    @param object_path: Object key within the bucket
    @param content: File content bytes
    @param content_type: MIME type of the object
    """
    safe_path = normalize_storage_key(object_path)
    client = _get_r2_client()
    await asyncio.to_thread(
        client.put_object,
        Bucket=bucket,
        Key=safe_path,
        Body=content,
        ContentType=content_type,
    )


async def delete_storage_object(
    bucket: str,
    object_path: str,
) -> None:
    """
    Delete an object from R2.

    @param bucket: R2 bucket name
    @param object_path: Object key within the bucket
    """
    safe_path = normalize_storage_key(object_path)
    client = _get_r2_client()
    await asyncio.to_thread(client.delete_object, Bucket=bucket, Key=safe_path)


async def copy_storage_object(
    src_bucket: str,
    src_object_path: str,
    dst_bucket: str,
    dst_object_path: str,
) -> None:
    """Server-side copy of one R2 object to another bucket/key (no bytes transit our process)."""
    safe_src = normalize_storage_key(src_object_path)
    safe_dst = normalize_storage_key(dst_object_path)
    client = _get_r2_client()
    await asyncio.to_thread(
        client.copy_object,
        Bucket=dst_bucket,
        Key=safe_dst,
        CopySource={"Bucket": src_bucket, "Key": safe_src},
    )


async def download_storage_object(bucket: str, object_path: str) -> bytes:
    """Download raw bytes for an object."""
    safe_path = normalize_storage_key(object_path)
    client = _get_r2_client()
    response = await asyncio.to_thread(client.get_object, Bucket=bucket, Key=safe_path)
    body = response["Body"]
    try:
        return await asyncio.to_thread(body.read)
    finally:
        body.close()


async def get_storage_object_info(bucket: str, object_path: str) -> dict[str, Any]:
    """
    Fetch object metadata from R2.

    @param bucket: R2 bucket name
    @param object_path: Object key within the bucket
    @return: Dict with metadata (ContentLength, ContentType, etc.)
    """
    safe_path = normalize_storage_key(object_path)
    client = _get_r2_client()
    try:
        response = await asyncio.to_thread(client.head_object, Bucket=bucket, Key=safe_path)
    except client.exceptions.ClientError as exc:
        error_code = exc.response.get("Error", {}).get("Code", "")
        if error_code == "404":
            raise FileNotFoundError(f"Storage object not found: {bucket}/{safe_path}") from exc
        raise

    return {
        "size": response.get("ContentLength"),
        "content_type": response.get("ContentType"),
        "last_modified": response.get("LastModified"),
        "etag": response.get("ETag"),
    }
