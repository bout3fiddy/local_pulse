"""
Storage Backend Registry

Purpose:
    Registry pattern for selecting storage backends based on environment configuration.
    Allows adding new backends without modifying the selection logic.
"""

import logging
import os
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from local_pulse.ingestion.core.local_storage import LocalStorageBackend
from local_pulse.ingestion.core.r2_storage import R2StorageBackend
from local_pulse.shared.settings import settings

if TYPE_CHECKING:
    from local_pulse.ingestion.core.storage_protocols import StorageBackendProtocol

logger = logging.getLogger(__name__)
LOCAL_FALLBACK_ENV = "STORAGE_ALLOW_LOCAL_FALLBACK"
LOCAL_FALLBACK_TRUTHY = {"1", "true", "yes", "on"}


class StorageBackendSelectionError(RuntimeError):
    """Raised when no configured storage backend is available."""


@dataclass(frozen=True)
class StorageBackendSpec:
    name: str
    factory: Callable[[], "StorageBackendProtocol"]
    condition: Callable[[], bool]
    priority: int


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
            "No storage backend available. Configure R2_BUCKET_NAME, "
            "or enable LOCAL_MODE / STORAGE_ALLOW_LOCAL_FALLBACK for local storage."
        )


def _is_explicit_local_fallback_enabled() -> bool:
    return os.getenv(LOCAL_FALLBACK_ENV, "").strip().lower() in LOCAL_FALLBACK_TRUTHY


def _create_local_backend() -> "StorageBackendProtocol":
    return LocalStorageBackend(settings.poster_storage_dir)


def _create_r2_backend() -> "StorageBackendProtocol":
    return R2StorageBackend(
        bucket_name=settings.r2_bucket_name or "",
        public_url=settings.r2_public_url,
    )


def _is_local_mode_enabled() -> bool:
    return settings.local_mode


def _has_r2_bucket() -> bool:
    return bool(settings.r2_bucket_name)


def _default_backend_specs() -> tuple[StorageBackendSpec, ...]:
    return (
        StorageBackendSpec(
            name="local_mode",
            factory=_create_local_backend,
            condition=_is_local_mode_enabled,
            priority=0,
        ),
        StorageBackendSpec(
            name="r2",
            factory=_create_r2_backend,
            condition=_has_r2_bucket,
            priority=1,
        ),
        StorageBackendSpec(
            name="local_default",
            factory=_create_local_backend,
            condition=_is_explicit_local_fallback_enabled,
            priority=2,
        ),
    )


def _create_default_registry() -> StorageBackendRegistry:
    """Create registry with default backends from declarative backend specs."""
    registry = StorageBackendRegistry()
    for spec in _default_backend_specs():
        registry.register(
            spec.name,
            spec.factory,
            spec.condition,
            priority=spec.priority,
        )
    return registry


_default_registry = _create_default_registry()


def get_storage_backend() -> "StorageBackendProtocol":
    """
    Factory function to get appropriate storage backend.

    Priority:
    1. LOCAL_MODE=true -> Local filesystem
    2. R2_BUCKET_NAME set -> Cloudflare R2
    3. STORAGE_ALLOW_LOCAL_FALLBACK=true -> Local filesystem
    """
    return _default_registry.get_backend()
