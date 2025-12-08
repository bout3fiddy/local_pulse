"""
Cloud Storage Adapter for Poster Storage

Purpose:
    Provides abstraction over storage backends (local filesystem vs Cloud Storage).
    Allows ingestion service to work on both Railway (local) and GCP (Cloud Storage).
"""

import logging
import os
from pathlib import Path
from typing import Protocol

logger = logging.getLogger(__name__)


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


class GCSStorageBackend:
    """Google Cloud Storage backend."""
    
    def __init__(self, bucket_name: str):
        from google.cloud import storage
        self.bucket_name = bucket_name
        self.client = storage.Client()
        self.bucket = self.client.bucket(bucket_name)
        logger.info(f"📦 GCS Storage initialized: gs://{bucket_name}")
    
    def store_file(self, source_path: str, destination_key: str) -> str:
        """Upload file to GCS bucket."""
        blob = self.bucket.blob(destination_key)
        blob.upload_from_filename(source_path)
        gcs_uri = f"gs://{self.bucket_name}/{destination_key}"
        logger.info(f"📤 Uploaded to GCS: {gcs_uri}")
        return gcs_uri


def get_storage_backend() -> StorageBackend:
    """
    Factory function to get appropriate storage backend.
    
    Uses local filesystem if LOCAL_MODE=true, otherwise uses GCS if GCS_BUCKET_NAME is set.
    """
    # LOCAL_MODE takes precedence - force local storage even if GCS_BUCKET_NAME is set
    if os.getenv("LOCAL_MODE") == "true":
        storage_dir = os.getenv("POSTER_STORAGE_DIR", "storage/posters")
        logger.info(f"Using local filesystem backend (LOCAL_MODE=true): {storage_dir}")
        return LocalStorageBackend(storage_dir)
    
    bucket_name = os.getenv("GCS_BUCKET_NAME")
    if bucket_name:
        logger.info(f"Using Cloud Storage backend: {bucket_name}")
        return GCSStorageBackend(bucket_name)
    else:
        storage_dir = os.getenv("POSTER_STORAGE_DIR", "storage/posters")
        logger.info(f"Using local filesystem backend: {storage_dir}")
        return LocalStorageBackend(storage_dir)

