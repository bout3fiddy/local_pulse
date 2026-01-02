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
import os
from dataclasses import dataclass

import spotipy
from dotenv import load_dotenv
from spotipy.oauth2 import SpotifyClientCredentials

from apps.enrichment.config import WorkerConfig
from apps.enrichment.extractors.spotify_errors import SpotifyConfigurationError

# Load environment variables
load_dotenv()

logger = logging.getLogger(__name__)

# Test configuration
SPOTIFY_TEST_SEARCH_LIMIT = 1  # Limit for connection test search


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
            spotify_timeout_seconds=int(os.getenv("SPOTIFY_TIMEOUT_SECONDS", "30")),
        )
    return _DEFAULT_CONFIG


class SpotifyTokenManager:
    """
    Manages Spotify API credentials and client initialization.

    Responsibilities:
        - Validate client_id and client_secret
        - Initialize Spotify client with OAuth credentials
        - Test API connection on initialization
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
        self.client_id = client_id or os.getenv("SPOTIFY_CLIENT_ID")
        self.client_secret = client_secret or os.getenv("SPOTIFY_CLIENT_SECRET")
        self.timeout = timeout if timeout is not None else self._config.spotify_timeout_seconds

        self._validate_credentials()
        self.client = self._create_client()
        self._test_connection()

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

    def _create_client(self) -> spotipy.Spotify:
        """
        Create and return an authenticated Spotify client.

        @return: Authenticated Spotify client
        @rtype: spotipy.Spotify
        @raises SpotifyConfigurationError: If client creation fails
        """
        try:
            credentials_manager = SpotifyClientCredentials(
                client_id=self.client_id,
                client_secret=self.client_secret,
            )

            return spotipy.Spotify(
                client_credentials_manager=credentials_manager,
                requests_timeout=self.timeout,
                retries=self._config.spotify_max_retries,
            )
        except Exception as e:
            logger.exception(f"Failed to create Spotify client: {e}")
            raise SpotifyConfigurationError(f"Failed to create Spotify client: {e}") from e

    def _test_connection(self) -> None:
        """
        Test Spotify API connection with a simple search.

        @raises SpotifyConfigurationError: If connection test fails
        """
        try:
            self.client.search(q="test", type="artist", limit=SPOTIFY_TEST_SEARCH_LIMIT)
            logger.debug("Spotify API connection test successful")
        except Exception as e:
            logger.exception(f"Spotify API connection test failed: {e}")
            raise SpotifyConfigurationError(f"Failed to connect to Spotify API: {e}") from e

    def get_client(self) -> spotipy.Spotify:
        """
        Get the authenticated Spotify client.

        @return: Authenticated Spotify client
        @rtype: spotipy.Spotify
        """
        return self.client
