from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from apps.shared.url_validator import URLValidationError, validate_url_safe


def normalize_text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def normalize_list(value: Any) -> list[str] | None:
    if value is None:
        return None
    items = value if isinstance(value, list) else [value]
    cleaned = [str(item).strip() for item in items if str(item).strip()]
    return cleaned or None


def normalize_url(value: Any, *, allow_local_urls: bool = False) -> str | None:
    text = normalize_text(value)
    if not text:
        return None
    try:
        return validate_url_safe(text, allow_local_urls=allow_local_urls)
    except URLValidationError:
        return None


def normalize_url_list(value: Any, *, allow_local_urls: bool = False) -> list[str] | None:
    items = normalize_list(value)
    if not items:
        return None
    cleaned: list[str] = []
    for item in items:
        normalized = normalize_url(item, allow_local_urls=allow_local_urls)
        if normalized:
            cleaned.append(normalized)
    return cleaned or None


def normalize_urls(
    urls: Iterable[str] | None,
    *,
    allow_local_urls: bool = False,
    validate: bool = True,
) -> list[str]:
    if not urls:
        return []
    seen: set[str] = set()
    unique: list[str] = []
    for raw in urls:
        if not raw:
            continue
        trimmed = str(raw).strip()
        if not trimmed:
            continue
        normalized = (
            normalize_url(trimmed, allow_local_urls=allow_local_urls) if validate else trimmed
        )
        if not normalized:
            continue
        key = normalized.lower()
        if key in seen:
            continue
        seen.add(key)
        unique.append(normalized)
    return unique


def split_valid_invalid_urls(
    urls: Iterable[str],
    *,
    allow_local_urls: bool = False,
) -> tuple[list[str], list[str]]:
    valid: list[str] = []
    invalid: list[str] = []
    seen: set[str] = set()
    for raw in urls:
        if not raw or not isinstance(raw, str):
            continue
        trimmed = raw.strip()
        if not trimmed:
            continue
        key = trimmed.lower()
        if key in seen:
            continue
        seen.add(key)
        try:
            valid.append(validate_url_safe(trimmed, allow_local_urls=allow_local_urls))
        except URLValidationError:
            invalid.append(trimmed)
    return valid, invalid


__all__ = [
    "normalize_list",
    "normalize_text",
    "normalize_url",
    "normalize_url_list",
    "normalize_urls",
    "split_valid_invalid_urls",
]
