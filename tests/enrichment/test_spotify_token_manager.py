"""
Tests for SpotifyTokenManager class.

Test Coverage:
    - Initialization with valid credentials
    - Missing client_id raises SpotifyConfigurationError
    - Missing client_secret raises SpotifyConfigurationError
    - Connection test failure raises SpotifyConfigurationError
    - get_client returns configured Spotify instance

Design Principles:
    - Tests behavior at boundaries (initialization, errors)
    - Mocks external dependencies (spotipy, environment)
    - Single responsibility per test method
"""

from unittest.mock import MagicMock, Mock, patch

import pytest

from apps.pipeline.enrichment.extractors.spotify_token_manager import (
    SpotifyConfig,
    SpotifyConfigurationError,
    SpotifyTokenManager,
)

# =============================================================================
# Test Constants
# =============================================================================

VALID_CLIENT_ID = "test_client_id_12345"
VALID_CLIENT_SECRET = "test_client_secret_67890"
VALID_TIMEOUT = 30
CUSTOM_TIMEOUT = 45


# =============================================================================
# Fixtures
# =============================================================================


@pytest.fixture
def mock_config() -> Mock:
    """Create a mock WorkerConfig with Spotify settings."""
    config = Mock()
    config.spotify_timeout_seconds = VALID_TIMEOUT
    config.spotify_max_retries = 3
    return config


@pytest.fixture
def mock_spotify_client() -> MagicMock:
    """Create a mock Spotify client that passes connection test."""
    client = MagicMock()
    client.search.return_value = {"artists": {"items": []}}
    return client


# =============================================================================
# Test Classes
# =============================================================================


class TestSpotifyTokenManagerInit:
    """Tests for SpotifyTokenManager initialization."""

    @patch("apps.pipeline.enrichment.extractors.spotify_token_manager.spotipy.Spotify")
    @patch("apps.pipeline.enrichment.extractors.spotify_token_manager.SpotifyClientCredentials")
    def test_init_with_valid_credentials(
        self,
        mock_credentials_class: Mock,
        mock_spotify_class: Mock,
        mock_config: Mock,
        mock_spotify_client: MagicMock,
    ) -> None:
        """SpotifyTokenManager initializes successfully with valid credentials."""
        # Arrange
        mock_spotify_class.return_value = mock_spotify_client

        # Act
        manager = SpotifyTokenManager(
            client_id=VALID_CLIENT_ID,
            client_secret=VALID_CLIENT_SECRET,
            timeout=VALID_TIMEOUT,
            config=mock_config,
        )

        # Assert
        assert manager.client_id == VALID_CLIENT_ID
        assert manager.client_secret == VALID_CLIENT_SECRET
        assert manager.timeout == VALID_TIMEOUT
        assert manager.client is mock_spotify_client
        mock_credentials_class.assert_called_once_with(
            client_id=VALID_CLIENT_ID,
            client_secret=VALID_CLIENT_SECRET,
        )
        mock_spotify_client.search.assert_called_once()

    def test_init_missing_client_id_raises(
        self,
        mock_config: Mock,
    ) -> None:
        """SpotifyTokenManager raises SpotifyConfigurationError when client_id is missing."""
        import apps.pipeline.enrichment.extractors.spotify_token_manager as stm

        with (
            patch.object(stm.settings, "spotify_client_id", None, create=True),
            patch.object(stm.settings, "spotify_client_secret", VALID_CLIENT_SECRET, create=True),
        ):
            with pytest.raises(SpotifyConfigurationError, match="Spotify Client ID is required"):
                SpotifyTokenManager(
                    client_id=None,
                    client_secret=VALID_CLIENT_SECRET,
                    config=mock_config,
                )

    def test_init_missing_client_secret_raises(
        self,
        mock_config: Mock,
    ) -> None:
        """SpotifyTokenManager raises SpotifyConfigurationError when client_secret is missing."""
        import apps.pipeline.enrichment.extractors.spotify_token_manager as stm

        with (
            patch.object(stm.settings, "spotify_client_id", VALID_CLIENT_ID, create=True),
            patch.object(stm.settings, "spotify_client_secret", None, create=True),
        ):
            with pytest.raises(SpotifyConfigurationError, match="Spotify Client Secret is required"):
                SpotifyTokenManager(
                    client_id=VALID_CLIENT_ID,
                    client_secret=None,
                    config=mock_config,
                )

    @patch("apps.pipeline.enrichment.extractors.spotify_token_manager.spotipy.Spotify")
    @patch("apps.pipeline.enrichment.extractors.spotify_token_manager.SpotifyClientCredentials")
    def test_connection_test_failure_raises(
        self,
        _mock_credentials_class: Mock,
        mock_spotify_class: Mock,
        mock_config: Mock,
    ) -> None:
        """SpotifyTokenManager raises SpotifyConfigurationError when connection test fails."""
        # Arrange
        mock_client = MagicMock()
        mock_client.search.side_effect = Exception("Connection refused")
        mock_spotify_class.return_value = mock_client

        # Act & Assert
        with pytest.raises(SpotifyConfigurationError, match="Failed to connect to Spotify API"):
            SpotifyTokenManager(
                client_id=VALID_CLIENT_ID,
                client_secret=VALID_CLIENT_SECRET,
                config=mock_config,
            )


