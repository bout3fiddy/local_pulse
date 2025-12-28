"""
Cloud Storage Adapter for Poster Storage

Purpose:
    Provides abstraction over storage backends (local filesystem, GCS, or Supabase).
    Allows ingestion service to work on Railway (local), GCP (Cloud Storage),
    or Supabase Storage.
"""

import logging
import os
from collections.abc import Callable
from pathlib import Path
from typing import Protocol

logger = logging.getLogger(__name__)


def validate_destination_key(destination_key: str) -> str:
    """
    Validate and normalize a destination key to prevent path traversal attacks (CWE-22).

    @param destination_key: Raw destination key from caller
    @return: Normalized, safe destination key
    @raises ValueError: If path traversal is detected
    """
    if ".." in destination_key or destination_key.startswith("/"):
        raise ValueError("Invalid destination key: path traversal not allowed")

    normalized_key = os.path.normpath(destination_key).lstrip("/")

    if ".." in normalized_key:
        raise ValueError("Invalid destination key: path traversal detected after normalization")

    return normalized_key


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
        """Copy file to local storage with path traversal protection."""
        import shutil

        safe_key = validate_destination_key(destination_key)
        dest_path = (self.base_dir / safe_key).resolve()

        base_resolved = self.base_dir.resolve()
        if not str(dest_path).startswith(str(base_resolved)):
            raise ValueError("Invalid destination key: path escapes base directory")

        dest_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source_path, dest_path)
        return str(dest_path)

    def get_public_url(self, file_path: str) -> str:
        """Get local file path (no public URL for local storage)."""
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


class StorageBackendRegistry:
    """
    Registry for storage backends - allows adding new backends without modifying factory.

    Usage:
        registry = StorageBackendRegistry()
        registry.register("s3", lambda: S3StorageBackend(os.getenv("S3_BUCKET")))
        backend = registry.get_backend()
    """

    def __init__(self) -> None:
        self._backends: dict[
            str, tuple[Callable[[], StorageBackendProtocol], Callable[[], bool]]
        ] = {}
        self._priority: list[str] = []

    def register(
        self,
        name: str,
        factory: Callable[[], StorageBackendProtocol],
        condition: Callable[[], bool],
        priority: int | None = None,
    ) -> None:
        """
        Register a storage backend.

        @param name: Backend identifier
        @param factory: Callable that returns a StorageBackendProtocol instance
        @param condition: Callable that returns True if this backend should be used
        @param priority: Optional priority (lower = higher priority). Defaults to end of list.
        """
        self._backends[name] = (factory, condition)
        if priority is not None and priority < len(self._priority):
            self._priority.insert(priority, name)
        else:
            self._priority.append(name)

    def get_backend(self) -> StorageBackendProtocol:
        """Get the first available backend based on priority and conditions."""
        for name in self._priority:
            factory, condition = self._backends[name]
            if condition():
                backend = factory()
                logger.info(f"Using storage backend: {name}")
                return backend

        raise RuntimeError("No storage backend available")


def _create_default_registry() -> StorageBackendRegistry:
    """Create registry with default backends."""
    registry = StorageBackendRegistry()

    registry.register(
        "local_mode",
        lambda: LocalStorageBackend(os.getenv("POSTER_STORAGE_DIR", "storage/posters")),
        lambda: os.getenv("LOCAL_MODE") == "true",
        priority=0,
    )

    registry.register(
        "supabase",
        lambda: _get_supabase_backend(),
        lambda: bool(os.getenv("SUPABASE_STORAGE_BUCKET")),
        priority=1,
    )

    registry.register(
        "gcs",
        lambda: GCSStorageBackend(os.getenv("GCS_BUCKET_NAME", "")),
        lambda: bool(os.getenv("GCS_BUCKET_NAME")),
        priority=2,
    )

    registry.register(
        "local_default",
        lambda: LocalStorageBackend(os.getenv("POSTER_STORAGE_DIR", "storage/posters")),
        lambda: True,
        priority=3,
    )

    return registry


def _get_supabase_backend() -> StorageBackendProtocol:
    """Lazy import Supabase backend to avoid import errors when not used."""
    from apps.ingestion.core.supabase_storage import SupabaseStorageBackend

    return SupabaseStorageBackend(os.getenv("SUPABASE_STORAGE_BUCKET", ""))


_default_registry = _create_default_registry()


def get_storage_backend() -> StorageBackendProtocol:
    """
    Factory function to get appropriate storage backend.

    Priority:
    1. LOCAL_MODE=true -> Local filesystem
    2. SUPABASE_STORAGE_BUCKET set -> Supabase Storage
    3. GCS_BUCKET_NAME set -> Google Cloud Storage
    4. Default -> Local filesystem
    """
    return _default_registry.get_backend()
