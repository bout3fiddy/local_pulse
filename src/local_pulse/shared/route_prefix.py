"""Helpers for normalizing optional route prefixes."""

from __future__ import annotations


def normalize_route_prefix(prefix: str) -> str | None:
    """Normalize a route prefix, returning None for empty/root-only values."""
    cleaned = prefix.strip()
    if not cleaned or cleaned == "/":
        return None
    if not cleaned.startswith("/"):
        cleaned = f"/{cleaned}"
    return cleaned.rstrip("/")
