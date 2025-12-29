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
import os
from dataclasses import dataclass
from typing import Optional

from apps.enrichment.secrets import load_all_secrets
from apps.shared.constants import ENTITY_CACHE_TTL_DAYS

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
GOOGLE_PLACES_API_URL = os.environ.get(
    "GOOGLE_PLACES_API_URL", "https://places.googleapis.com/v1/places:searchText"
)
OPENROUTER_API_URL = os.environ.get(
    "OPENROUTER_API_URL", "https://openrouter.ai/api/v1/chat/completions"
)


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
    """

    database_url: str
    polling_interval: int = 60
    batch_size: int = 40
    storage_dir: str = "/app/storage/posters"

    # Required API keys and models (must be set via environment variables)
    openrouter_api_key: Optional[str] = None
    text_model: Optional[str] = None
    multimodal_model: Optional[str] = None

    # Optional enrichment API keys
    google_places_api_key: Optional[str] = None
    spotify_client_id: Optional[str] = None
    spotify_client_secret: Optional[str] = None

    # Cache configuration
    entity_cache_ttl_days: int = ENTITY_CACHE_TTL_DAYS

    # Spotify API configuration
    spotify_max_retries: int = 3
    spotify_timeout_seconds: int = 30

    def __post_init__(self):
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

        Only Spotify and Google Places are currently supported.
        """
        providers = []
        if self.spotify_client_id and self.spotify_client_secret:
            providers.append("spotify")
        if self.google_places_api_key:
            providers.append("google_places")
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
    secrets = load_all_secrets()

    config = WorkerConfig(
        database_url=secrets.get("DATABASE_URL", ""),
        polling_interval=int(os.getenv("POLLING_INTERVAL", "60")),
        batch_size=int(secrets.get("BATCH_SIZE", "1")),
        storage_dir=os.getenv("STORAGE_DIR", "/app/storage/posters"),
        # API keys and models from Secret Manager or .env (no hardcoded defaults)
        openrouter_api_key=secrets.get("OPENROUTER_API_KEY"),
        text_model=secrets.get("TEXT_MODEL"),
        multimodal_model=secrets.get("MULTIMODAL_MODEL"),
        google_places_api_key=secrets.get("GOOGLE_PLACES_API_KEY"),
        spotify_client_id=secrets.get("SPOTIFY_CLIENT_ID"),
        spotify_client_secret=secrets.get("SPOTIFY_CLIENT_SECRET"),
        # Spotify API timeouts (configurable via environment)
        spotify_timeout_seconds=int(os.getenv("SPOTIFY_TIMEOUT_SECONDS", "30")),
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
