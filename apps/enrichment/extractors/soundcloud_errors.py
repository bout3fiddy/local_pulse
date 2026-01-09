"""Shared SoundCloud error types."""


class SoundCloudAPIError(Exception):
    """Base exception for SoundCloud API related errors."""


class SoundCloudConfigurationError(SoundCloudAPIError):
    """Raised when SoundCloud API configuration is invalid."""


class SoundCloudRequestError(SoundCloudAPIError):
    """Raised when SoundCloud API request fails."""


class SoundCloudResponseError(SoundCloudAPIError):
    """Raised when SoundCloud API response schema is invalid."""

