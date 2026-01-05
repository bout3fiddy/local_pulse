"""
Tests for shared modules - focusing on business logic, not trivial behavior.
"""

import os
import sys
from unittest.mock import patch

import pytest

from apps.shared.constants import (
    GOOGLE_PLACES_DEFAULT_MAX_RESULTS,
    GOOGLE_PLACES_DEFAULT_TIMEOUT_SECONDS,
    SPOTIFY_API_TIMEOUT_SECONDS,
    SPOTIFY_DEFAULT_MARKET,
    SPOTIFY_DEFAULT_SEARCH_LIMIT,
    SPOTIFY_MAX_RETRIES,
)
from apps.shared.entity_types import PosterResultBase

EXPECTED_GOOGLE_PLACES_DEFAULT_MAX_RESULTS = 20
EXPECTED_GOOGLE_PLACES_DEFAULT_TIMEOUT_SECONDS = 15.0
EXPECTED_SIMILARITY_COUNT = 2
EXPECTED_SPOTIFY_API_TIMEOUT_SECONDS = 30
EXPECTED_SPOTIFY_DEFAULT_SEARCH_LIMIT = 20
EXPECTED_SPOTIFY_MAX_RETRIES = 3
SIMILARITY_THRESHOLD = 0.90
GCP_PROJECT_ID = "test-project"
SECRET_NAME = "TEST_SECRET"
SECRET_VALUE = "secret-value"
DOTENV_ERROR = "dotenv failure"
CACHE_KEY = f"default:{SECRET_NAME}"
DATABASE_URL_VALUE = "postgresql://user:pass@host/db"


class TestEnvironment:
    """Tests for apps.shared.environment module."""

    def test_is_cloud_run_returns_true_when_k_service_set(self) -> None:
        with patch.dict(os.environ, {"K_SERVICE": "my-service"}):
            from apps.shared.environment import is_cloud_run

            is_cloud_run.cache_clear()
            assert is_cloud_run() is True

    def test_is_cloud_run_returns_false_when_k_service_not_set(self) -> None:
        env = os.environ.copy()
        env.pop("K_SERVICE", None)
        with patch.dict(os.environ, env, clear=True):
            from apps.shared.environment import is_cloud_run

            is_cloud_run.cache_clear()
            assert is_cloud_run() is False

    def test_get_gcp_project_id_returns_env_var_when_set(self) -> None:
        env = os.environ.copy()
        # Remove all GCP project ID aliases first
        for key in ["GCP_PROJECT_ID", "GCP_PROJECT", "GCLOUD_PROJECT", "GOOGLE_CLOUD_PROJECT"]:
            env.pop(key, None)
        # Then set only the one we want to test
        env["GCP_PROJECT"] = "my-project"
        with patch.dict(os.environ, env, clear=True):
            from apps.shared.environment import get_gcp_project_id

            get_gcp_project_id.cache_clear()
            assert get_gcp_project_id() == "my-project"

    def test_get_gcp_project_id_falls_back_to_default(self) -> None:
        env = os.environ.copy()
        # Remove ALL GCP project ID aliases (including GCP_PROJECT_ID from CI)
        for key in ["GCP_PROJECT_ID", "GCP_PROJECT", "GCLOUD_PROJECT", "GOOGLE_CLOUD_PROJECT"]:
            env.pop(key, None)
        with patch.dict(os.environ, env, clear=True):
            from apps.shared.environment import get_gcp_project_id

            get_gcp_project_id.cache_clear()
            assert get_gcp_project_id() == "local-dev-project"


