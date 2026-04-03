"""
Tests for shared modules - focusing on business logic, not trivial behavior.
"""

import os
from unittest.mock import patch

import pytest

from local_pulse.shared.entity_types import PosterResultBase


class TestEnvironment:
    """Tests for local_pulse.shared.environment module."""

    def test_get_environment_returns_settings_value(self) -> None:
        from local_pulse.shared.environment import get_environment

        get_environment.cache_clear()
        result = get_environment()
        assert isinstance(result, str)
        assert len(result) > 0

class TestSecrets:
    """Tests for local_pulse.shared.secrets module (secret resolution)."""

    def test_get_secret_returns_env_var_first(self) -> None:
        with patch.dict(os.environ, {"MY_SECRET": "env-value"}):
            from local_pulse.shared.secrets import clear_secret_cache, get_secret

            clear_secret_cache()
            result = get_secret("MY_SECRET")
            assert result == "env-value"

    def test_get_secret_returns_none_when_not_found(self) -> None:
        env = os.environ.copy()
        env.pop("NONEXISTENT_SECRET", None)
        with patch.dict(os.environ, env, clear=True):
            from local_pulse.shared.secrets import clear_secret_cache, get_secret

            clear_secret_cache()
            result = get_secret("NONEXISTENT_SECRET")
            assert result is None

    def test_get_secret_raises_when_required_and_not_found(self) -> None:
        env = os.environ.copy()
        env.pop("REQUIRED_SECRET", None)
        with patch.dict(os.environ, env, clear=True):
            from local_pulse.shared.secrets import clear_secret_cache, get_secret

            clear_secret_cache()
            with pytest.raises(ValueError, match="Required secret"):
                get_secret("REQUIRED_SECRET", required=True)

    def test_get_secret_uses_custom_env_var_name(self) -> None:
        with patch.dict(os.environ, {"CUSTOM_NAME": "custom-value"}):
            from local_pulse.shared.secrets import clear_secret_cache, get_secret

            clear_secret_cache()
            result = get_secret("SECRET_NAME", env_var_name="CUSTOM_NAME")
            assert result == "custom-value"

    def test_get_database_url_raises_when_missing(self) -> None:
        from local_pulse.shared.secrets import clear_secret_cache, get_database_url

        clear_secret_cache()

        with (
            patch("local_pulse.shared.secrets.get_secret", return_value=None),
            pytest.raises(ValueError, match="DATABASE_URL"),
        ):
            get_database_url()


class TestDatabasePool:
    """Tests for local_pulse.shared.database module - focus on configuration, not I/O."""

    def test_mask_url_hides_password(self) -> None:
        from local_pulse.shared.db_utils import _mask_url

        url = "postgresql://user:secret@host:5432/db"
        masked = _mask_url(url)
        assert "secret" not in masked
        assert "user" in masked
        assert "***" in masked

    def test_mask_url_handles_url_without_password(self) -> None:
        from local_pulse.shared.db_utils import _mask_url

        url = "postgresql://host:5432/db"
        masked = _mask_url(url)
        assert masked == url

    def test_database_pool_configures_without_supabase_detection(self) -> None:
        with patch.dict(
            os.environ,
            {"DATABASE_URL": "postgresql://user:pass@railway-host:5432/db"},
        ):
            from local_pulse.shared.secrets import clear_secret_cache

            clear_secret_cache()

            from local_pulse.shared.database import DatabasePool

            pool = DatabasePool(database_url="postgresql://user:pass@railway-host:5432/db")
            assert not hasattr(pool, "is_supabase")


class TestPosterResultBase:
    def test_defaults(self) -> None:
        result = PosterResultBase(success=True, poster_id="test-id")

        assert result.success is True
        assert result.poster_id == "test-id"
        assert result.processing_time == 0.0
        assert result.error is None
