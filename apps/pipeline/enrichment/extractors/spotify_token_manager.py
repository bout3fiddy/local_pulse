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

import asyncio
import base64
import logging
import time
from dataclasses import dataclass

import httpx

from apps.pipeline.enrichment.config import WorkerConfig
from apps.pipeline.enrichment.extractors.spotify_errors import (
    SpotifyConfigurationError,
    SpotifyRequestError,
)
from apps.shared.http_client import async_http_client
from apps.shared.settings import settings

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


class SpotifyTokenManager:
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
        self.client_id = client_id or settings.spotify_client_id
        self.client_secret = client_secret or settings.spotify_client_secret
        self.timeout = timeout if timeout is not None else self._config.spotify_timeout_seconds

        self._validate_credentials()
        self._token_url = settings.spotify_oauth_url
        self._access_token: str | None = None
        self._expires_at: float = 0.0
        self._lock = asyncio.Lock()

        logger.info("Spotify token manager initialized successfully")

    def _validate_credentials(self) -> None:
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
        if not force_refresh and self._is_token_valid():
            return self._access_token or ""

        async with self._lock:
            if not force_refresh and self._is_token_valid():
                return self._access_token or ""
            await self._fetch_token()
            return self._access_token or ""

    def _is_token_valid(self) -> bool:
        if not self._access_token:
            return False
        return time.monotonic() < self._expires_at

    async def _fetch_token(self) -> None:
        auth_header = self._build_auth_header()
        headers = {
            "Authorization": auth_header,
            "Content-Type": "application/x-www-form-urlencoded",
        }
        data = {"grant_type": "client_credentials"}

        try:
            async with async_http_client(timeout=self.timeout) as client:
                response = await client.post(
                    self._token_url,
                    data=data,
                    headers=headers,
                )
                response.raise_for_status()
                payload = response.json()
        except httpx.HTTPStatusError as exc:
            status_code = exc.response.status_code
            logger.error("Spotify token request failed: %s", exc)
            raise SpotifyRequestError(
                f"Spotify token request failed: HTTP {status_code}", status_code=status_code
            ) from exc
        except httpx.RequestError as exc:
            logger.error("Spotify token request failed: %s", exc)
            raise SpotifyRequestError(f"Spotify token request failed: {exc}") from exc

        access_token = payload.get("access_token")
        expires_in = payload.get("expires_in")
        if not access_token or not isinstance(expires_in, int):
            raise SpotifyRequestError("Spotify token response missing access_token/expires_in")

        # Refresh slightly early to avoid race conditions.
        refresh_window = 30
        expires_at = time.monotonic() + max(expires_in - refresh_window, 0)
        self._access_token = access_token
        self._expires_at = expires_at

    def _build_auth_header(self) -> str:
        raw = f"{self.client_id}:{self.client_secret}".encode()
        encoded = base64.b64encode(raw).decode("ascii")
        return f"Basic {encoded}"
