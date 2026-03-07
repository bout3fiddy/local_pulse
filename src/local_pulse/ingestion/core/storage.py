"""
Cloud Storage Adapter for Poster Storage

Purpose:
    Provides abstraction over storage backends (local filesystem, GCS, or Supabase).
    Allows ingestion service to work on Railway (local), GCP (Cloud Storage),
    or Supabase Storage.

Canonical locations:
    - storage_protocols.py: Protocol definitions (StorageBackend, StorageBackendProtocol)
    - storage_utils.py: Shared utilities (validate_destination_key)
    - local_storage.py: LocalStorageBackend
    - gcs_storage.py: GCSStorageBackend
    - storage_registry.py: StorageBackendRegistry and get_storage_backend()

Import directly from the specific modules listed above.
"""
