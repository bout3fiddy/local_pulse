"""Tests for frontend configuration helpers."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import patch

import pytest

from local_pulse.public_runtime import config as frontend_config

APP_NAME = "Local Pulse"
INGESTION_URL = "https://ingestion.test"
SUPABASE_URL = "https://supabase.test"
SUPABASE_SECRET = "secret-key"
SUPABASE_PUBLISHABLE = "publishable-key"
SUPABASE_DB_URL = "postgresql://user:pass@host/db"
POSTER_STORAGE_DIR = "/tmp/posters"


def test_getters_return_settings_values(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(frontend_config.settings, "supabase_url", SUPABASE_URL)
    monkeypatch.setattr(frontend_config.settings, "supabase_browser_url", None)
    monkeypatch.setattr(frontend_config.settings, "supabase_publishable_key", SUPABASE_PUBLISHABLE)
    monkeypatch.setattr(frontend_config.settings, "supabase_secret_key", SUPABASE_SECRET)
    monkeypatch.setattr(frontend_config.settings, "supabase_database_url", SUPABASE_DB_URL)
    monkeypatch.setattr(frontend_config.settings, "poster_storage_dir", POSTER_STORAGE_DIR)
    monkeypatch.setattr(frontend_config.settings, "visual_test_mode", True)

    assert frontend_config.get_supabase_url() == SUPABASE_URL
    assert frontend_config.get_supabase_browser_url() == SUPABASE_URL
    assert frontend_config.get_supabase_anon_key() == SUPABASE_PUBLISHABLE
    assert frontend_config.get_supabase_secret_key() == SUPABASE_SECRET
    assert frontend_config.get_supabase_database_url() == SUPABASE_DB_URL
    assert frontend_config.get_poster_storage_dir() == POSTER_STORAGE_DIR
    assert frontend_config.is_visual_test_mode() is True


def test_get_google_places_api_key_warns_when_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(frontend_config.settings, "google_places_api_key", None)

    with patch.object(frontend_config.logger, "warning") as mock_warning:
        key = frontend_config.get_google_places_api_key(warn_if_missing=True)

    assert key is None
    mock_warning.assert_called_once()


def test_get_google_places_api_key_no_warning_when_disabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(frontend_config.settings, "google_places_api_key", None)

    with patch.object(frontend_config.logger, "warning") as mock_warning:
        key = frontend_config.get_google_places_api_key(warn_if_missing=False)

    assert key is None
    mock_warning.assert_not_called()


def test_get_settings_allows_visual_test_mode_without_database() -> None:
    mock_settings = SimpleNamespace(
        local_mode=False,
        ingestion_api_url=INGESTION_URL,
        supabase_database_url=None,
        visual_test_mode=True,
    )

    with patch("local_pulse.public_runtime.config.get_shared_settings", return_value=mock_settings):
        resolved = frontend_config.get_settings()

    assert resolved is mock_settings


def test_get_settings_raises_without_database_when_not_visual() -> None:
    mock_settings = SimpleNamespace(
        local_mode=False,
        ingestion_api_url=INGESTION_URL,
        supabase_database_url=None,
        visual_test_mode=False,
    )

    with patch("local_pulse.public_runtime.config.get_shared_settings", return_value=mock_settings):
        with pytest.raises(ValueError, match="SUPABASE_DATABASE_URL"):
            frontend_config.get_settings()


def test_get_settings_logs_local_mode_and_database_host() -> None:
    mock_settings = SimpleNamespace(
        local_mode=True,
        ingestion_api_url=INGESTION_URL,
        supabase_database_url=SUPABASE_DB_URL,
        visual_test_mode=False,
    )

    with (
        patch("local_pulse.public_runtime.config.get_shared_settings", return_value=mock_settings),
        patch.object(frontend_config.logger, "info") as mock_info,
    ):
        resolved = frontend_config.get_settings()

    assert resolved is mock_settings
    assert mock_info.call_count >= 1
