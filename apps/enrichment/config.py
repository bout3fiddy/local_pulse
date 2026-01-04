"""
Enrichment Worker Configuration

Purpose:
    Manages environment variables and configuration for the enrichment worker.
    Validates required API keys and provides sensible defaults.

    Uses automatic secret detection:
    - Cloud Run: Fetches from Google Secret Manager
    - Local: Loads from .env file
"""

import logging
from dataclasses import dataclass

from apps.shared.constants import ENTITY_CACHE_TTL_DAYS
from apps.shared.settings import settings

logger = logging.getLogger(__name__)


# LLM temperature constants
VISION_TEMPERATURE = 0.1
CONSOLIDATION_TEMPERATURE = 0.2
COMPILER_TEMPERATURE = 0.3
SCRAPER_TEMPERATURE = 0.3

# GCS URL constants for image path conversion
GCS_URI_PREFIX = "gs://"
GCS_PUBLIC_URL_PREFIX = "https://storage.googleapis.com/"

# External API URL constants (configurable via environment)
GOOGLE_PLACES_API_URL = settings.google_places_api_url
OPENROUTER_API_URL = settings.openrouter_api_url


@dataclass
class WorkerConfig:
    """
    Configuration for enrichment worker.

    @param database_url: PostgreSQL connection string
    @param polling_interval: Seconds between database polls
    @param batch_size: Number of posters to process per batch
    @param storage_dir: Base directory for poster storage
    @param openrouter_api_key: OpenRouter API key for LLM calls
    @param text_model: Text model for synthesis and compilation (REQUIRED via TEXT_MODEL env var)
    @param multimodal_model: Vision model identifier (REQUIRED via MULTIMODAL_MODEL env var)
    @param google_places_api_key: Google Places API key
    @param spotify_client_id: Spotify API client ID
    @param spotify_client_secret: Spotify API client secret
    @param venue_provider: Venue lookup provider identifier
    @param photon_api_url: Photon geocoder API base URL
    @param photon_timeout_seconds: Photon geocoder timeout in seconds
    @param photon_language: Photon geocoder language hint
    @param scraper_model: Cheap model for scraper consolidation
    @param compiler_max_tokens: Max tokens for compiler output
    @param consolidation_max_tokens: Max tokens for consolidation output
    @param scraper_max_tokens: Max tokens for scraper consolidation output
    @param vision_max_tokens: Max tokens for vision output
    @param openrouter_max_retries: Max retries for OpenRouter API calls
    @param openrouter_retry_backoff_base_seconds: Base backoff seconds for OpenRouter retries
    @param openrouter_retry_backoff_max_seconds: Max backoff seconds for OpenRouter retries
    """

    database_url: str
    polling_interval: int = 60
    batch_size: int = 40
    storage_dir: str = "/app/storage/posters"

    # Required API keys and models (must be set via environment variables)
    openrouter_api_key: str | None = None
    text_model: str | None = None
    scraper_model: str | None = None
    multimodal_model: str | None = None

    # Optional enrichment API keys
    google_places_api_key: str | None = None
    spotify_client_id: str | None = None
    spotify_client_secret: str | None = None
    venue_provider: str = settings.venue_provider
    photon_api_url: str = settings.photon_api_url
    photon_timeout_seconds: float = settings.photon_timeout_seconds
    photon_language: str | None = settings.photon_language

    # LLM output limits
    compiler_max_tokens: int = settings.compiler_max_tokens
    consolidation_max_tokens: int = settings.consolidation_max_tokens
    scraper_max_tokens: int = settings.scraper_max_tokens
    vision_max_tokens: int = settings.vision_max_tokens

    # OpenRouter retry configuration
    openrouter_max_retries: int = settings.openrouter_max_retries
    openrouter_retry_backoff_base_seconds: float = settings.openrouter_retry_backoff_base_seconds
    openrouter_retry_backoff_max_seconds: float = settings.openrouter_retry_backoff_max_seconds

    # Cache configuration
    entity_cache_ttl_days: int = ENTITY_CACHE_TTL_DAYS

    # Spotify API configuration
    spotify_max_retries: int = 3
    spotify_timeout_seconds: int = 30

    def __post_init__(self) -> None:
        """Validate required configuration."""
        if not self.database_url:
            raise ValueError("DATABASE_URL is required")

        if not self.openrouter_api_key:
            logger.warning("OPENROUTER_API_KEY not set - enrichment will fail")

        if not self.text_model:
            logger.warning("TEXT_MODEL not set - text synthesis and compilation will fail")

        if not self.multimodal_model:
            logger.warning("MULTIMODAL_MODEL not set - vision analysis will fail")

    @property
    def enabled_providers(self) -> list[str]:
        """
        Derive list of enabled enrichment providers based on available API keys.

        Spotify and venue lookup providers are supported.
        """
        providers = []
        if self.spotify_client_id and self.spotify_client_secret:
            providers.append("spotify")
        if self.venue_provider == "google_places" and self.google_places_api_key:
            providers.append("google_places")
        if self.venue_provider == "photon":
            providers.append("photon")
        return providers


def load_config() -> WorkerConfig:
    """
    Load configuration using automatic secret detection.

    Secrets are fetched from:
    - Google Secret Manager (if running in Cloud Run)
    - .env file (if running locally)

    @return: WorkerConfig instance
    @raises ValueError: If required environment variables are missing
    """
    # Load all secrets using automatic detection
    config = WorkerConfig(
        database_url=settings.supabase_database_url or "",
        polling_interval=settings.polling_interval_seconds,
        batch_size=settings.batch_size,
        storage_dir=settings.storage_dir,
        # API keys and models from Secret Manager or .env (no hardcoded defaults)
        openrouter_api_key=settings.openrouter_api_key,
        text_model=settings.text_model,
        scraper_model=settings.scraper_model,
        multimodal_model=settings.multimodal_model,
        google_places_api_key=settings.google_places_api_key,
        spotify_client_id=settings.spotify_client_id,
        spotify_client_secret=settings.spotify_client_secret,
        venue_provider=settings.venue_provider,
        photon_api_url=settings.photon_api_url,
        photon_timeout_seconds=settings.photon_timeout_seconds,
        photon_language=settings.photon_language,
        # Spotify API timeouts (configurable via environment)
        spotify_timeout_seconds=settings.spotify_timeout_seconds,
        # LLM output limits
        compiler_max_tokens=settings.compiler_max_tokens,
        consolidation_max_tokens=settings.consolidation_max_tokens,
        scraper_max_tokens=settings.scraper_max_tokens,
        vision_max_tokens=settings.vision_max_tokens,
        # OpenRouter retry configuration
        openrouter_max_retries=settings.openrouter_max_retries,
        openrouter_retry_backoff_base_seconds=settings.openrouter_retry_backoff_base_seconds,
        openrouter_retry_backoff_max_seconds=settings.openrouter_retry_backoff_max_seconds,
    )

    enabled_providers = config.enabled_providers
    logger.info(
        f"✅ Worker configured with {len(enabled_providers)} providers: {', '.join(enabled_providers)}"
    )

    if not enabled_providers:
        logger.warning(
            "⚠️  No enrichment providers configured - only basic vision analysis will run"
        )

    return config
