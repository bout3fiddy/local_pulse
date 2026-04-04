"""Object storage client factory."""

from local_pulse.shared.providers.r2_object_storage import R2ObjectStorageClient


def get_object_storage_client() -> R2ObjectStorageClient:
    """Return the configured object storage client."""
    return R2ObjectStorageClient()
