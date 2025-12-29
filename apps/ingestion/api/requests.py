"""
Request Models for Ingestion API

Purpose:
    Pydantic models for API request validation.
"""

from pydantic import BaseModel, field_validator

from apps.shared.constants import (
    MAX_EXTRA_CONTEXT_LENGTH,
    MAX_LOCATION_HINT_LENGTH,
    MAX_URL_LENGTH,
)


class UploadRequest(BaseModel):
    """
    Request model for upload endpoint form fields.

    All fields are optional - user can provide additional context when uploading.

    @param user_provided_urls: List of user-provided website URLs (max 2000 chars each, HTTP/HTTPS only)
    @param location_hint: Location hint for venue resolution (max 255 chars)
    @param extra_context: Additional context about the event (max 5000 chars)
    @param ticketing_url: Ticketing/purchase URL (max 2000 chars, HTTP/HTTPS only)
    """

    user_provided_urls: list[str] | None = None
    location_hint: str | None = None
    extra_context: str | None = None
    ticketing_url: str | None = None

    @staticmethod
    def _validate_single_url(url: str) -> str:
        """Validate a single URL is HTTP/HTTPS and within length limits.

        @param url: URL string to validate (must be pre-stripped)
        @return: Validated URL string
        @raises ValueError: If URL fails validation
        """
        if len(url) > MAX_URL_LENGTH:
            raise ValueError("URL must be 2000 characters or less")
        if not (url.startswith("http://") or url.startswith("https://")):
            raise ValueError("URL must start with http:// or https://")
        # Block localhost and file:// for security
        if "localhost" in url.lower() or "127.0.0.1" in url or url.startswith("file://"):
            raise ValueError("Localhost and file:// URLs are not allowed")
        return url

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

    @field_validator("extra_context")
    @classmethod
    def validate_extra_context(cls, v: str | None) -> str | None:
        """Validate extra_context is within length limit."""
        if v is None:
            return v
        if len(v) > MAX_EXTRA_CONTEXT_LENGTH:
            raise ValueError("Extra context must be 5000 characters or less")
        return v
