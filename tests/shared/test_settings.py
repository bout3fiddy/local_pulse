"""
Tests for shared settings behavior and alias handling.
"""

import os
from unittest.mock import patch

from local_pulse.shared.settings import get_settings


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


def test_multimodal_model_accepts_vision_model_alias() -> None:
    with patch.dict(os.environ, {"VISION_MODEL": "vision-alias-model"}, clear=True):
        settings = get_settings()
        assert settings.multimodal_model == "vision-alias-model"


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


def test_auth_provider_settings_strip_wrapping_quotes_from_environment() -> None:
    with patch.dict(
        os.environ,
        {
            "AUTH_PROVIDER": '"hanko"',
            "HANKO_API_URL": '"https://test-uuid.hanko.io"',
        },
        clear=True,
    ):
        settings = get_settings()

    assert settings.auth_provider == "hanko"
    assert settings.hanko_api_url == "https://test-uuid.hanko.io"
