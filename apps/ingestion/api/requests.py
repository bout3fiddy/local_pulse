"""
Request Models for Ingestion API

Purpose:
    Pydantic models for API request validation.
"""

from pydantic import BaseModel, field_validator

from apps.shared.constants import (
    MAX_EVENT_TITLE_LENGTH,
    MAX_EXTRA_CONTEXT_LENGTH,
    MAX_LOCATION_HINT_LENGTH,
    MAX_PLACE_ID_LENGTH,
    MAX_URL_LENGTH,
    MAX_VENUE_NAME_LENGTH,
)
from apps.shared.url_validator import URLValidationError, validate_url_safe


class UploadRequest(BaseModel):
    """
    Request model for upload endpoint form fields.

    All fields are optional - user can provide additional context when uploading.

    @param user_provided_urls: List of user-provided website URLs (max 2000 chars each, HTTP/HTTPS only)
    @param location_hint: Location hint for venue resolution (max 255 chars)
    @param extra_context: Additional context about the event (max 20000 chars)
    @param ticketing_url: Ticketing/purchase URL (max 2000 chars, HTTP/HTTPS only)
    """

    user_provided_urls: list[str] | None = None
    location_hint: str | None = None
    venue_place_id: str | None = None
    extra_context: str | None = None
    ticketing_url: str | None = None
    event_title: str | None = None
    event_datetime: str | None = None
    venue_name: str | None = None
    venue_city: str | None = None

    @staticmethod
    def _validate_single_url(url: str) -> str:
        """Validate a single URL using SSRF-safe validation.

        Uses the centralized URL validator which blocks:
        - Private IP ranges (10/8, 172.16/12, 192.168/16)
        - Loopback addresses (127/8, ::1)
        - Link-local addresses (169.254/16, fe80::/10)
        - Cloud metadata endpoints (169.254.169.254, metadata.google.internal)
        - Non-HTTP(S) schemes

        @param url: URL string to validate (must be pre-stripped)
        @return: Validated URL string
        @raises ValueError: If URL fails validation
        """
        if len(url) > MAX_URL_LENGTH:
            raise ValueError("URL must be 2000 characters or less")
        try:
            return validate_url_safe(url, allow_local_urls=False)
        except URLValidationError as e:
            raise ValueError(str(e)) from e

    @field_validator("user_provided_urls")
    @classmethod
    def validate_urls(cls, v: list[str] | None) -> list[str] | None:
        """Validate URL list fields are HTTP/HTTPS and within length limits."""
        if v is None:
            return v
        validated = []
        for url in v:
            if not url or not isinstance(url, str):
                continue
            url = url.strip()
            if not url:
                continue
            validated.append(cls._validate_single_url(url))
        return validated if validated else None

    @field_validator("ticketing_url")
    @classmethod
    def validate_url(cls, v: str | None) -> str | None:
        """Validate URL fields are HTTP/HTTPS and within length limits."""
        if v is None:
            return v
        return cls._validate_single_url(v)

    @field_validator("location_hint")
    @classmethod
    def validate_location_hint(cls, v: str | None) -> str | None:
        """Validate location_hint is within length limit."""
        if v is None:
            return v
        if len(v) > MAX_LOCATION_HINT_LENGTH:
            raise ValueError("Location hint must be 255 characters or less")
        return v

    @field_validator("venue_place_id")
    @classmethod
    def validate_venue_place_id(cls, v: str | None) -> str | None:
        """Validate venue_place_id length."""
        if v is None:
            return v
        if len(v) > MAX_PLACE_ID_LENGTH:
            raise ValueError("Venue place ID must be 255 characters or less")
        return v

    @field_validator("extra_context")
    @classmethod
    def validate_extra_context(cls, v: str | None) -> str | None:
        """Validate extra_context is within length limit."""
        if v is None:
            return v
        if len(v) > MAX_EXTRA_CONTEXT_LENGTH:
            raise ValueError(f"Extra context must be {MAX_EXTRA_CONTEXT_LENGTH} characters or less")
        return v

    @field_validator("event_title")
    @classmethod
    def validate_event_title(cls, v: str | None) -> str | None:
        """Validate event title length."""
        if v is None:
            return v
        value = v.strip()
        if not value:
            return None
        if len(value) > MAX_EVENT_TITLE_LENGTH:
            raise ValueError(f"Event title must be {MAX_EVENT_TITLE_LENGTH} characters or less")
        return value

    @field_validator("event_datetime")
    @classmethod
    def validate_event_datetime(cls, v: str | None) -> str | None:
        """Validate event datetime is ISO-8601 parseable."""
        if v is None:
            return v
        value = v.strip()
        if not value:
            return None
        # Defer timezone coercion to ingestion metadata builder.
        iso_candidate = value.replace("Z", "+00:00")
        try:
            from datetime import datetime

            datetime.fromisoformat(iso_candidate)
        except ValueError as e:
            raise ValueError("event_datetime must be an ISO-8601 datetime") from e
        return value

    @field_validator("venue_name", "venue_city")
    @classmethod
    def validate_venue_text(cls, v: str | None) -> str | None:
        """Validate venue hint fields."""
        if v is None:
            return v
        value = v.strip()
        if not value:
            return None
        if len(value) > MAX_VENUE_NAME_LENGTH:
            raise ValueError(f"Venue fields must be {MAX_VENUE_NAME_LENGTH} characters or less")
        return value
