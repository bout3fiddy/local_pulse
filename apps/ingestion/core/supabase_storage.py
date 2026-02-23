"""
Supabase Storage Backend for Poster Storage

Purpose:
    Provides storage backend using Supabase Storage buckets.
    Replaces GCS storage for unified Supabase infrastructure.
"""

import logging
import os

from apps.ingestion.core.storage_outcomes import (
    StorageDeleteOutcome,
    StorageDeleteStatus,
    StorageExistsOutcome,
    StorageExistsStatus,
)
from apps.ingestion.core.storage_utils import (
    normalize_supabase_storage_path,
    validate_destination_key,
)
from supabase import Client, create_client

from apps.shared.settings import settings

logger = logging.getLogger(__name__)

# OCP-compliant content type mapping - add new formats without modifying code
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


class SupabaseStorageBackend:
    """Supabase Storage backend for poster files."""

    def __init__(self, bucket_name: str | None = None) -> None:
        """
        Initialize Supabase Storage backend.

        @param bucket_name: Name of the storage bucket (defaults to SUPABASE_STORAGE_BUCKET env var)
        """
        # Use provided bucket name or get from environment
        if bucket_name is not None:
            self.bucket_name = bucket_name
        else:
            env_bucket = settings.supabase_storage_bucket
            if not env_bucket:
                raise ValueError(
                    "SUPABASE_STORAGE_BUCKET environment variable is required when bucket_name not provided"
                )
            self.bucket_name = env_bucket
        self._client: Client | None = None

        # Get Supabase credentials from environment
        self.supabase_url = settings.supabase_url or ""
        self.supabase_key = settings.supabase_secret_key or ""

        if not self.supabase_url or not self.supabase_key:
            raise ValueError(
                "SUPABASE_URL and SUPABASE_SECRET_KEY environment variables are required"
            )

        logger.info(f"Supabase Storage initialized: bucket={self.bucket_name}")

    @property
    def client(self) -> Client:
        """Lazy-load Supabase client."""
        if self._client is None:
            self._client = create_client(self.supabase_url, self.supabase_key)
        return self._client

    def store_file(self, source_path: str, destination_key: str) -> str:
        """
        Upload file to Supabase Storage.

        @param source_path: Local file path to upload
        @param destination_key: Destination path in bucket (e.g., "accepted/filename.jpg")
        @return: Public URL of the uploaded file
        """
        normalized_key = destination_key
        try:
            normalized_key = validate_destination_key(destination_key)

            with open(source_path, "rb") as f:
                file_data = f.read()

            # Determine content type from extension using OCP-compliant mapping
            ext = os.path.splitext(source_path.lower())[1]
            content_type = CONTENT_TYPE_MAP.get(ext, DEFAULT_CONTENT_TYPE)
            cache_control_seconds = settings.supabase_storage_cache_control_seconds

            # Upload to Supabase Storage
            self.client.storage.from_(self.bucket_name).upload(
                normalized_key,
                file_data,
                {
                    "content-type": content_type,
                    "cache-control": cache_control_seconds,
                },
            )

            # Return the public URL
            public_url = self.get_public_url(normalized_key)
            logger.info(f"Uploaded to Supabase Storage: {normalized_key}")

            return public_url

        except Exception as e:
            # Check if file already exists (duplicate upload)
            if "Duplicate" in str(e) or "already exists" in str(e).lower():
                logger.warning(f"File already exists in storage: {normalized_key}")
                return self.get_public_url(normalized_key)
            logger.error(f"Failed to upload to Supabase Storage: {e}")
            raise

    def get_public_url(self, file_path: str) -> str:
        """
        Get public URL for a file in storage.

        @param file_path: Path to file in bucket
        @return: Public URL
        """
        return self.client.storage.from_(self.bucket_name).get_public_url(file_path)

    def _classify_storage_exception(
        self,
        exc: Exception,
    ) -> tuple[StorageDeleteStatus, StorageExistsStatus]:
        detail = str(exc).lower()
        if "not found" in detail or "404" in detail:
            return StorageDeleteStatus.MISSING, StorageExistsStatus.MISSING
        if "permission" in detail or "forbidden" in detail or "403" in detail:
            return StorageDeleteStatus.PERMISSION_DENIED, StorageExistsStatus.PERMISSION_DENIED
        if "timeout" in detail or "unavailable" in detail or "connection" in detail:
            return StorageDeleteStatus.UNAVAILABLE, StorageExistsStatus.UNAVAILABLE
        return StorageDeleteStatus.IO_ERROR, StorageExistsStatus.IO_ERROR

    def delete_file_outcome(self, file_path: str) -> StorageDeleteOutcome:
        """Delete file and return typed outcome for callers needing richer semantics."""
        try:
            normalized_path = normalize_supabase_storage_path(file_path, self.bucket_name)
            self.client.storage.from_(self.bucket_name).remove([normalized_path])
            logger.info(f"Deleted from Supabase Storage: {normalized_path}")
            return StorageDeleteOutcome(status=StorageDeleteStatus.DELETED)
        except ValueError as exc:
            return StorageDeleteOutcome(status=StorageDeleteStatus.INVALID_PATH, detail=str(exc))
        except Exception as exc:
            delete_status, _ = self._classify_storage_exception(exc)
            return StorageDeleteOutcome(status=delete_status, detail=str(exc))

    def delete_file(self, file_path: str) -> bool:
        """
        Delete a file from storage.

        @param file_path: Path to file in bucket
        @return: True if deleted successfully
        """
        outcome = self.delete_file_outcome(file_path)
        if not outcome.ok:
            logger.error(
                "Supabase Storage removal failed (status=%s): %s",
                outcome.status.value,
                outcome.detail,
            )
        return outcome.ok

    def file_exists_outcome(self, file_path: str) -> StorageExistsOutcome:
        """Check existence and return typed outcome instead of flattened booleans."""
        try:
            directory = "/".join(file_path.split("/")[:-1]) or ""
            filename = file_path.split("/")[-1]

            files = self.client.storage.from_(self.bucket_name).list(directory)
            exists = any(f["name"] == filename for f in files)
            return StorageExistsOutcome(
                status=StorageExistsStatus.EXISTS if exists else StorageExistsStatus.MISSING
            )
        except Exception as exc:
            _, exists_status = self._classify_storage_exception(exc)
            return StorageExistsOutcome(status=exists_status, detail=str(exc))

    def file_exists(self, file_path: str) -> bool:
        """
        Check if a file exists in storage.

        @param file_path: Path to file in bucket
        @return: True if file exists
        """
        outcome = self.file_exists_outcome(file_path)
        if outcome.status not in {StorageExistsStatus.EXISTS, StorageExistsStatus.MISSING}:
            logger.error(
                "Supabase Storage list failed (status=%s): %s",
                outcome.status.value,
                outcome.detail,
            )
        return outcome.exists
