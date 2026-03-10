"""
Cloudflare R2 Storage Backend for Poster Storage

Purpose:
    Provides storage backend using Cloudflare R2 (S3-compatible API).
    Replaces Supabase Storage and GCS for the unified Cloudflare infrastructure.
"""

import logging
import os
from typing import Any

from local_pulse.ingestion.core.storage_outcomes import (
    StorageDeleteOutcome,
    StorageDeleteStatus,
    StorageExistsOutcome,
    StorageExistsStatus,
)
from local_pulse.ingestion.core.storage_utils import (
    classify_storage_exception_statuses,
    delete_file_with_outcome_logging,
    validate_destination_key,
)
from local_pulse.shared.settings import settings

logger = logging.getLogger(__name__)

CONTENT_TYPE_MAP: dict[str, str] = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".bmp": "image/bmp",
    ".tiff": "image/tiff",
    ".tif": "image/tiff",
    ".mp4": "video/mp4",
    ".mov": "video/quicktime",
    ".webm": "video/webm",
    ".m4v": "video/x-m4v",
}

DEFAULT_CONTENT_TYPE = "image/jpeg"
R2_STORAGE_TIMEOUT_SECONDS = 30.0


def _resolve_content_type(source_path: str) -> str:
    """Resolve content type from file extension."""
    extension = os.path.splitext(source_path.lower())[1]
    return CONTENT_TYPE_MAP.get(extension, DEFAULT_CONTENT_TYPE)


class R2StorageBackend:
    """Cloudflare R2 storage backend for poster files (S3-compatible)."""

    def __init__(
        self,
        bucket_name: str,
        *,
        account_id: str | None = None,
        access_key_id: str | None = None,
        secret_access_key: str | None = None,
        public_url: str | None = None,
        client: Any | None = None,
    ) -> None:
        self.bucket_name = bucket_name
        self.public_url = (public_url or "").rstrip("/")
        self._account_id = account_id or settings.r2_account_id or ""
        self._access_key_id = access_key_id or settings.r2_access_key_id or ""
        self._secret_access_key = secret_access_key or settings.r2_secret_access_key or ""
        self._client = client

        if not self._account_id and client is None:
            raise ValueError("R2_ACCOUNT_ID is required for R2 storage backend")
        if not self._access_key_id and client is None:
            raise ValueError("R2_ACCESS_KEY_ID is required for R2 storage backend")
        if not self._secret_access_key and client is None:
            raise ValueError("R2_SECRET_ACCESS_KEY is required for R2 storage backend")

        logger.info("R2 Storage initialized: bucket=%s", self.bucket_name)

    @property
    def client(self) -> Any:
        """Lazy-load S3-compatible client for R2."""
        if self._client is None:
            import boto3

            endpoint_url = os.environ.get("AWS_ENDPOINT_URL") or (
                f"https://{self._account_id}.r2.cloudflarestorage.com"
            )
            self._client = boto3.client(
                "s3",
                endpoint_url=endpoint_url,
                aws_access_key_id=self._access_key_id,
                aws_secret_access_key=self._secret_access_key,
                region_name="auto",
            )
        return self._client

    def store_file(self, source_path: str, destination_key: str) -> str:
        """
        Upload file to R2 bucket.

        @param source_path: Local file path to upload
        @param destination_key: Destination path in bucket
        @return: Public URL of the uploaded file
        """
        normalized_key = validate_destination_key(destination_key)
        content_type = _resolve_content_type(source_path)

        with open(source_path, "rb") as source_file:
            self.client.put_object(
                Bucket=self.bucket_name,
                Key=normalized_key,
                Body=source_file,
                ContentType=content_type,
                CacheControl="public, max-age=31536000, immutable",
            )

        public_url = self.get_public_url(normalized_key)
        logger.info("Uploaded to R2: %s", normalized_key)
        return public_url

    def get_public_url(self, file_path: str) -> str:
        """
        Get public URL for a file in R2 storage.

        @param file_path: Object key in bucket
        @return: Public URL
        """
        normalized_path = _normalize_r2_object_key(file_path, self.bucket_name, self.public_url)
        if self.public_url:
            return f"{self.public_url}/{normalized_path}"
        return f"https://{self.bucket_name}.r2.dev/{normalized_path}"

    def delete_file_outcome(self, file_path: str) -> StorageDeleteOutcome:
        """Delete file and return typed outcome."""
        try:
            normalized_path = _normalize_r2_object_key(file_path, self.bucket_name, self.public_url)
            self.client.delete_object(Bucket=self.bucket_name, Key=normalized_path)
            logger.info("Deleted from R2: %s", normalized_path)
            return StorageDeleteOutcome(status=StorageDeleteStatus.DELETED)
        except ValueError as exc:
            return StorageDeleteOutcome(status=StorageDeleteStatus.INVALID_PATH, detail=str(exc))
        except Exception as exc:
            delete_status, _ = classify_storage_exception_statuses(exc)
            return StorageDeleteOutcome(status=delete_status, detail=str(exc))

    def delete_file(self, file_path: str) -> bool:
        """
        Delete a file from R2 storage.

        @param file_path: Path to file in bucket
        @return: True if deleted successfully
        """
        return delete_file_with_outcome_logging(
            file_path=file_path,
            delete_file_outcome=self.delete_file_outcome,
            backend_label="R2 Storage",
            logger=logger,
        )

    def file_exists_outcome(self, file_path: str) -> StorageExistsOutcome:
        """Check existence and return typed outcome."""
        try:
            normalized_path = _normalize_r2_object_key(file_path, self.bucket_name, self.public_url)
            self.client.head_object(Bucket=self.bucket_name, Key=normalized_path)
            return StorageExistsOutcome(status=StorageExistsStatus.EXISTS)
        except self.client.exceptions.ClientError as exc:
            error_code = exc.response.get("Error", {}).get("Code", "")
            if error_code == "404":
                return StorageExistsOutcome(status=StorageExistsStatus.MISSING)
            _, exists_status = classify_storage_exception_statuses(exc)
            return StorageExistsOutcome(status=exists_status, detail=str(exc))
        except Exception as exc:
            _, exists_status = classify_storage_exception_statuses(exc)
            return StorageExistsOutcome(status=exists_status, detail=str(exc))

    def file_exists(self, file_path: str) -> bool:
        """
        Check if a file exists in R2 storage.

        @param file_path: Path to file in bucket
        @return: True if file exists
        """
        outcome = self.file_exists_outcome(file_path)
        if outcome.status not in {StorageExistsStatus.EXISTS, StorageExistsStatus.MISSING}:
            logger.error(
                "R2 Storage head_object failed (status=%s): %s",
                outcome.status.value,
                outcome.detail,
            )
        return outcome.exists


def _normalize_r2_object_key(file_path: str, bucket_name: str, public_url: str) -> str:
    """
    Normalize an R2 file path/URL into a safe object key.

    Strips public URL prefixes and r2.dev prefixes, then validates.
    """
    path = file_path

    # Strip public custom domain prefix
    if public_url and path.startswith(public_url):
        path = path[len(public_url) :].lstrip("/")

    # Strip r2.dev URL prefix
    r2_dev_prefix = f"https://{bucket_name}.r2.dev/"
    if path.startswith(r2_dev_prefix):
        path = path[len(r2_dev_prefix) :]

    # Strip generic https:// URLs that match bucket pattern
    if path.startswith("https://"):
        from urllib.parse import urlparse

        parsed = urlparse(path)
        path = parsed.path.lstrip("/")

    return validate_destination_key(path)
