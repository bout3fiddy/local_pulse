"""Shared Spotify error types."""


class SpotifyAPIError(Exception):
    """Base exception for Spotify API related errors."""


class SpotifyConfigurationError(SpotifyAPIError):
    """Raised when Spotify API configuration is invalid."""


class SpotifyRequestError(SpotifyAPIError):
    """Raised when Spotify API request fails."""


class SpotifyResponseError(SpotifyAPIError):
    """Raised when Spotify API response schema is invalid."""
