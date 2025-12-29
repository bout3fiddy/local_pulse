"""
Storage Utilities

Purpose:
    Shared utilities for storage backends (validation, path handling).
"""

import os


def validate_destination_key(destination_key: str) -> str:
    """
    Validate and normalize a destination key to prevent path traversal attacks (CWE-22).

    @param destination_key: Raw destination key from caller
    @return: Normalized, safe destination key
    @raises ValueError: If path traversal is detected
    """
    if ".." in destination_key or destination_key.startswith("/"):
        raise ValueError("Invalid destination key: path traversal not allowed")

    normalized_key = os.path.normpath(destination_key).lstrip("/")

    if ".." in normalized_key:
        raise ValueError("Invalid destination key: path traversal detected after normalization")

    return normalized_key
