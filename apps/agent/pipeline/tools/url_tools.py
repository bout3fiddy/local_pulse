from __future__ import annotations

from typing import Any

from apps.shared.url_validator import URLValidationError, validate_url_safe


def _normalize_url(value: str) -> str:
    return value.strip()


def validate_urls(urls: list[str]) -> dict[str, Any]:
    valid: list[str] = []
    invalid: list[str] = []
    seen: set[str] = set()

    for raw in urls:
        if not raw or not isinstance(raw, str):
            continue
        trimmed = _normalize_url(raw)
        if not trimmed:
            continue
        key = trimmed.lower()
        if key in seen:
            continue
        seen.add(key)
        try:
            valid.append(validate_url_safe(trimmed, allow_local_urls=False))
        except URLValidationError:
            invalid.append(trimmed)

    return {
        "valid_urls": valid,
        "invalid_urls": invalid,
    }


__all__ = ["validate_urls"]
