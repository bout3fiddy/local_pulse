"""Database helpers for analytics repositories."""

from __future__ import annotations

import logging

logger = logging.getLogger(__name__)


def parse_rowcount(status: str) -> int:
    """Parse asyncpg status string to row count."""
    parts = status.split()
    if not parts:
        raise ValueError(f"Unexpected asyncpg status: {status!r}")
    try:
        return int(parts[-1])
    except ValueError as exc:
        logger.warning("Unexpected asyncpg status: %s", status)
        raise ValueError(f"Unexpected asyncpg status: {status!r}") from exc
