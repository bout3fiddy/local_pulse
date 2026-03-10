"""
Tests for shared settings behavior and alias handling.
"""

import os
from unittest.mock import patch

from local_pulse.shared.settings import DEFAULT_SENTRY_API_TOKEN, get_settings


def test_database_url_field_accepts_database_url_env() -> None:
    with patch.dict(
        os.environ,
        {"DATABASE_URL": "postgresql://user:pass@localhost:5432/db"},
        clear=True,
    ):
        settings = get_settings()
        assert settings.database_url == "postgresql://user:pass@localhost:5432/db"


def test_database_url_field_does_not_accept_supabase_database_url_alias() -> None:
    with patch.dict(
        os.environ,
        {"SUPABASE_DATABASE_URL": "postgresql://user:pass@localhost:5432/db"},
        clear=True,
    ):
        settings = get_settings()
        assert settings.database_url is None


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


def test_settings_do_not_eagerly_fetch_optional_analytics_tokens() -> None:
    requested: list[str] = []

    def _fake_get_secret(name: str, *_args: object, **_kwargs: object) -> str | None:
        requested.append(name)
        return None

    with patch("local_pulse.shared.settings.get_secret", side_effect=_fake_get_secret):
        with patch.dict(os.environ, {}, clear=True):
            settings = get_settings()

    assert settings.sentry_api_token == DEFAULT_SENTRY_API_TOKEN
    assert settings.openrouter_analytics_api_key is None
    assert "SENTRY_API_TOKEN" not in requested
    assert "OPENROUTER_PROVISIONING_KEY" not in requested
    assert "GCP_BILLING_ACCESS_TOKEN" not in requested
    assert "GA4_ACCESS_TOKEN" not in requested


def test_settings_domains_facade_maps_runtime_and_url_values() -> None:
    with patch.dict(
        os.environ,
        {
            "APP_NAME": "Local Pulse Staging",
            "ENVIRONMENT": "staging",
            "SITE_URL": "https://staging.localpulse.nl",
            "INGESTION_API_URL": "https://staging.localpulse.nl/ingestion",
            "HOST": "0.0.0.0",
            "PORT": "8080",
        },
        clear=True,
    ):
        settings = get_settings()

    assert settings.domains.runtime.app_name == "Local Pulse Staging"
    assert settings.domains.runtime.environment == "staging"
    assert settings.domains.runtime.host_override == "0.0.0.0"
    assert settings.domains.runtime.port_override == 8080
    assert settings.domains.urls.site_url == "https://staging.localpulse.nl"
    assert settings.domains.urls.ingestion_api_url == "https://staging.localpulse.nl/ingestion"
    assert settings.app_name == settings.domains.runtime.app_name
    assert settings.site_url == settings.domains.urls.site_url


def test_settings_domains_facade_maps_media_and_auth_values() -> None:
    with patch.dict(
        os.environ,
        {
            "AUTH_BYPASS": "true",
            "AUTH_BYPASS_IN_TESTS": "true",
            "AUTH_BYPASS_USER_EMAIL": "tester@example.com",
            "AUTH_BYPASS_USER_ID": "11111111-1111-1111-1111-111111111111",
            "AUTH_BYPASS_TOKEN": "test-token",
            "AVATAR_BUCKET_NAME": "avatars-bucket",
            "DRAFTS_BUCKET_NAME": "drafts-bucket",
            "MAX_POSTER_MEDIA_FILES": "5",
        },
        clear=True,
    ):
        settings = get_settings()

    assert settings.domains.auth.auth_bypass is True
    assert settings.domains.auth.auth_bypass_in_tests is True
    assert settings.domains.auth.auth_bypass_user_email == "tester@example.com"
    assert settings.domains.media.avatar_bucket_name == "avatars-bucket"
    assert settings.domains.media.drafts_bucket_name == "drafts-bucket"
    assert settings.domains.media.max_poster_media_files == 5
    assert settings.auth_bypass == settings.domains.auth.auth_bypass
    assert settings.avatar_bucket_name == settings.domains.media.avatar_bucket_name


def test_r2_settings_strip_wrapping_quotes_from_environment() -> None:
    with patch.dict(
        os.environ,
        {
            "R2_ACCOUNT_ID": '"quoted-account"',
            "R2_BUCKET_NAME": '"quoted-bucket"',
            "R2_PUBLIC_URL": '"https://pub.example.r2.dev"',
            "POSTER_CDN_PUBLIC_URL": '"https://cdn.example.com/posters"',
        },
        clear=True,
    ):
        settings = get_settings()

    assert settings.r2_account_id == "quoted-account"
    assert settings.r2_bucket_name == "quoted-bucket"
    assert settings.r2_public_url == "https://pub.example.r2.dev"
    assert settings.poster_cdn_public_url == "https://cdn.example.com/posters"


def test_workos_settings_strip_wrapping_quotes_from_environment() -> None:
    with patch.dict(
        os.environ,
        {
            "WORKOS_CLIENT_ID": '"client_quoted123"',
            "WORKOS_REDIRECT_URI": '"https://localpulse.nl/auth/callback"',
        },
        clear=True,
    ):
        settings = get_settings()

    assert settings.workos_client_id == "client_quoted123"
    assert settings.workos_redirect_uri == "https://localpulse.nl/auth/callback"
    assert settings.domains.auth.workos_client_id == "client_quoted123"
    assert settings.domains.auth.workos_redirect_uri == "https://localpulse.nl/auth/callback"
