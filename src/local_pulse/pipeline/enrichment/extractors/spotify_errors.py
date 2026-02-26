"""Shared Spotify error types."""


class SpotifyAPIError(Exception):
    """Base exception for Spotify API related errors."""


class SpotifyConfigurationError(SpotifyAPIError):
    """Raised when Spotify API configuration is invalid."""


class SpotifyRequestError(SpotifyAPIError):
    """Raised when Spotify API request fails."""

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class SpotifyResponseError(SpotifyAPIError):
    """Raised when Spotify API response schema is invalid."""
