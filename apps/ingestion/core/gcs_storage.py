"""
Google Cloud Storage Backend

Purpose:
    Provides GCS storage for poster files in production GCP deployments.
"""

import logging
from typing import TYPE_CHECKING

from apps.ingestion.core.storage_utils import (
    normalize_gcs_storage_path,
    validate_destination_key,
)

if TYPE_CHECKING:
    from google.cloud.storage import Bucket, Client

logger = logging.getLogger(__name__)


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

    def delete_file(self, file_path: str) -> bool:
        """Delete a file from GCS if it exists."""
        try:
            normalized_path = normalize_gcs_storage_path(file_path, self.bucket_name)
            normalized_path = validate_destination_key(normalized_path)
            blob = self.bucket.blob(normalized_path)

            try:
                blob.delete()
                logger.info(f"Deleted from GCS: gs://{self.bucket_name}/{normalized_path}")
                return True
            except Exception as e:
                from google.api_core.exceptions import NotFound

                if isinstance(e, NotFound):
                    return True
                logger.error(f"GCS removal failed: {e}")
                return False
        except Exception as e:
            logger.error(f"GCS removal failed: {e}")
            return False
