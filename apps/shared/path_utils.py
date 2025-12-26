"""
Path security utilities.

Purpose:
    Provides secure path handling to prevent path traversal attacks (CWE-22).
"""

import urllib.parse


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