class TestSpotifyTokenManagerGetClient:
    """Tests for SpotifyTokenManager.get_client method."""

    @patch("apps.pipeline.enrichment.extractors.spotify_token_manager.spotipy.Spotify")
    @patch("apps.pipeline.enrichment.extractors.spotify_token_manager.SpotifyClientCredentials")
    def test_get_client_returns_spotify_instance(
        self,
        _mock_credentials_class: Mock,
        mock_spotify_class: Mock,
        mock_config: Mock,
        mock_spotify_client: MagicMock,
    ) -> None:
        """get_client returns the configured Spotify client instance."""
        # Arrange
        mock_spotify_class.return_value = mock_spotify_client
        manager = SpotifyTokenManager(
            client_id=VALID_CLIENT_ID,
            client_secret=VALID_CLIENT_SECRET,
            config=mock_config,
        )

        # Act
        client = manager.get_client()

        # Assert
        assert client is mock_spotify_client


class TestSpotifyTokenManagerWithEnvVars:
    """Tests for SpotifyTokenManager using environment variables."""

    @patch("apps.pipeline.enrichment.extractors.spotify_token_manager.spotipy.Spotify")
    @patch("apps.pipeline.enrichment.extractors.spotify_token_manager.SpotifyClientCredentials")
    @patch.dict(
        "os.environ",
        {
            "SPOTIFY_CLIENT_ID": VALID_CLIENT_ID,
            "SPOTIFY_CLIENT_SECRET": VALID_CLIENT_SECRET,
        },
    )
    def test_init_uses_env_vars_when_params_not_provided(
        self,
        _mock_credentials_class: Mock,
        mock_spotify_class: Mock,
        mock_config: Mock,
        mock_spotify_client: MagicMock,
    ) -> None:
        """SpotifyTokenManager uses environment variables when parameters not provided."""
        # Arrange
        mock_spotify_class.return_value = mock_spotify_client

        # Act
        manager = SpotifyTokenManager(config=mock_config)

        # Assert
        assert manager.client_id == VALID_CLIENT_ID
        assert manager.client_secret == VALID_CLIENT_SECRET

    @patch("apps.pipeline.enrichment.extractors.spotify_token_manager.spotipy.Spotify")
    @patch("apps.pipeline.enrichment.extractors.spotify_token_manager.SpotifyClientCredentials")
    def test_init_uses_config_timeout_when_not_provided(
        self,
        _mock_credentials_class: Mock,
        mock_spotify_class: Mock,
        mock_config: Mock,
        mock_spotify_client: MagicMock,
    ) -> None:
        """SpotifyTokenManager uses config timeout when timeout parameter not provided."""
        # Arrange
        mock_spotify_class.return_value = mock_spotify_client
        mock_config.spotify_timeout_seconds = CUSTOM_TIMEOUT

        # Act
        manager = SpotifyTokenManager(
            client_id=VALID_CLIENT_ID,
            client_secret=VALID_CLIENT_SECRET,
            config=mock_config,
        )

        # Assert
        assert manager.timeout == CUSTOM_TIMEOUT


