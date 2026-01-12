"""
Database utility helpers that avoid heavyweight imports.

Keep this module dependency-light so it can be used by services that don't
need full database initialization (e.g., frontend).
"""

from __future__ import annotations


def _mask_url(url: str) -> str:
    """
    Mask password in database URL for safe logging.

    @param url: Database connection URL
    @return: URL with password masked
    """
    if "://" in url and "@" in url:
        protocol, rest = url.split("://", 1)
        if ":" in rest.split("@")[0]:
            user_pass, host_db = rest.split("@", 1)
            user = user_pass.split(":")[0]
            return f"{protocol}://{user}:***@{host_db}"
    return url


def mask_database_url(url: str | None) -> str:
    """Return a redacted database URL safe for logging."""
    if not url:
        return ""
    return _mask_url(url)
