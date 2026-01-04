"""Frontend configuration."""

from __future__ import annotations

import logging

from apps.shared.settings import Settings, settings
from apps.shared.settings import get_settings as get_shared_settings

logger = logging.getLogger(__name__)


def get_supabase_url() -> str | None:
    """Get Supabase URL (env or Secret Manager)."""
    return settings.supabase_url


def get_supabase_browser_url() -> str | None:
    """Get browser-accessible Supabase URL (falls back to SUPABASE_URL)."""
    return settings.supabase_browser_url or settings.supabase_url


def get_supabase_anon_key() -> str | None:
    """Get Supabase publishable/anon key for frontend."""
    return settings.supabase_publishable_key


def get_supabase_secret_key() -> str | None:
    """Get Supabase service role key for backend."""
    return settings.supabase_secret_key


def get_supabase_database_url() -> str | None:
    """Get Supabase database URL (env or Secret Manager)."""
    return settings.supabase_database_url


def get_poster_storage_dir() -> str:
    """Get local poster storage directory for serving poster images."""
    return settings.poster_storage_dir


def is_visual_test_mode() -> bool:
    return settings.visual_test_mode


def get_google_places_api_key(*, warn_if_missing: bool = True) -> str | None:
    """Get Google Places API key (env or Secret Manager)."""
    key = settings.google_places_api_key
    if warn_if_missing and not key:
        logger.warning("Google Places API key not found")
    return key


def get_venue_provider() -> str:
    """Get venue lookup provider identifier."""
    return settings.venue_provider


def get_photon_api_url() -> str:
    """Get Photon API base URL."""
    return settings.photon_api_url


def get_photon_timeout_seconds() -> float:
    """Get Photon request timeout in seconds."""
    return settings.photon_timeout_seconds


def get_photon_language() -> str | None:
    """Get Photon language hint."""
    return settings.photon_language


def get_settings() -> Settings:
    """Get shared settings with frontend-specific validation/logging."""
    resolved = get_shared_settings()

    if resolved.local_mode:
        logger.info("LOCAL_MODE enabled; using ingestion API: %s", resolved.ingestion_api_url)

    if not resolved.supabase_database_url:
        if resolved.visual_test_mode:
            logger.warning("VISUAL_TEST_MODE: running without database")
            return resolved
        raise ValueError("SUPABASE_DATABASE_URL not found. Set it in env or Secret Manager.")

    if "@" in (resolved.supabase_database_url or ""):
        host_part = resolved.supabase_database_url.split("@")[1].split("/")[0]
        logger.info("Database: Supabase (%s)", host_part)
    else:
        logger.info("Database: Supabase")

    return resolved