class TestSpotifyConfigStandalone:
    """Tests for SpotifyConfig standalone usage without DATABASE_URL."""

    def test_spotify_config_does_not_require_database_url(self) -> None:
        """SpotifyConfig can be created without DATABASE_URL environment variable.

        This test verifies the fix for the bug where SpotifyTokenManager
        required DATABASE_URL even for standalone usage (e.g., frontend search).
        """
        # Act - should not raise ValueError
        config = SpotifyConfig()

        # Assert
        assert config.spotify_max_retries == 3
        assert config.spotify_timeout_seconds == 30

    def test_spotify_config_accepts_custom_values(self) -> None:
        """SpotifyConfig accepts custom timeout and retry values."""
        # Act
        config = SpotifyConfig(spotify_max_retries=5, spotify_timeout_seconds=60)

        # Assert
        assert config.spotify_max_retries == 5
        assert config.spotify_timeout_seconds == 60

    @patch("apps.pipeline.enrichment.extractors.spotify_token_manager.spotipy.Spotify")
    @patch("apps.pipeline.enrichment.extractors.spotify_token_manager.SpotifyClientCredentials")
    def test_token_manager_works_without_database_url(
        self,
        _mock_credentials_class: Mock,
        mock_spotify_class: Mock,
        mock_spotify_client: MagicMock,
    ) -> None:
        """SpotifyTokenManager works without DATABASE_URL when using SpotifyConfig.

        This test verifies the fix for the bug where instantiating SpotifyExtractor()
        in apps/frontend/api/edit_routes.py failed because _get_default_config()
        tried to create a WorkerConfig with empty DATABASE_URL.
        """
        # Arrange
        mock_spotify_class.return_value = mock_spotify_client
        spotify_config = SpotifyConfig()

        # Act - should not raise ValueError about DATABASE_URL
        manager = SpotifyTokenManager(
            client_id=VALID_CLIENT_ID,
            client_secret=VALID_CLIENT_SECRET,
            config=spotify_config,
        )

        # Assert
        assert manager.client is mock_spotify_client
        assert manager.timeout == 30  # Default from SpotifyConfig

    @patch("apps.pipeline.enrichment.extractors.spotify_token_manager.spotipy.Spotify")
    @patch("apps.pipeline.enrichment.extractors.spotify_token_manager.SpotifyClientCredentials")
    @patch.dict("os.environ", {}, clear=True)
    def test_token_manager_default_config_without_database_url(
        self,
        _mock_credentials_class: Mock,
        mock_spotify_class: Mock,
        mock_spotify_client: MagicMock,
    ) -> None:
        """SpotifyTokenManager with no config uses SpotifyConfig defaults (no DATABASE_URL needed).

        This is the critical test for the bug fix - when config=None is passed,
        _get_default_config() should return a SpotifyConfig, not a WorkerConfig.
        """
        # Arrange
        mock_spotify_class.return_value = mock_spotify_client

        # Clear the cached default config to ensure fresh creation
        import apps.pipeline.enrichment.extractors.spotify_token_manager as stm

        stm._DEFAULT_CONFIG = None

        # Act - should not raise ValueError about DATABASE_URL
        manager = SpotifyTokenManager(
            client_id=VALID_CLIENT_ID,
            client_secret=VALID_CLIENT_SECRET,
            config=None,  # Explicitly pass None to trigger default config
        )

        # Assert
        assert manager.client is mock_spotify_client
        assert manager.timeout == 30  # Default from SpotifyConfig


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
