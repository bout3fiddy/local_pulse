"""
Path security and normalization utilities.

Purpose:
    Provides secure path handling to prevent path traversal attacks (CWE-22)
    and route prefix normalization.
"""

import os
import urllib.parse


def normalize_storage_key(destination_key: str) -> str:
    """
    Normalize and validate a storage key to prevent path traversal.

    @param destination_key: Raw destination key from caller
    @return: Normalized, safe destination key
    @raises ValueError: If path traversal or unsafe input is detected
    """
    if not destination_key or not isinstance(destination_key, str):
        raise ValueError("Invalid destination key: must be a non-empty string")

    decoded = urllib.parse.unquote(destination_key)

    if "\x00" in decoded:
        raise ValueError("Invalid destination key: null byte detected")

    if decoded.startswith(("/", "\\")) or ".." in decoded:
        raise ValueError("Invalid destination key: path traversal detected")

    normalized = os.path.normpath(decoded).lstrip("/\\")

    if ".." in normalized:
        raise ValueError("Invalid destination key: path traversal detected")

    if normalized in {"", "."}:
        raise ValueError("Invalid destination key: path traversal detected")

    return normalized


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

    decoded = urllib.parse.unquote(path_component)

    if "/" in decoded or "\\" in decoded:
        return False

    try:
        normalize_storage_key(path_component)
    except ValueError:
        return False

    return True


def normalize_route_prefix(prefix: str) -> str | None:
    """Normalize a route prefix, returning None for empty/root-only values."""
    cleaned = prefix.strip()
    if not cleaned or cleaned == "/":
        return None
    if not cleaned.startswith("/"):
        cleaned = f"/{cleaned}"
    return cleaned.rstrip("/")
