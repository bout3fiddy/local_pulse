"""
Cloud Storage Adapter for Poster Storage

Purpose:
    Provides abstraction over storage backends (local filesystem or Cloudflare R2).

This module re-exports from the split storage modules for backward compatibility.
The actual implementations are in:
    - storage_protocols.py: Protocol definitions
    - storage_utils.py: Shared utilities (validation)
    - local_storage.py: LocalStorageBackend
    - r2_storage.py: R2StorageBackend
    - storage_registry.py: StorageBackendRegistry and factory function
"""

# Re-export implementations
from local_pulse.ingestion.core.local_storage import LocalStorageBackend
from local_pulse.ingestion.core.r2_storage import R2StorageBackend
from local_pulse.ingestion.core.storage_protocols import (
    StorageBackend,
    StorageBackendProtocol,
)

# Re-export registry
from local_pulse.ingestion.core.storage_registry import (
    StorageBackendRegistry,
    get_storage_backend,
)

# Re-export utilities
from local_pulse.ingestion.core.storage_utils import validate_destination_key

__all__ = [
    # Protocols
    "StorageBackend",
    "StorageBackendProtocol",
    # Utilities
    "validate_destination_key",
    # Implementations
    "LocalStorageBackend",
    "R2StorageBackend",
    # Registry
    "StorageBackendRegistry",
    "get_storage_backend",
]
