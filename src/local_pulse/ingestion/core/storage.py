"""
Cloud Storage Adapter for Poster Storage

Purpose:
    Provides abstraction over storage backends (local filesystem or Cloudflare R2).

Canonical locations:
    - storage_protocols.py: Protocol definitions (StorageBackend, StorageBackendProtocol)
    - storage_utils.py: Shared utilities (validate_destination_key)
    - local_storage.py: LocalStorageBackend
    - r2_storage.py: R2StorageBackend
    - storage_registry.py: StorageBackendRegistry and get_storage_backend()

Import directly from the specific modules listed above.
"""
