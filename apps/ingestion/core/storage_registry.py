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

from apps.ingestion.core.gcs_storage import GCSStorageBackend
from apps.ingestion.core.local_storage import LocalStorageBackend
from apps.ingestion.core.supabase_storage import SupabaseStorageBackend
from apps.shared.settings import settings

if TYPE_CHECKING:
    from apps.ingestion.core.storage_protocols import StorageBackendProtocol

logger = logging.getLogger(__name__)
LOCAL_FALLBACK_ENV = "STORAGE_ALLOW_LOCAL_FALLBACK"
LOCAL_FALLBACK_TRUTHY = {"1", "true", "yes", "on"}


class StorageBackendSelectionError(RuntimeError):
    """Raised when no configured storage backend is available."""


class StorageBackendRegistry:
    """
    Registry for storage backends - allows adding new backends without modifying factory.

    Usage:
        registry = StorageBackendRegistry()
        registry.register("s3", lambda: S3StorageBackend(settings.s3_bucket_name))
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
                if name == "local_default":
                    logger.warning(
                        "Using explicit local fallback backend via %s=true",
                        LOCAL_FALLBACK_ENV,
                    )
                return backend

        raise StorageBackendSelectionError(
            "No storage backend available. Configure SUPABASE_STORAGE_BUCKET or GCS_BUCKET_NAME, "
            "or enable LOCAL_MODE / STORAGE_ALLOW_LOCAL_FALLBACK for local storage."
        )


def _is_explicit_local_fallback_enabled() -> bool:
    return os.getenv(LOCAL_FALLBACK_ENV, "").strip().lower() in LOCAL_FALLBACK_TRUTHY


def _create_default_registry() -> StorageBackendRegistry:
    """Create registry with default backends."""
    registry = StorageBackendRegistry()

    registry.register(
        "local_mode",
        lambda: LocalStorageBackend(settings.poster_storage_dir),
        lambda: settings.local_mode,
        priority=0,
    )

    registry.register(
        "supabase",
        lambda: SupabaseStorageBackend(settings.supabase_storage_bucket or ""),
        lambda: bool(settings.supabase_storage_bucket),
        priority=1,
    )

    registry.register(
        "gcs",
        lambda: GCSStorageBackend(settings.gcs_bucket_name or ""),
        lambda: bool(settings.gcs_bucket_name),
        priority=2,
    )

    registry.register(
        "local_default",
        lambda: LocalStorageBackend(settings.poster_storage_dir),
        _is_explicit_local_fallback_enabled,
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
    4. STORAGE_ALLOW_LOCAL_FALLBACK=true -> Local filesystem
    """
    return _default_registry.get_backend()
