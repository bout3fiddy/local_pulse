"""
Spotify Token Manager - OAuth Credential and Connection Management

Purpose:
    Single responsibility: Managing Spotify API credentials, validation,
    and connection testing. Extracted from SpotifyExtractor for SRP compliance.

Design Principles:
    - SRP: Only handles credential validation and connection testing
    - DIP: Can be injected into SpotifyExtractor
    - Fail-fast: Raises clear errors for invalid configuration
"""

import logging
from dataclasses import dataclass
from typing import Any

from local_pulse.pipeline.enrichment.config import WorkerConfig
from local_pulse.pipeline.enrichment.extractors.oauth_token_manager import (
    OAuthTokenManagerBase,
    OAuthTokenRecord,
)
from local_pulse.pipeline.enrichment.extractors.spotify_errors import (
    SpotifyConfigurationError,
    SpotifyRequestError,
)
from local_pulse.shared.http_client import async_http_client
from local_pulse.shared.settings import settings

logger = logging.getLogger(__name__)


@dataclass
class SpotifyConfig:
    """
    Minimal configuration for Spotify API access.

    This allows SpotifyTokenManager to work standalone without requiring
    the full WorkerConfig (which needs DATABASE_URL).
    """

    spotify_max_retries: int = 3
    spotify_timeout_seconds: int = 30


# Default configuration values (used when no config is provided)
_DEFAULT_CONFIG: SpotifyConfig | None = None


def _get_default_config() -> SpotifyConfig:
    """
    Get or create the default Spotify configuration singleton.

    Uses SpotifyConfig instead of WorkerConfig to avoid requiring DATABASE_URL
    for standalone Spotify usage (e.g., frontend search endpoint).

    @return: Default SpotifyConfig instance with Spotify settings
    """
    global _DEFAULT_CONFIG
    if _DEFAULT_CONFIG is None:
        _DEFAULT_CONFIG = SpotifyConfig(
            spotify_timeout_seconds=settings.spotify_timeout_seconds,
        )
    return _DEFAULT_CONFIG


SPOTIFY_EXPIRY_BUFFER_SECONDS = 30


class SpotifyTokenManager(OAuthTokenManagerBase):
    """
    Manages Spotify API credentials and access token retrieval.

    Responsibilities:
        - Validate client_id and client_secret
        - Fetch and cache OAuth access tokens
    """

    def __init__(
        self,
        client_id: str | None = None,
        client_secret: str | None = None,
        timeout: int | None = None,
        config: WorkerConfig | SpotifyConfig | None = None,
    ) -> None:
        """
        Initialize token manager with credentials.

        @param client_id: Spotify Client ID (defaults to SPOTIFY_CLIENT_ID env var)
        @type client_id: Optional[str]
        @param client_secret: Spotify Client Secret (defaults to SPOTIFY_CLIENT_SECRET env var)
        @type client_secret: Optional[str]
        @param timeout: Request timeout in seconds (defaults to config.spotify_timeout_seconds)
        @type timeout: Optional[int]
        @param config: Config for retry/timeout settings. Accepts WorkerConfig (full enrichment)
            or SpotifyConfig (standalone). Uses SpotifyConfig defaults if not provided.
        @type config: Optional[WorkerConfig | SpotifyConfig]
        @raises SpotifyConfigurationError: If credentials are invalid or connection fails
        """
        self._config = config or _get_default_config()
        resolved_client_id = client_id or settings.spotify_client_id
        resolved_client_secret = client_secret or settings.spotify_client_secret
        resolved_timeout = timeout if timeout is not None else self._config.spotify_timeout_seconds
        super().__init__(
            client_id=resolved_client_id,
            client_secret=resolved_client_secret,
            oauth_url=settings.spotify_oauth_url,
            timeout=resolved_timeout,
            logger=logger,
            expiry_buffer_seconds=SPOTIFY_EXPIRY_BUFFER_SECONDS,
        )
        self._validate_config()

        logger.info("Spotify token manager initialized successfully")

    @staticmethod
    def _http_client_factory(*, timeout: float):
        return async_http_client(timeout=timeout)

    def _validate_config(self) -> None:
        """
        Validate that required credentials are present.

        @raises SpotifyConfigurationError: If credentials are missing
        """
        if not self.client_id:
            raise SpotifyConfigurationError(
                "Spotify Client ID is required. Set SPOTIFY_CLIENT_ID environment variable "
                "or pass client_id parameter."
            )

        if not self.client_secret:
            raise SpotifyConfigurationError(
                "Spotify Client Secret is required. Set SPOTIFY_CLIENT_SECRET environment variable "
                "or pass client_secret parameter."
            )

    async def get_access_token(self, *, force_refresh: bool = False) -> str:
        """
        Return a cached Spotify access token or fetch a new one.

        @param force_refresh: Force refresh even if token is still valid.
        @return: OAuth access token string
        @raises SpotifyRequestError: If token request fails or response is invalid
        """
        return await self.get_token(force_refresh=force_refresh)

    def _build_request_error(
        self,
        detail: str,
        *,
        status_code: int | None = None,
    ) -> Exception:
        return SpotifyRequestError(
            f"Spotify token request failed: {detail}",
            status_code=status_code,
        )

    def _parse_token_response(self, payload: dict[str, Any]) -> OAuthTokenRecord:
        access_token = payload.get("access_token")
        expires_in = payload.get("expires_in")
        if not access_token or not isinstance(expires_in, int):
            raise SpotifyRequestError("Spotify token response missing access_token/expires_in")
        return OAuthTokenRecord(
            access_token=access_token,
            expires_in=expires_in,
        )
