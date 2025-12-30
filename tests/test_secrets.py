"""
Tests for apps/enrichment/secrets.py

Tests the load_all_secrets function that loads secrets from Secret Manager
(Cloud Run) or .env (local) and sets them as environment variables.
"""

import os
from unittest.mock import patch

# Number of secrets loaded by load_all_secrets function
EXPECTED_SECRET_COUNT = 8

# Minimum number of info log calls expected
MIN_INFO_LOG_CALLS = 2


class TestLoadAllSecrets:
    """Tests for load_all_secrets function."""

    def test_load_all_secrets_cloud_run_mode(self) -> None:
        """Test that secrets are loaded from Secret Manager in Cloud Run mode."""
        mock_secrets = {
            "SUPABASE_DATABASE_URL": "postgresql://cloud-db",
            "OPENROUTER_API_KEY": "cloud-openrouter-key",
            "TEXT_MODEL": "cloud-text-model",
            "MULTIMODAL_MODEL": "cloud-multimodal-model",
            "GOOGLE_PLACES_API_KEY": "cloud-places-key",
            "SPOTIFY_CLIENT_ID": "cloud-spotify-id",
            "SPOTIFY_CLIENT_SECRET": "cloud-spotify-secret",
            "EXA_API_KEY": "cloud-exa-key",
        }

        def mock_get_secret(name: str) -> str | None:
            return mock_secrets.get(name)

        with (
            patch("apps.enrichment.secrets.is_cloud_run", return_value=True) as mock_is_cloud_run,
            patch(
                "apps.enrichment.secrets.get_secret", side_effect=mock_get_secret
            ) as mock_get_secret_fn,
            patch.dict(os.environ, {}, clear=True),
        ):
            from apps.enrichment.secrets import load_all_secrets

            result = load_all_secrets()

            mock_is_cloud_run.assert_called_once()
            assert mock_get_secret_fn.call_count == EXPECTED_SECRET_COUNT

            assert result["DATABASE_URL"] == "postgresql://cloud-db"
            assert result["OPENROUTER_API_KEY"] == "cloud-openrouter-key"
            assert result["TEXT_MODEL"] == "cloud-text-model"
            assert result["MULTIMODAL_MODEL"] == "cloud-multimodal-model"
            assert result["GOOGLE_PLACES_API_KEY"] == "cloud-places-key"
            assert result["SPOTIFY_CLIENT_ID"] == "cloud-spotify-id"
            assert result["SPOTIFY_CLIENT_SECRET"] == "cloud-spotify-secret"
            assert result["EXA_API_KEY"] == "cloud-exa-key"

    def test_load_all_secrets_local_mode(self) -> None:
        """Test that secrets are loaded from .env in local mode."""
        mock_secrets = {
            "SUPABASE_DATABASE_URL": "postgresql://local-db",
            "OPENROUTER_API_KEY": "local-openrouter-key",
            "TEXT_MODEL": "local-text-model",
            "MULTIMODAL_MODEL": "local-multimodal-model",
            "GOOGLE_PLACES_API_KEY": "local-places-key",
            "SPOTIFY_CLIENT_ID": "local-spotify-id",
            "SPOTIFY_CLIENT_SECRET": "local-spotify-secret",
            "EXA_API_KEY": "local-exa-key",
        }

        def mock_get_secret(name: str) -> str | None:
            return mock_secrets.get(name)

        with (
            patch("apps.enrichment.secrets.is_cloud_run", return_value=False) as mock_is_cloud_run,
            patch(
                "apps.enrichment.secrets.get_secret", side_effect=mock_get_secret
            ) as mock_get_secret_fn,
            patch.dict(os.environ, {}, clear=True),
        ):
            from apps.enrichment.secrets import load_all_secrets

            result = load_all_secrets()

            mock_is_cloud_run.assert_called_once()
            assert mock_get_secret_fn.call_count == EXPECTED_SECRET_COUNT

            assert result["DATABASE_URL"] == "postgresql://local-db"
            assert result["OPENROUTER_API_KEY"] == "local-openrouter-key"
            assert result["TEXT_MODEL"] == "local-text-model"
            assert result["MULTIMODAL_MODEL"] == "local-multimodal-model"
            assert result["GOOGLE_PLACES_API_KEY"] == "local-places-key"
            assert result["SPOTIFY_CLIENT_ID"] == "local-spotify-id"
            assert result["SPOTIFY_CLIENT_SECRET"] == "local-spotify-secret"
            assert result["EXA_API_KEY"] == "local-exa-key"

    def test_load_all_secrets_handles_missing_gracefully(self) -> None:
        """Test that missing secrets don't crash the function."""
        mock_secrets = {
            "SUPABASE_DATABASE_URL": "postgresql://db",
            "OPENROUTER_API_KEY": "openrouter-key",
        }

        def mock_get_secret(name: str) -> str | None:
            return mock_secrets.get(name)

        with (
            patch("apps.enrichment.secrets.is_cloud_run", return_value=True),
            patch("apps.enrichment.secrets.get_secret", side_effect=mock_get_secret),
            patch.dict(os.environ, {}, clear=True),
        ):
            from apps.enrichment.secrets import load_all_secrets

            result = load_all_secrets()

            assert result["DATABASE_URL"] == "postgresql://db"
            assert result["OPENROUTER_API_KEY"] == "openrouter-key"
            assert result["TEXT_MODEL"] is None
            assert result["MULTIMODAL_MODEL"] is None
            assert result["GOOGLE_PLACES_API_KEY"] is None
            assert result["SPOTIFY_CLIENT_ID"] is None
            assert result["SPOTIFY_CLIENT_SECRET"] is None
            assert result["EXA_API_KEY"] is None

    def test_load_all_secrets_sets_environment_variables(self) -> None:
        """Test that loaded secrets are set as environment variables."""
        mock_secrets = {
            "SUPABASE_DATABASE_URL": "postgresql://test-db",
            "OPENROUTER_API_KEY": "test-openrouter-key",
            "TEXT_MODEL": "test-text-model",
            "MULTIMODAL_MODEL": None,
            "GOOGLE_PLACES_API_KEY": "test-places-key",
            "SPOTIFY_CLIENT_ID": None,
            "SPOTIFY_CLIENT_SECRET": "test-spotify-secret",
            "EXA_API_KEY": "test-exa-key",
        }

        def mock_get_secret(name: str) -> str | None:
            return mock_secrets.get(name)

        test_environ: dict[str, str] = {}

        with (
            patch("apps.enrichment.secrets.is_cloud_run", return_value=True),
            patch("apps.enrichment.secrets.get_secret", side_effect=mock_get_secret),
            patch.dict(os.environ, test_environ, clear=True),
        ):
            from apps.enrichment.secrets import load_all_secrets

            load_all_secrets()

            assert os.environ.get("DATABASE_URL") == "postgresql://test-db"
            assert os.environ.get("OPENROUTER_API_KEY") == "test-openrouter-key"
            assert os.environ.get("TEXT_MODEL") == "test-text-model"
            assert os.environ.get("GOOGLE_PLACES_API_KEY") == "test-places-key"
            assert os.environ.get("SPOTIFY_CLIENT_SECRET") == "test-spotify-secret"
            assert os.environ.get("EXA_API_KEY") == "test-exa-key"
            assert "MULTIMODAL_MODEL" not in os.environ
            assert "SPOTIFY_CLIENT_ID" not in os.environ

    def test_load_all_secrets_returns_correct_structure(self) -> None:
        """Test that the return value has the expected keys."""
        mock_secrets = {
            "SUPABASE_DATABASE_URL": "db-url",
            "OPENROUTER_API_KEY": "key1",
            "TEXT_MODEL": "model1",
            "MULTIMODAL_MODEL": "model2",
            "GOOGLE_PLACES_API_KEY": "key2",
            "SPOTIFY_CLIENT_ID": "id1",
            "SPOTIFY_CLIENT_SECRET": "secret1",
            "EXA_API_KEY": "key3",
        }

        def mock_get_secret(name: str) -> str | None:
            return mock_secrets.get(name)

        with (
            patch("apps.enrichment.secrets.is_cloud_run", return_value=False),
            patch("apps.enrichment.secrets.get_secret", side_effect=mock_get_secret),
            patch.dict(os.environ, {}, clear=True),
        ):
            from apps.enrichment.secrets import load_all_secrets

            result = load_all_secrets()

            expected_keys = {
                "DATABASE_URL",
                "OPENROUTER_API_KEY",
                "TEXT_MODEL",
                "MULTIMODAL_MODEL",
                "GOOGLE_PLACES_API_KEY",
                "SPOTIFY_CLIENT_ID",
                "SPOTIFY_CLIENT_SECRET",
                "EXA_API_KEY",
            }
            assert set(result.keys()) == expected_keys

    def test_load_all_secrets_logs_loaded_and_missing(self) -> None:
        """Test that logging correctly reports loaded and missing secrets."""
        mock_secrets = {
            "SUPABASE_DATABASE_URL": "db-url",
            "OPENROUTER_API_KEY": "key1",
        }

        def mock_get_secret(name: str) -> str | None:
            return mock_secrets.get(name)

        with (
            patch("apps.enrichment.secrets.is_cloud_run", return_value=True),
            patch("apps.enrichment.secrets.get_secret", side_effect=mock_get_secret),
            patch("apps.enrichment.secrets.logger") as mock_logger,
            patch.dict(os.environ, {}, clear=True),
        ):
            from apps.enrichment.secrets import load_all_secrets

            load_all_secrets()

            info_calls = mock_logger.info.call_args_list
            assert len(info_calls) >= MIN_INFO_LOG_CALLS

            mock_logger.warning.assert_called_once()
            warning_call = mock_logger.warning.call_args[0][0]
            assert "Missing secrets" in warning_call
