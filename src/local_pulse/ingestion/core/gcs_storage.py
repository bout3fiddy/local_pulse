"""
Google Cloud Storage Backend

Purpose:
    Provides GCS storage for poster files in production GCP deployments.
"""

import logging
from typing import TYPE_CHECKING

from local_pulse.ingestion.core.storage_outcomes import (
    StorageDeleteOutcome,
    StorageDeleteStatus,
)
from local_pulse.ingestion.core.storage_utils import (
    classify_storage_exception_statuses,
    delete_file_with_outcome_logging,
    normalize_gcs_object_key,
    normalize_gcs_storage_path,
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
        normalized_key = normalize_gcs_object_key(destination_key, self.bucket_name)

        blob = self.bucket.blob(normalized_key)
        blob.upload_from_filename(source_path)
        gcs_uri = f"gs://{self.bucket_name}/{normalized_key}"
        logger.info(f"Uploaded to GCS: {gcs_uri}")
        return gcs_uri

    def get_public_url(self, file_path: str) -> str:
        """Get public URL for GCS file."""
        normalized_path = normalize_gcs_storage_path(file_path, self.bucket_name)
        return f"https://storage.googleapis.com/{self.bucket_name}/{normalized_path}"

    def _classify_delete_exception(self, exc: Exception) -> StorageDeleteOutcome:
        delete_status, _ = classify_storage_exception_statuses(
            exc,
            missing=_matches_google_exception(exc, "NotFound"),
            permission_denied=_matches_google_exception(
                exc,
                "Forbidden",
                "PermissionDenied",
                "Unauthorized",
            ),
            unavailable=_matches_google_exception(
                exc,
                "ServiceUnavailable",
                "DeadlineExceeded",
                "GatewayTimeout",
                "TooManyRequests",
            ),
        )
        if delete_status == StorageDeleteStatus.MISSING:
            return StorageDeleteOutcome(status=delete_status)
        return StorageDeleteOutcome(status=delete_status, detail=str(exc))

    def delete_file_outcome(self, file_path: str) -> StorageDeleteOutcome:
        """Delete a file from GCS and return a typed outcome."""
        try:
            normalized_path = normalize_gcs_object_key(file_path, self.bucket_name)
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
        return delete_file_with_outcome_logging(
            file_path=file_path,
            delete_file_outcome=self.delete_file_outcome,
            backend_label="GCS",
            logger=logger,
        )
