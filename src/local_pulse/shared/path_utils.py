"""
Path security utilities.

Purpose:
    Provides secure path handling to prevent path traversal attacks (CWE-22).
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
