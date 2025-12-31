"""Frontend configuration."""

import logging
import os

# Load .env file BEFORE any os.getenv() calls
from dotenv import load_dotenv

load_dotenv()

from google.cloud import secretmanager  # noqa: E402
from pydantic_settings import BaseSettings  # noqa: E402

logger = logging.getLogger(__name__)

PROJECT_ID = "localpulse-469114"


def get_secret_from_gcp(secret_name: str, project_id: str = PROJECT_ID) -> str | None:
    """
    Fetch secret from Google Cloud Secret Manager.

    @type secret_name: str
    @param secret_name: Name of the secret in Secret Manager

    @type project_id: str
    @param project_id: GCP project ID

    @rtype: Optional[str]
    @return: Secret value or None if not found
    """
    try:
        client = secretmanager.SecretManagerServiceClient()
        name = f"projects/{project_id}/secrets/{secret_name}/versions/latest"
        response = client.access_secret_version(request={"name": name})
        secret_value = response.payload.data.decode("UTF-8")
        logger.info(f"✅ Loaded secret '{secret_name}' from Secret Manager")
        return secret_value
    except Exception as e:
        logger.debug(f"Secret '{secret_name}' not in Secret Manager: {e}")
        return None


def get_supabase_url() -> str | None:
    """
    Get Supabase URL (from env or Secret Manager).

    This is the internal URL used by backend services. In Docker environments,
    this may be a Docker-internal hostname (e.g., http://supabase-kong:8000).

    @rtype: Optional[str]
    @return: Supabase project URL
    """
    url = os.getenv("SUPABASE_URL")
    if not url:
        url = get_secret_from_gcp("SUPABASE_URL")
    return url


def get_supabase_browser_url() -> str | None:
    """
    Get Supabase URL for browser clients (from env or fallback to SUPABASE_URL).

    In Docker environments, browsers cannot resolve Docker-internal hostnames
    like 'supabase-kong'. This function returns the browser-accessible URL
    (e.g., http://localhost:54321) for use in frontend auth configuration.

    Falls back to SUPABASE_URL if SUPABASE_BROWSER_URL is not set, which works
    correctly in non-Docker environments (local dev or production).

    @rtype: Optional[str]
    @return: Browser-accessible Supabase URL
    """
    url = os.getenv("SUPABASE_BROWSER_URL")
    if not url:
        # Fall back to standard SUPABASE_URL (works for non-Docker environments)
        url = get_supabase_url()
    return url


def get_supabase_anon_key() -> str | None:
    """
    Get Supabase publishable/anon key for frontend (from env or Secret Manager).

    @rtype: Optional[str]
    @return: Supabase anon key
    """
    key = os.getenv("SUPABASE_PUBLISHABLE_KEY")
    if not key:
        key = get_secret_from_gcp("SUPABASE_PUBLISHABLE_KEY")
    return key


def get_supabase_secret_key() -> str | None:
    """
    Get Supabase service role key for backend (from env or Secret Manager).

    @rtype: Optional[str]
    @return: Supabase secret key
    """
    key = os.getenv("SUPABASE_SECRET_KEY")
    if not key:
        key = get_secret_from_gcp("SUPABASE_SECRET_KEY")
    return key


def get_supabase_database_url() -> str | None:
    """
    Get Supabase database URL (from env or Secret Manager).

    @rtype: Optional[str]
    @return: PostgreSQL connection string for Supabase
    """
    url = os.getenv("SUPABASE_DATABASE_URL")
    if not url:
        url = get_secret_from_gcp("SUPABASE_DATABASE_URL")
    return url


def get_poster_storage_dir() -> str:
    """
    Get local poster storage directory for serving poster images.

    @rtype: str
    @return: Poster storage directory path
    """
    return os.getenv("POSTER_STORAGE_DIR", "storage/posters")


def is_visual_test_mode() -> bool:
    return os.getenv("VISUAL_TEST_MODE", "false").lower() == "true"


class Settings(BaseSettings):
    """
    Application settings.

    @type database_url: str
    @ivar database_url: PostgreSQL connection string (Supabase)
    """

    # Database configuration (Supabase)
    database_url: str | None = None

    # Application
    app_name: str = "Local Pulse"
    site_url: str = os.getenv("SITE_URL", "https://www.localpulse.nl")
    ingestion_api_url: str = os.getenv(
        "INGESTION_API_URL",
        "https://ingestion-api-940133235587.europe-west1.run.app",  # Production default
    )
    debug: bool = os.getenv("DEBUG", "false").lower() == "true"
    visual_test_mode: bool = is_visual_test_mode()

    class Config:
        env_file = ".env"
        case_sensitive = False
        extra = "ignore"


def get_google_places_api_key() -> str | None:
    """
    Get Google Places API key (from env or Secret Manager).

    @rtype: Optional[str]
    @return: Google Places API key
    """
    key = os.getenv("GOOGLE_PLACES_API_KEY")
    if not key:
        key = get_secret_from_gcp("GOOGLE_PLACES_API_KEY")
    if not key:
        logger.warning("⚠️ Google Places API key not found in env or Secret Manager")
    return key


def get_settings() -> Settings:
    """
    Get application settings with Supabase database URL.

    Database URL is loaded from environment variable or GCP Secret Manager.

    @rtype: Settings
    @return: Application settings instance
    """
    settings = Settings()

    # Get Supabase database URL (env first, then Secret Manager)
    settings.database_url = get_supabase_database_url()

    # FORCE LOCAL OVERRIDE for ingestion API
    if os.getenv("LOCAL_MODE") == "true":
        settings.ingestion_api_url = os.getenv("INGESTION_API_URL", "http://localhost:8001")
        logger.info(
            f"🏠 LOCAL_MODE detected! Forcing ingestion API URL to: {settings.ingestion_api_url}"
        )

    if not settings.database_url:
        if settings.visual_test_mode:
            logger.warning("⚠️ VISUAL_TEST_MODE: Running without database (mock data)")
            return settings
        raise ValueError(
            "SUPABASE_DATABASE_URL not found. "
            "Set it in .env (local) or GCP Secret Manager (production)."
        )

    # Log connection info (masked)
    if "@" in settings.database_url:
        host_part = settings.database_url.split("@")[1].split("/")[0]
        logger.info(f"✅ Database: Supabase ({host_part})")
    else:
        logger.info("✅ Database: Supabase")

    return settings
