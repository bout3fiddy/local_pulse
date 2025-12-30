"""
Storage Utilities

Purpose:
    Shared utilities for storage backends (validation, path handling).
"""

from urllib.parse import urlparse

from apps.shared.path_utils import normalize_storage_key

GCS_PUBLIC_HOST = "storage.googleapis.com"
GCS_PUBLIC_PATH_PARTS = 2
SUPABASE_PUBLIC_OBJECT_PATH = "/storage/v1/object/public/"


def normalize_gcs_storage_path(file_path: str, bucket_name: str) -> str:
    """
    Normalize a GCS file path to an object key.

    @param file_path: Raw file path (gs://, https://, or object key)
    @param bucket_name: Expected bucket name for normalization
    @return: Object key path (unchanged if not a matching GCS URL)
    """
    if file_path.startswith(f"gs://{bucket_name}/"):
        return file_path[len(f"gs://{bucket_name}/") :]

    if file_path.startswith("https://"):
        parsed = urlparse(file_path)
        if parsed.netloc == GCS_PUBLIC_HOST:
            parts = parsed.path.lstrip("/").split("/", 1)
            if len(parts) == GCS_PUBLIC_PATH_PARTS and parts[0] == bucket_name:
                return parts[1]

    return file_path


def normalize_supabase_storage_path(file_path: str, bucket_name: str) -> str:
    """
    Normalize a Supabase storage path for deletion.

    @param file_path: Raw file path or public URL
    @param bucket_name: Expected bucket name
    @return: Object key path
    @raises ValueError: If the URL does not match the expected bucket
    """
    if not file_path:
        raise ValueError("file_path is required")

    if file_path.startswith("http://") or file_path.startswith("https://"):
        parsed = urlparse(file_path)
        prefix = f"{SUPABASE_PUBLIC_OBJECT_PATH}{bucket_name}/"
        if parsed.path.startswith(prefix):
            return parsed.path[len(prefix) :]
        raise ValueError("Supabase file path does not match expected bucket")

    return file_path


def validate_destination_key(destination_key: str) -> str:
    """
    Validate and normalize a destination key to prevent path traversal attacks (CWE-22).

    @param destination_key: Raw destination key from caller
    @return: Normalized, safe destination key
    @raises ValueError: If path traversal is detected
    """
    return normalize_storage_key(destination_key)
