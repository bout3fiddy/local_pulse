"""
Cloud Storage Adapter for Poster Storage

Purpose:
    Provides abstraction over storage backends (local filesystem, GCS, or Supabase).
    Allows ingestion service to work on Railway (local), GCP (Cloud Storage),
    or Supabase Storage.
"""

import logging
import os
from pathlib import Path
from typing import Protocol

logger = logging.getLogger(__name__)


class StorageBackendProtocol(Protocol):
    """Protocol for storage backends with URL retrieval."""

    def store_file(self, source_path: str, destination_key: str) -> str:
        """Store file and return accessible path/URL."""
        ...

    def get_public_url(self, file_path: str) -> str:
        """Get public URL for a stored file."""
        ...


class StorageBackend(Protocol):
    """Protocol for storage backends."""

    def store_file(self, source_path: str, destination_key: str) -> str:
        """
        Store file and return accessible path/URL.

        @param source_path: Local file path to upload
        @param destination_key: Destination key/path
        @return: Stored file path or GCS URI
        """
        ...


class LocalStorageBackend:
    """Local filesystem storage."""

    def __init__(self, base_dir: str):
        self.base_dir = Path(base_dir)
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def store_file(self, source_path: str, destination_key: str) -> str:
        """Copy file to local storage."""
        import shutil

        dest_path = self.base_dir / destination_key
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source_path, dest_path)
        return str(dest_path)

    def get_public_url(self, file_path: str) -> str:
        """Get local file path (no public URL for local storage)."""
        # For local storage, just return the file path
        return (
            str(self.base_dir / file_path)
            if not file_path.startswith(str(self.base_dir))
            else file_path
        )


class GCSStorageBackend:
    """Google Cloud Storage backend."""

    def __init__(self, bucket_name: str):
        from google.cloud import storage

        self.bucket_name = bucket_name
        self.client = storage.Client()
        self.bucket = self.client.bucket(bucket_name)
        logger.info(f"GCS Storage initialized: gs://{bucket_name}")

    def store_file(self, source_path: str, destination_key: str) -> str:
        """Upload file to GCS bucket."""
        blob = self.bucket.blob(destination_key)
        blob.upload_from_filename(source_path)
        gcs_uri = f"gs://{self.bucket_name}/{destination_key}"
        logger.info(f"Uploaded to GCS: {gcs_uri}")
        return gcs_uri

    def get_public_url(self, file_path: str) -> str:
        """Get public URL for GCS file."""
        # Remove gs:// prefix if present
        if file_path.startswith(f"gs://{self.bucket_name}/"):
            file_path = file_path[len(f"gs://{self.bucket_name}/") :]
        return f"https://storage.googleapis.com/{self.bucket_name}/{file_path}"


def get_storage_backend() -> StorageBackendProtocol:
    """
    Factory function to get appropriate storage backend.

    Priority:
    1. LOCAL_MODE=true -> Local filesystem
    2. SUPABASE_STORAGE_BUCKET set -> Supabase Storage
    3. GCS_BUCKET_NAME set -> Google Cloud Storage
    4. Default -> Local filesystem
    """
    # LOCAL_MODE takes precedence - force local storage
    if os.getenv("LOCAL_MODE") == "true":
        storage_dir = os.getenv("POSTER_STORAGE_DIR", "storage/posters")
        logger.info(f"Using local filesystem backend (LOCAL_MODE=true): {storage_dir}")
        return LocalStorageBackend(storage_dir)

    # Supabase Storage (preferred for production)
    supabase_bucket = os.getenv("SUPABASE_STORAGE_BUCKET")
    if supabase_bucket:
        from apps.ingestion.core.supabase_storage import SupabaseStorageBackend

        logger.info(f"Using Supabase Storage backend: {supabase_bucket}")
        return SupabaseStorageBackend(supabase_bucket)

    # GCS fallback
    gcs_bucket = os.getenv("GCS_BUCKET_NAME")
    if gcs_bucket:
        logger.info(f"Using Cloud Storage backend: {gcs_bucket}")
        return GCSStorageBackend(gcs_bucket)

    # Default to local
    storage_dir = os.getenv("POSTER_STORAGE_DIR", "storage/posters")
    logger.info(f"Using local filesystem backend: {storage_dir}")
    return LocalStorageBackend(storage_dir)