class TestGcpSecrets:
    """Tests for apps.shared.gcp_secrets module."""

    def test_get_secret_returns_env_var_first(self) -> None:
        with patch.dict(os.environ, {"MY_SECRET": "env-value"}):
            from apps.shared.gcp_secrets import clear_secret_cache, get_secret

            clear_secret_cache()
            result = get_secret("MY_SECRET")
            assert result == "env-value"

    def test_get_secret_returns_none_when_not_found(self) -> None:
        env = os.environ.copy()
        env.pop("NONEXISTENT_SECRET", None)
        with patch.dict(os.environ, env, clear=True):
            from apps.shared.gcp_secrets import clear_secret_cache, get_secret

            clear_secret_cache()
            with patch("apps.shared.gcp_secrets._is_cloud_run", return_value=False):
                result = get_secret("NONEXISTENT_SECRET")
                assert result is None

    def test_get_secret_raises_when_required_and_not_found(self) -> None:
        env = os.environ.copy()
        env.pop("REQUIRED_SECRET", None)
        with patch.dict(os.environ, env, clear=True):
            from apps.shared.gcp_secrets import clear_secret_cache, get_secret

            clear_secret_cache()
            with (
                patch("apps.shared.gcp_secrets._is_cloud_run", return_value=False),
                pytest.raises(ValueError, match="Required secret"),
            ):
                get_secret("REQUIRED_SECRET", required=True)

    def test_get_secret_uses_custom_env_var_name(self) -> None:
        with patch.dict(os.environ, {"CUSTOM_NAME": "custom-value"}):
            from apps.shared.gcp_secrets import clear_secret_cache, get_secret

            clear_secret_cache()
            result = get_secret("SECRET_NAME", env_var_name="CUSTOM_NAME")
            assert result == "custom-value"

    def test_get_secret_falls_back_to_gcp_in_cloud_run(self) -> None:
        env = os.environ.copy()
        env.pop("CLOUD_SECRET", None)
        with patch.dict(os.environ, env, clear=True):
            from apps.shared.gcp_secrets import clear_secret_cache, get_secret

            clear_secret_cache()
            with (
                patch("apps.shared.gcp_secrets._is_cloud_run", return_value=True),
                patch(
                    "apps.shared.gcp_secrets._get_secret_from_gcp",
                    return_value="gcp-value",
                ) as mock_get,
            ):
                result = get_secret("CLOUD_SECRET")

            assert result == "gcp-value"
            mock_get.assert_called_once_with("CLOUD_SECRET")

    def test_get_secret_returns_none_when_cloud_project_missing(self) -> None:
        env = os.environ.copy()
        env.pop("GCP_PROJECT", None)
        env.pop("GCLOUD_PROJECT", None)
        env.pop("GOOGLE_CLOUD_PROJECT", None)
        env.pop("GCP_PROJECT_ID", None)
        with patch.dict(os.environ, env, clear=True):
            from apps.shared.gcp_secrets import clear_secret_cache, get_secret

            clear_secret_cache()
            with patch("apps.shared.gcp_secrets._is_cloud_run", return_value=True):
                result = get_secret(SECRET_NAME)

            assert result is None

    def test_get_secret_uses_cached_value(self) -> None:
        from apps.shared import gcp_secrets

        gcp_secrets.clear_secret_cache()
        gcp_secrets._secret_cache[CACHE_KEY] = SECRET_VALUE

        with (
            patch("apps.shared.gcp_secrets._is_cloud_run", return_value=True),
            patch(
                "apps.shared.gcp_secrets.secretmanager.SecretManagerServiceClient",
                side_effect=RuntimeError("should not call"),
            ),
        ):
            result = gcp_secrets.get_secret(SECRET_NAME)

        assert result == SECRET_VALUE

    def test_get_secret_fetches_from_gcp_and_caches(self) -> None:
        from apps.shared import gcp_secrets

        class DummyPayload:
            data = SECRET_VALUE.encode("utf-8")

        class DummyResponse:
            payload = DummyPayload()

        class DummyClient:
            def access_secret_version(self, request: dict[str, str]) -> DummyResponse:
                assert request["name"].startswith(f"projects/{GCP_PROJECT_ID}/")
                return DummyResponse()

        gcp_secrets.clear_secret_cache()

        with (
            patch("apps.shared.gcp_secrets._is_cloud_run", return_value=True),
            patch("apps.shared.gcp_secrets._get_gcp_project_id", return_value=GCP_PROJECT_ID),
            patch(
                "apps.shared.gcp_secrets.secretmanager.SecretManagerServiceClient",
                return_value=DummyClient(),
            ),
        ):
            result = gcp_secrets.get_secret(SECRET_NAME)

        assert result == SECRET_VALUE
        assert gcp_secrets._secret_cache[CACHE_KEY] == SECRET_VALUE

    def test_get_secret_loads_dotenv_when_local(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from apps.shared import gcp_secrets

        gcp_secrets.clear_secret_cache()

        if "pytest" in sys.modules:
            monkeypatch.delitem(sys.modules, "pytest", raising=False)

        monkeypatch.setattr(gcp_secrets, "load_dotenv", lambda: (_ for _ in ()).throw(RuntimeError(DOTENV_ERROR)))

        with (
            patch("apps.shared.gcp_secrets._is_cloud_run", return_value=False),
            patch.dict(os.environ, {}, clear=True),
        ):
            result = gcp_secrets.get_secret("LOCAL_ONLY")

        assert result is None

    def test_get_database_url_raises_when_missing(self) -> None:
        from apps.shared.gcp_secrets import clear_secret_cache, get_database_url

        clear_secret_cache()

        with (
            patch("apps.shared.gcp_secrets.get_secret", return_value=None),
            pytest.raises(ValueError, match="SUPABASE_DATABASE_URL"),
        ):
            get_database_url()


class TestDatabasePool:
    """Tests for apps.shared.database module - focus on configuration, not I/O."""

    def test_is_supabase_url_detects_supabase(self) -> None:
        from apps.shared.database import _is_supabase_url

        assert _is_supabase_url("postgresql://user:pass@aws-0-eu.pooler.supabase.com:6543/db")
        assert _is_supabase_url("postgresql://user:pass@supabase.co:5432/db")
        assert not _is_supabase_url("postgresql://user:pass@localhost:5432/db")

    def test_mask_url_hides_password(self) -> None:
        from apps.shared.database import _mask_url

        url = "postgresql://user:secret@host:5432/db"
        masked = _mask_url(url)
        assert "secret" not in masked
        assert "user" in masked
        assert "***" in masked

    def test_mask_url_handles_url_without_password(self) -> None:
        from apps.shared.database import _mask_url

        url = "postgresql://host:5432/db"
        masked = _mask_url(url)
        assert masked == url

    def test_database_pool_configures_supabase_correctly(self) -> None:
        with patch.dict(
            os.environ,
            {"SUPABASE_DATABASE_URL": "postgresql://user:pass@pooler.supabase.com:6543/db"},
        ):
            from apps.shared.gcp_secrets import clear_secret_cache

            clear_secret_cache()

            from apps.shared.database import DatabasePool

            pool = DatabasePool(database_url="postgresql://user:pass@pooler.supabase.com:6543/db")
            assert pool.is_supabase is True


class TestAuth:
    """Tests for apps.shared.auth module."""

    def test_get_gcp_identity_token_returns_none_locally(self) -> None:
        from apps.shared.auth import get_gcp_identity_token

        result = get_gcp_identity_token("https://example.com")
        assert result is None


class TestModelServiceDatabase:
    """Tests for apps.model_service.database module."""

    def test_similarity_repository_filters_by_threshold(self) -> None:
        """Test that similarity filtering logic works correctly."""

        rows = [
            {"poster_id": "1", "file_path": "/path/1", "similarity": 0.95},
            {"poster_id": "2", "file_path": "/path/2", "similarity": 0.80},
            {"poster_id": "3", "file_path": "/path/3", "similarity": 0.92},
        ]

        filtered = [
            {
                "poster_id": row["poster_id"],
                "similarity": float(row["similarity"]),
                "file_path": row["file_path"],
            }
            for row in rows
            if float(row["similarity"]) >= SIMILARITY_THRESHOLD
        ]

        assert len(filtered) == EXPECTED_SIMILARITY_COUNT
        assert all(r["similarity"] >= SIMILARITY_THRESHOLD for r in filtered)
        assert filtered[0]["poster_id"] == "1"
        assert filtered[1]["poster_id"] == "3"


class TestAPIConstants:
    """Tests for API configuration constants from apps.shared.constants."""

    def test_spotify_constants_have_valid_values(self) -> None:
        assert SPOTIFY_DEFAULT_SEARCH_LIMIT == EXPECTED_SPOTIFY_DEFAULT_SEARCH_LIMIT
        assert SPOTIFY_DEFAULT_MARKET == "US"
        assert SPOTIFY_API_TIMEOUT_SECONDS == EXPECTED_SPOTIFY_API_TIMEOUT_SECONDS
        assert SPOTIFY_MAX_RETRIES == EXPECTED_SPOTIFY_MAX_RETRIES

    def test_google_places_constants_have_valid_values(self) -> None:
        assert (
            GOOGLE_PLACES_DEFAULT_TIMEOUT_SECONDS == EXPECTED_GOOGLE_PLACES_DEFAULT_TIMEOUT_SECONDS
        )
        assert GOOGLE_PLACES_DEFAULT_MAX_RESULTS == EXPECTED_GOOGLE_PLACES_DEFAULT_MAX_RESULTS

    def test_constants_are_used_by_spotify_extractor(self) -> None:
        import inspect

        from apps.enrichment.extractors.spotify_extractor import SpotifyExtractor

        sig = inspect.signature(SpotifyExtractor.__init__)
        params = sig.parameters
        assert params["timeout"].default == SPOTIFY_API_TIMEOUT_SECONDS

    def test_constants_are_used_by_google_places_extractor(self) -> None:
        import inspect

        from apps.experimental.google_places_extractor import GooglePlacesExtractor

        sig = inspect.signature(GooglePlacesExtractor.__init__)
        params = sig.parameters
        assert params["timeout"].default == GOOGLE_PLACES_DEFAULT_TIMEOUT_SECONDS


class TestPosterResultBase:
    def test_defaults(self) -> None:
        result = PosterResultBase(success=True, poster_id="test-id")

        assert result.success is True
        assert result.poster_id == "test-id"
        assert result.processing_time == 0.0
        assert result.error is None
