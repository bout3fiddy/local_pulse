"""
Google Cloud Storage Backend

Purpose:
    Provides GCS storage for poster files in production GCP deployments.
"""

import logging
from typing import TYPE_CHECKING

from apps.ingestion.core.storage_outcomes import (
    StorageDeleteOutcome,
    StorageDeleteStatus,
)
from apps.ingestion.core.storage_utils import (
    normalize_gcs_storage_path,
    validate_destination_key,
)

if TYPE_CHECKING:
    from google.cloud.storage import Bucket, Client

try:
    from google.api_core import exceptions as gcs_exceptions
except Exception:  # noqa: BLE001 - optional dependency for error classification
    gcs_exceptions = None

logger = logging.getLogger(__name__)


def _matches_google_exception(exc: Exception, *names: str) -> bool:
    if gcs_exceptions is None:
        return False
    for name in names:
        exc_type = getattr(gcs_exceptions, name, None)
        if isinstance(exc_type, type) and isinstance(exc, exc_type):
            return True
    return False


class GCSStorageBackend:
    """Google Cloud Storage backend."""

    def __init__(
        self,
        bucket_name: str,
        client: "Client | None" = None,
    ) -> None:
        """
        Initialize GCS storage backend.

        @param bucket_name: Name of the GCS bucket
        @param client: Optional GCS client for dependency injection (testability).
                       If None, creates a default client.
        """
        from google.cloud import storage

        self.bucket_name = bucket_name
        self.client: Client = client if client is not None else storage.Client()
        self.bucket: Bucket = self.client.bucket(bucket_name)
        logger.info(f"GCS Storage initialized: gs://{bucket_name}")

    def store_file(self, source_path: str, destination_key: str) -> str:
        """Upload file to GCS bucket with path traversal protection."""
        normalized_key = validate_destination_key(destination_key)

        blob = self.bucket.blob(normalized_key)
        blob.upload_from_filename(source_path)
        gcs_uri = f"gs://{self.bucket_name}/{normalized_key}"
        logger.info(f"Uploaded to GCS: {gcs_uri}")
        return gcs_uri

    def get_public_url(self, file_path: str) -> str:
        """Get public URL for GCS file."""
        if file_path.startswith(f"gs://{self.bucket_name}/"):
            file_path = file_path[len(f"gs://{self.bucket_name}/") :]
        return f"https://storage.googleapis.com/{self.bucket_name}/{file_path}"

    def _classify_delete_exception(self, exc: Exception) -> StorageDeleteOutcome:
        name = exc.__class__.__name__.lower()
        detail = str(exc)
        if _matches_google_exception(exc, "NotFound") or "notfound" in name:
            return StorageDeleteOutcome(status=StorageDeleteStatus.MISSING)
        if (
            _matches_google_exception(
                exc,
                "Forbidden",
                "PermissionDenied",
                "Unauthorized",
            )
            or "forbidden" in name
            or "permission" in name
        ):
            return StorageDeleteOutcome(status=StorageDeleteStatus.PERMISSION_DENIED, detail=detail)
        if (
            _matches_google_exception(
                exc,
                "ServiceUnavailable",
                "DeadlineExceeded",
                "GatewayTimeout",
                "TooManyRequests",
            )
            or "unavailable" in name
            or "timeout" in name
        ):
            return StorageDeleteOutcome(status=StorageDeleteStatus.UNAVAILABLE, detail=detail)
        return StorageDeleteOutcome(status=StorageDeleteStatus.IO_ERROR, detail=detail)

    def delete_file_outcome(self, file_path: str) -> StorageDeleteOutcome:
        """Delete a file from GCS and return a typed outcome."""
        try:
            normalized_path = normalize_gcs_storage_path(file_path, self.bucket_name)
            normalized_path = validate_destination_key(normalized_path)
            blob = self.bucket.blob(normalized_path)
            blob.delete()
            logger.info(f"Deleted from GCS: gs://{self.bucket_name}/{normalized_path}")
            return StorageDeleteOutcome(status=StorageDeleteStatus.DELETED)
        except ValueError as exc:
            return StorageDeleteOutcome(status=StorageDeleteStatus.INVALID_PATH, detail=str(exc))
        except Exception as exc:
            return self._classify_delete_exception(exc)

    def delete_file(self, file_path: str) -> bool:
        """Delete a file from GCS if it exists."""
        outcome = self.delete_file_outcome(file_path)
        if not outcome.ok:
            logger.error(
                "GCS removal failed (status=%s): %s",
                outcome.status.value,
                outcome.detail,
            )
        return outcome.ok
