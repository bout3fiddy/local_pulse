"""
Tests for shared settings behavior and alias handling.
"""

import os
from unittest.mock import patch

from apps.shared.settings import DEFAULT_SENTRY_API_TOKEN, get_settings


def test_database_url_alias_returns_supabase_database_url() -> None:
    with patch.dict(
        os.environ,
        {"SUPABASE_DATABASE_URL": "postgresql://user:pass@localhost:5432/db"},
        clear=True,
    ):
        settings = get_settings()
        assert settings.database_url == "postgresql://user:pass@localhost:5432/db"
        assert settings.supabase_database_url == "postgresql://user:pass@localhost:5432/db"


def test_poster_storage_dir_falls_back_to_storage_dir() -> None:
    with patch.dict(os.environ, {"STORAGE_DIR": "/app/storage/posters"}, clear=True):
        settings = get_settings()
        assert settings.poster_storage_dir == "/app/storage/posters"
        assert settings.storage_dir == "/app/storage/posters"


def test_multimodal_model_accepts_vision_model_alias() -> None:
    with patch.dict(os.environ, {"VISION_MODEL": "vision-alias-model"}, clear=True):
        settings = get_settings()
        assert settings.multimodal_model == "vision-alias-model"


def test_openrouter_analytics_key_uses_provisioning_only() -> None:
    with patch.dict(
        os.environ,
        {
            "OPENROUTER_API_KEY": "or-api-key",
            "OPENROUTER_ANALYTICS_API_KEY": "or-analytics-key",
        },
        clear=True,
    ):
        settings = get_settings()
        assert settings.openrouter_analytics_api_key is None


def test_openrouter_analytics_key_uses_provisioning_key() -> None:
    with patch.dict(
        os.environ,
        {"OPENROUTER_PROVISIONING_KEY": "or-provisioning-key"},
        clear=True,
    ):
        settings = get_settings()
        assert settings.openrouter_analytics_api_key == "or-provisioning-key"


def test_settings_do_not_eagerly_fetch_optional_admin_tokens() -> None:
    requested: list[str] = []

    def _fake_get_secret(name: str, *_args: object, **_kwargs: object) -> str | None:
        requested.append(name)
        return None

    with patch("apps.shared.settings.get_secret", side_effect=_fake_get_secret):
        with patch.dict(os.environ, {}, clear=True):
            settings = get_settings()

    assert settings.sentry_api_token == DEFAULT_SENTRY_API_TOKEN
    assert settings.openrouter_analytics_api_key is None
    assert "SENTRY_API_TOKEN" not in requested
    assert "OPENROUTER_PROVISIONING_KEY" not in requested
    assert "GCP_BILLING_ACCESS_TOKEN" not in requested
    assert "GA4_ACCESS_TOKEN" not in requested
