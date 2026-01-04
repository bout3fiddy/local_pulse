"""
Test Suite for WorkerConfig.

Tests the enrichment worker configuration class and its enabled_providers property.

Example Usage:
    uv run pytest tests/test_config.py -v
"""

import pytest

from apps.enrichment.config import WorkerConfig


class TestWorkerConfigEnabledProviders:
    """Test the enabled_providers property."""

    def test_no_providers_when_no_api_keys(self) -> None:
        """No providers enabled when no API keys are configured."""
        config = WorkerConfig(
            database_url="postgresql://localhost/test",
            openrouter_api_key="test-key",
        )
        assert config.enabled_providers == []

    def test_spotify_enabled_with_both_credentials(self) -> None:
        """Spotify is enabled when both client ID and secret are set."""
        config = WorkerConfig(
            database_url="postgresql://localhost/test",
            openrouter_api_key="test-key",
            spotify_client_id="client-id",
            spotify_client_secret="client-secret",
        )
        assert "spotify" in config.enabled_providers

    def test_spotify_not_enabled_with_only_client_id(self) -> None:
        """Spotify is NOT enabled with only client ID (no secret)."""
        config = WorkerConfig(
            database_url="postgresql://localhost/test",
            openrouter_api_key="test-key",
            spotify_client_id="client-id",
        )
        assert "spotify" not in config.enabled_providers

    def test_spotify_not_enabled_with_only_client_secret(self) -> None:
        """Spotify is NOT enabled with only client secret (no ID)."""
        config = WorkerConfig(
            database_url="postgresql://localhost/test",
            openrouter_api_key="test-key",
            spotify_client_secret="client-secret",
        )
        assert "spotify" not in config.enabled_providers

    def test_google_places_enabled_with_api_key(self) -> None:
        """Google Places is enabled when API key is set."""
        config = WorkerConfig(
            database_url="postgresql://localhost/test",
            openrouter_api_key="test-key",
            google_places_api_key="places-key",
        )
        assert "google_places" in config.enabled_providers

    def test_google_places_not_enabled_without_api_key(self) -> None:
        """Google Places is NOT enabled without API key."""
        config = WorkerConfig(
            database_url="postgresql://localhost/test",
            openrouter_api_key="test-key",
        )
        assert "google_places" not in config.enabled_providers

    def test_photon_enabled_with_provider(self) -> None:
        """Photon is enabled when venue_provider is set to photon."""
        config = WorkerConfig(
            database_url="postgresql://localhost/test",
            openrouter_api_key="test-key",
            venue_provider="photon",
            photon_api_url="http://localhost:2322",
        )
        assert "photon" in config.enabled_providers
        assert "google_places" not in config.enabled_providers

    def test_google_places_disabled_when_provider_photon(self) -> None:
        """Google Places is disabled when provider is photon even with API key."""
        config = WorkerConfig(
            database_url="postgresql://localhost/test",
            openrouter_api_key="test-key",
            venue_provider="photon",
            google_places_api_key="places-key",
            photon_api_url="http://localhost:2322",
        )
        assert "photon" in config.enabled_providers
        assert "google_places" not in config.enabled_providers

    def test_all_providers_enabled(self) -> None:
        """All providers enabled when all API keys are configured."""
        config = WorkerConfig(
            database_url="postgresql://localhost/test",
            openrouter_api_key="test-key",
            spotify_client_id="client-id",
            spotify_client_secret="client-secret",
            google_places_api_key="places-key",
        )
        assert len(config.enabled_providers) == 2
        assert "spotify" in config.enabled_providers
        assert "google_places" in config.enabled_providers


class TestWorkerConfigValidation:
    """Test config validation in __post_init__."""

    def test_raises_when_database_url_missing(self) -> None:
        """Raises ValueError when DATABASE_URL is empty."""
        with pytest.raises(ValueError, match="DATABASE_URL is required"):
            WorkerConfig(database_url="")

    def test_accepts_valid_database_url(self) -> None:
        """Accepts valid database URL without raising."""
        config = WorkerConfig(
            database_url="postgresql://localhost/test",
            openrouter_api_key="test-key",
        )
        assert config.database_url == "postgresql://localhost/test"
