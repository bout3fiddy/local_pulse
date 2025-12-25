"""
Path security utilities.

Purpose:
    Provides secure path handling to prevent path traversal attacks (CWE-22).
"""

import os
import urllib.parse
from pathlib import Path


def safe_path(base_dir: Path, untrusted_path: str) -> Path:
    """
    Safely resolve an untrusted path within a base directory.

    Prevents path traversal attacks (CWE-22) by:
    1. URL decoding the path (handles %2E%2E, %2F, etc.)
    2. Rejecting paths with '..' or absolute paths
    3. Resolving and verifying the final path is within base_dir

    @param base_dir: The base directory that paths must stay within
    @type base_dir: Path
    @param untrusted_path: Untrusted path from external source (e.g., GCS blob name)
    @type untrusted_path: str
    @return: Resolved safe Path within base_dir
    @rtype: Path
    @raises ValueError: If path traversal is detected or path escapes base_dir
    """
    # 1. URL decode (handles %2E%2E -> .., %2F -> /)
    decoded = urllib.parse.unquote(untrusted_path)

    # 2. Reject absolute paths
    if decoded.startswith("/") or decoded.startswith("\\"):
        raise ValueError(f"Absolute paths not allowed: {untrusted_path}")

    # 3. Reject path traversal sequences
    if ".." in decoded:
        raise ValueError(f"Path traversal sequence detected: {untrusted_path}")

    # 4. Normalize path separators and resolve
    normalized = Path(decoded).as_posix()
    full_path = (base_dir / normalized).resolve()
    base_resolved = base_dir.resolve()

    # 5. Verify resolved path is within base directory
    # Use os.sep to ensure we match directory boundaries, not partial names
    # Also allow exact match for edge case where path is empty
    if not str(full_path).startswith(str(base_resolved) + os.sep) and full_path != base_resolved:
        raise ValueError(f"Path escapes base directory: {untrusted_path}")

    return full_path


def validate_path_component(path_component: str) -> bool:
    """
    Validate a single path component (filename or directory name).

    Returns True if the component is safe, False otherwise.
    Use this for validating paths that come from trusted sources (like database)
    where you want to fail gracefully rather than raise exceptions.

    @param path_component: A single path component to validate
    @type path_component: str
    @return: True if safe, False if potentially malicious
    @rtype: bool
    """
    if not path_component:
        return False

    # URL decode first
    decoded = urllib.parse.unquote(path_component)

    # Check for traversal or absolute paths
    if ".." in decoded:
        return False
    if decoded.startswith("/") or decoded.startswith("\\"):
        return False

    # Check for null bytes (can bypass some checks)
    return "\x00" not in decoded
