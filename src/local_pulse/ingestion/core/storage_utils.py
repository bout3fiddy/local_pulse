"""
Storage Utilities

Purpose:
    Shared utilities for storage backends (validation, path handling).
"""

import logging
from collections.abc import Callable
from pathlib import Path
from urllib.parse import urlparse

from local_pulse.ingestion.core.storage_outcomes import (
    StorageDeleteOutcome,
    StorageDeleteStatus,
    StorageExistsStatus,
)
from local_pulse.shared.path_utils import normalize_storage_key

GCS_PUBLIC_HOST = "storage.googleapis.com"
GCS_PUBLIC_PATH_PARTS = 2
SUPABASE_PUBLIC_OBJECT_PATH = "/storage/v1/object/public/"
MISSING_EXCEPTION_MARKERS = ("not found", "404", "notfound")
PERMISSION_EXCEPTION_MARKERS = ("permission", "forbidden", "403", "unauthorized")
UNAVAILABLE_EXCEPTION_MARKERS = (
    "timeout",
    "unavailable",
    "connection",
    "deadlineexceeded",
    "gatewaytimeout",
    "toomanyrequests",
    "too many requests",
)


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


def normalize_gcs_object_key(file_path: str, bucket_name: str) -> str:
    """Normalize and validate a GCS path/URL into a safe object key."""
    normalized_path = normalize_gcs_storage_path(file_path, bucket_name)
    return validate_destination_key(normalized_path)


def normalize_supabase_object_key(file_path: str, bucket_name: str) -> str:
    """Normalize and validate a Supabase path/URL into a safe object key."""
    normalized_path = normalize_supabase_storage_path(file_path, bucket_name)
    return validate_destination_key(normalized_path)


def resolve_local_storage_path(
    *,
    base_dir: Path,
    file_path: str,
    allow_absolute: bool,
    path_label: str,
) -> Path:
    """Resolve and validate local-storage target path against the storage base directory."""
    base_resolved = base_dir.resolve()
    candidate = Path(file_path)

    if not (allow_absolute and candidate.is_absolute()):
        safe_key = validate_destination_key(file_path)
        candidate = base_resolved / safe_key

    resolved_path = candidate.resolve()
    if not resolved_path.is_relative_to(base_resolved):
        raise ValueError(f"Invalid {path_label}: path escapes base directory")

    return resolved_path


def classify_storage_exception_statuses(
    exc: Exception,
    *,
    missing: bool = False,
    permission_denied: bool = False,
    unavailable: bool = False,
) -> tuple[StorageDeleteStatus, StorageExistsStatus]:
    """Map backend exceptions to shared delete/exists outcome statuses."""

    detail = str(exc)
    identity = f"{exc.__class__.__name__} {detail}".lower()

    if missing or any(marker in identity for marker in MISSING_EXCEPTION_MARKERS):
        return StorageDeleteStatus.MISSING, StorageExistsStatus.MISSING
    if permission_denied or any(marker in identity for marker in PERMISSION_EXCEPTION_MARKERS):
        return StorageDeleteStatus.PERMISSION_DENIED, StorageExistsStatus.PERMISSION_DENIED
    if unavailable or any(marker in identity for marker in UNAVAILABLE_EXCEPTION_MARKERS):
        return StorageDeleteStatus.UNAVAILABLE, StorageExistsStatus.UNAVAILABLE
    return StorageDeleteStatus.IO_ERROR, StorageExistsStatus.IO_ERROR


def delete_file_with_outcome_logging(
    *,
    file_path: str,
    delete_file_outcome: Callable[[str], StorageDeleteOutcome],
    backend_label: str,
    logger: logging.Logger,
) -> bool:
    """Run delete outcome wrapper with shared failure logging and bool return."""

    outcome = delete_file_outcome(file_path)
    if not outcome.ok:
        logger.error(
            "%s removal failed (status=%s): %s",
            backend_label,
            outcome.status.value,
            outcome.detail,
        )
    return outcome.ok
