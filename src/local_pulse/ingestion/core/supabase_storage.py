"""
Supabase Storage Backend for Poster Storage

Purpose:
    Provides storage backend using Supabase Storage buckets.
    Replaces GCS storage for unified Supabase infrastructure.
"""

import logging
import os

from local_pulse.ingestion.core.storage_outcomes import (
    StorageDeleteOutcome,
    StorageDeleteStatus,
    StorageExistsOutcome,
    StorageExistsStatus,
)
from local_pulse.ingestion.core.storage_utils import (
    classify_storage_exception_statuses,
    delete_file_with_outcome_logging,
    normalize_supabase_object_key,
)
from local_pulse.shared.settings import settings
from supabase import Client, create_client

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
UploadOptions = dict[str, str | int]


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

    def _normalize_destination_key(self, destination_key: str) -> str:
        """Validate and normalize destination key."""
        return normalize_supabase_object_key(destination_key, self.bucket_name)

    def _read_source_file_bytes(self, source_path: str) -> bytes:
        """Read source file bytes for upload."""
        with open(source_path, "rb") as source_file:
            return source_file.read()

    def _resolve_content_type(self, source_path: str) -> str:
        """Resolve content type from source file extension."""
        extension = os.path.splitext(source_path.lower())[1]
        return CONTENT_TYPE_MAP.get(extension, DEFAULT_CONTENT_TYPE)

    def _build_upload_options(self, source_path: str) -> UploadOptions:
        """Build Supabase upload options payload."""
        return {
            "content-type": self._resolve_content_type(source_path),
            "cache-control": settings.supabase_storage_cache_control_seconds,
        }

    def _upload_file_bytes(
        self,
        destination_key: str,
        file_data: bytes,
        upload_options: UploadOptions,
    ) -> None:
        """Upload file bytes to the bucket using normalized key."""
        self.client.storage.from_(self.bucket_name).upload(
            destination_key,
            file_data,
            upload_options,
        )

    @staticmethod
    def _is_duplicate_upload_error(exc: Exception) -> bool:
        """Detect duplicate upload errors returned by Supabase storage APIs."""
        error_detail = str(exc).lower()
        return "duplicate" in error_detail or "already exists" in error_detail

    def _build_uploaded_file_url(self, destination_key: str) -> str:
        """Build and log public URL for a successfully uploaded object."""
        public_url = self.get_public_url(destination_key)
        logger.info("Uploaded to Supabase Storage: %s", destination_key)
        return public_url

    def store_file(self, source_path: str, destination_key: str) -> str:
        """
        Upload file to Supabase Storage.

        @param source_path: Local file path to upload
        @param destination_key: Destination path in bucket (e.g., "accepted/filename.jpg")
        @return: Public URL of the uploaded file
        """
        normalized_key = self._normalize_destination_key(destination_key)
        file_data = self._read_source_file_bytes(source_path)
        upload_options = self._build_upload_options(source_path)

        try:
            self._upload_file_bytes(normalized_key, file_data, upload_options)
        except Exception as exc:
            if self._is_duplicate_upload_error(exc):
                logger.warning("File already exists in storage: %s", normalized_key)
                return self.get_public_url(normalized_key)
            logger.error("Failed to upload to Supabase Storage: %s", exc)
            raise

        return self._build_uploaded_file_url(normalized_key)

    def get_public_url(self, file_path: str) -> str:
        """
        Get public URL for a file in storage.

        @param file_path: Path to file in bucket
        @return: Public URL
        """
        normalized_path = normalize_supabase_object_key(file_path, self.bucket_name)
        return self.client.storage.from_(self.bucket_name).get_public_url(normalized_path)

    def _classify_storage_exception(
        self,
        exc: Exception,
    ) -> tuple[StorageDeleteStatus, StorageExistsStatus]:
        return classify_storage_exception_statuses(exc)

    def delete_file_outcome(self, file_path: str) -> StorageDeleteOutcome:
        """Delete file and return typed outcome for callers needing richer semantics."""
        try:
            normalized_path = normalize_supabase_object_key(file_path, self.bucket_name)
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
        return delete_file_with_outcome_logging(
            file_path=file_path,
            delete_file_outcome=self.delete_file_outcome,
            backend_label="Supabase Storage",
            logger=logger,
        )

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
