"""
Storage Utilities

Purpose:
    Shared utilities for storage backends (validation, path handling).
"""

import logging
from collections.abc import Callable
from pathlib import Path

from local_pulse.ingestion.core.storage_outcomes import (
    StorageDeleteOutcome,
    StorageDeleteStatus,
    StorageExistsStatus,
)
from local_pulse.shared.path_utils import normalize_storage_key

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


def validate_destination_key(destination_key: str) -> str:
    """
    Validate and normalize a destination key to prevent path traversal attacks (CWE-22).

    @param destination_key: Raw destination key from caller
    @return: Normalized, safe destination key
    @raises ValueError: If path traversal is detected
    """
    return normalize_storage_key(destination_key)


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
) -> tuple[StorageDeleteStatus, StorageExistsStatus]:
    """Map backend exceptions to shared delete/exists outcome statuses."""

    detail = str(exc)
    identity = f"{exc.__class__.__name__} {detail}".lower()

    if any(marker in identity for marker in MISSING_EXCEPTION_MARKERS):
        return StorageDeleteStatus.MISSING, StorageExistsStatus.MISSING
    if any(marker in identity for marker in PERMISSION_EXCEPTION_MARKERS):
        return StorageDeleteStatus.PERMISSION_DENIED, StorageExistsStatus.PERMISSION_DENIED
    if any(marker in identity for marker in UNAVAILABLE_EXCEPTION_MARKERS):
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
