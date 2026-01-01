"""Frontend configuration."""

from __future__ import annotations

import logging
import os

from dotenv import load_dotenv
from pydantic_settings import BaseSettings

from apps.shared.constants import INGESTION_API_URL, SITE_URL
from apps.shared.gcp_secrets import get_secret

load_dotenv()

logger = logging.getLogger(__name__)

DEFAULT_APP_NAME = "Local Pulse"
DEFAULT_POSTER_STORAGE_DIR = "storage/posters"


def get_supabase_url() -> str | None:
    """Get Supabase URL (env or Secret Manager)."""
    return get_secret("SUPABASE_URL")


def get_supabase_browser_url() -> str | None:
    """Get browser-accessible Supabase URL (falls back to SUPABASE_URL)."""
    url = os.getenv("SUPABASE_BROWSER_URL")
    return url or get_supabase_url()


def get_supabase_anon_key() -> str | None:
    """Get Supabase publishable/anon key for frontend."""
    return get_secret("SUPABASE_PUBLISHABLE_KEY")


def get_supabase_secret_key() -> str | None:
    """Get Supabase service role key for backend."""
    return get_secret("SUPABASE_SECRET_KEY")


def get_supabase_database_url() -> str | None:
    """Get Supabase database URL (env or Secret Manager)."""
    return get_secret("SUPABASE_DATABASE_URL")


def get_poster_storage_dir() -> str:
    """Get local poster storage directory for serving poster images."""
    return os.getenv("POSTER_STORAGE_DIR", DEFAULT_POSTER_STORAGE_DIR)


def is_visual_test_mode() -> bool:
    return os.getenv("VISUAL_TEST_MODE", "false").lower() == "true"


class Settings(BaseSettings):
    """Application settings."""

    database_url: str | None = None
    app_name: str = os.getenv("APP_NAME", DEFAULT_APP_NAME)
    site_url: str = SITE_URL
    ingestion_api_url: str = INGESTION_API_URL
    debug: bool = os.getenv("DEBUG", "false").lower() == "true"
    visual_test_mode: bool = is_visual_test_mode()

    class Config:
        env_file = ".env"
        case_sensitive = False
        extra = "ignore"


def get_google_places_api_key() -> str | None:
    """Get Google Places API key (env or Secret Manager)."""
    key = get_secret("GOOGLE_PLACES_API_KEY")
    if not key:
        logger.warning("Google Places API key not found")
    return key


def get_settings() -> Settings:
    """Get application settings with Supabase database URL."""
    settings = Settings()
    settings.database_url = get_supabase_database_url()

    if os.getenv("LOCAL_MODE") == "true":
        settings.ingestion_api_url = os.getenv("INGESTION_API_URL", INGESTION_API_URL)
        logger.info("LOCAL_MODE enabled; using ingestion API: %s", settings.ingestion_api_url)

    if not settings.database_url:
        if settings.visual_test_mode:
            logger.warning("VISUAL_TEST_MODE: running without database")
            return settings
        raise ValueError(
            "SUPABASE_DATABASE_URL not found. Set it in env or Secret Manager."
        )

    if "@" in settings.database_url:
        host_part = settings.database_url.split("@")[1].split("/")[0]
        logger.info("Database: Supabase (%s)", host_part)
    else:
        logger.info("Database: Supabase")

    return settings
