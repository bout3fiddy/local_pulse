"""Shared boundary validators for URL and datetime inputs."""

from __future__ import annotations

from datetime import datetime

from local_pulse.shared.constants import MAX_URL_LENGTH
from local_pulse.shared.url_validator import URLValidationError, validate_url_safe


class BoundaryValidationError(ValueError):
    """Typed validation error for boundary parsing/validation helpers."""

    def __init__(self, message: str, *, field: str = "") -> None:
        self.field = field
        super().__init__(message)


def validate_http_url(
    value: str,
    *,
    field: str = "url",
    max_length: int = MAX_URL_LENGTH,
    allow_local_urls: bool = False,
) -> str:
    """Validate SSRF-safe HTTP(S) URL with shared length/format policy."""
    normalized = value.strip()
    if not normalized:
        raise BoundaryValidationError(f"{field} cannot be empty", field=field)
    if len(normalized) > max_length:
        raise BoundaryValidationError(
            f"URL must be {max_length} characters or less",
            field=field,
        )
    try:
        return validate_url_safe(normalized, allow_local_urls=allow_local_urls)
    except URLValidationError as exc:
        raise BoundaryValidationError(str(exc), field=field) from exc


def parse_iso_datetime(value: str, *, field: str = "event_datetime") -> datetime:
    """Parse and validate ISO-8601 datetime string."""
    normalized = value.strip()
    if not normalized:
        raise BoundaryValidationError(f"{field} cannot be empty", field=field)
    iso_candidate = normalized.replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(iso_candidate)
    except ValueError as exc:
        raise BoundaryValidationError("must be an ISO-8601 datetime", field=field) from exc


def validate_iso_datetime_string(value: str, *, field: str = "event_datetime") -> str:
    """Validate datetime string and return normalized original text."""
    normalized = value.strip()
    parse_iso_datetime(normalized, field=field)
    return normalized
