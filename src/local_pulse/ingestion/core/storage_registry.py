"""
Storage Backend Selection

Purpose:
    Select the appropriate storage backend based on environment configuration.

Priority:
    1. LOCAL_MODE=true -> Local filesystem
    2. R2_BUCKET_NAME set -> Cloudflare R2
    3. STORAGE_ALLOW_LOCAL_FALLBACK=true -> Local filesystem (explicit opt-in)
"""

import logging
import os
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


def get_storage_backend() -> "StorageBackendProtocol":
    """
    Factory function to get appropriate storage backend.

    Priority:
    1. LOCAL_MODE=true -> Local filesystem
    2. R2_BUCKET_NAME set -> Cloudflare R2
    3. STORAGE_ALLOW_LOCAL_FALLBACK=true -> Local filesystem (explicit opt-in)
    """
    if settings.local_mode:
        logger.info("Using storage backend: local_mode")
        return LocalStorageBackend(settings.poster_storage_dir)

    if settings.r2_bucket_name:
        logger.info("Using storage backend: r2")
        return R2StorageBackend(
            bucket_name=settings.r2_bucket_name,
            public_url=settings.r2_public_url,
        )

    if os.getenv(LOCAL_FALLBACK_ENV, "").strip().lower() in LOCAL_FALLBACK_TRUTHY:
        logger.info("Using storage backend: local_default")
        logger.warning(
            "Using explicit local fallback backend via %s=true",
            LOCAL_FALLBACK_ENV,
        )
        return LocalStorageBackend(settings.poster_storage_dir)

    raise StorageBackendSelectionError(
        "No storage backend available. Configure R2_BUCKET_NAME, "
        "or enable LOCAL_MODE / STORAGE_ALLOW_LOCAL_FALLBACK for local storage."
    )
