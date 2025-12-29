"""
Storage Backend Registry

Purpose:
    Registry pattern for selecting storage backends based on environment configuration.
    Allows adding new backends without modifying the selection logic.
"""

import logging
import os
from collections.abc import Callable
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from apps.ingestion.core.storage_protocols import StorageBackendProtocol

logger = logging.getLogger(__name__)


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
        factory: Callable[[], "StorageBackendProtocol"],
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

    def get_backend(self) -> "StorageBackendProtocol":
        """Get the first available backend based on priority and conditions."""
        for name in self._priority:
            factory, condition = self._backends[name]
            if condition():
                backend = factory()
                logger.info(f"Using storage backend: {name}")
                return backend

        raise RuntimeError("No storage backend available")


def _get_supabase_backend() -> "StorageBackendProtocol":
    """Lazy import Supabase backend to avoid import errors when not used."""
    from apps.ingestion.core.supabase_storage import SupabaseStorageBackend

    return SupabaseStorageBackend(os.getenv("SUPABASE_STORAGE_BUCKET", ""))


def _create_default_registry() -> StorageBackendRegistry:
    """Create registry with default backends."""
    from apps.ingestion.core.gcs_storage import GCSStorageBackend
    from apps.ingestion.core.local_storage import LocalStorageBackend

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


_default_registry = _create_default_registry()


def get_storage_backend() -> "StorageBackendProtocol":
    """
    Factory function to get appropriate storage backend.

    Priority:
    1. LOCAL_MODE=true -> Local filesystem
    2. SUPABASE_STORAGE_BUCKET set -> Supabase Storage
    3. GCS_BUCKET_NAME set -> Google Cloud Storage
    4. Default -> Local filesystem
    """
    return _default_registry.get_backend()
