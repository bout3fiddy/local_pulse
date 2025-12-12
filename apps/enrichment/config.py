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
from typing import Optional

from apps.enrichment.secrets import load_all_secrets

logger = logging.getLogger(__name__)


@dataclass
class WorkerConfig:
    """
    Configuration for enrichment worker.
    
    @param database_url: PostgreSQL connection string
    @param polling_interval: Seconds between database polls
    @param batch_size: Number of posters to process per batch
    @param storage_dir: Base directory for poster storage
    @param openrouter_api_key: OpenRouter API key for LLM calls
    @param multimodal_model: Vision model identifier
    @param google_places_api_key: Google Places API key
    @param spotify_client_id: Spotify API client ID
    @param spotify_client_secret: Spotify API client secret
    @param google_kg_api_key: Google Knowledge Graph API key
    @param tavily_api_key: Tavily search API key
    @param google_cse_id: Google Custom Search Engine ID
    @param google_cse_api_key: Google Custom Search API key
    """
    database_url: str
    polling_interval: int = 60
    batch_size: int = 40
    storage_dir: str = "/app/storage/posters"
    
    # Required API keys
    openrouter_api_key: Optional[str] = None
    multimodal_model: str = "google/gemini-2.0-flash-lite"
    
    # Optional enrichment API keys
    google_places_api_key: Optional[str] = None
    spotify_client_id: Optional[str] = None
    spotify_client_secret: Optional[str] = None
    google_kg_api_key: Optional[str] = None
    tavily_api_key: Optional[str] = None
    google_cse_id: Optional[str] = None
    google_cse_api_key: Optional[str] = None
    exa_api_key: Optional[str] = None
    web_search_provider: str = "exa"
    
    def __post_init__(self):
        """Validate required configuration."""
        if not self.database_url:
            raise ValueError("DATABASE_URL is required")
        
        if not self.openrouter_api_key:
            logger.warning("OPENROUTER_API_KEY not set - enrichment will fail")
    
    def get_enabled_providers(self) -> list[str]:
        """
        Get list of enabled enrichment providers based on available API keys.
        
        @return: List of provider names
        """
        providers = []
        
        if self.spotify_client_id and self.spotify_client_secret:
            providers.append("spotify")
        
        if self.google_places_api_key:
            providers.append("google_places")
        
        if self.google_kg_api_key:
            providers.append("google_kg")
        
        if self.tavily_api_key:
            providers.append("tavily")
        
        if self.exa_api_key:
            providers.append("exa")
        
        if self.google_cse_id and self.google_cse_api_key:
            providers.append("google_cse")
        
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
    import os
    
    # Load all secrets using automatic detection
    secrets = load_all_secrets()
    
    config = WorkerConfig(
        database_url=secrets.get("DATABASE_URL", ""),
        polling_interval=int(os.getenv("POLLING_INTERVAL", "60")),
        batch_size=int(secrets.get("BATCH_SIZE", "40")),
        storage_dir=os.getenv("STORAGE_DIR", "/app/storage/posters"),
        
        # API keys from Secret Manager or .env
        openrouter_api_key=secrets.get("OPENROUTER_API_KEY"),
        multimodal_model=secrets.get("MULTIMODAL_MODEL") or "google/gemini-2.0-flash-lite",
        google_places_api_key=secrets.get("GOOGLE_PLACES_API_KEY"),
        spotify_client_id=secrets.get("SPOTIFY_CLIENT_ID"),
        spotify_client_secret=secrets.get("SPOTIFY_CLIENT_SECRET"),
        google_kg_api_key=secrets.get("GOOGLE_KG_API_KEY"),
        tavily_api_key=secrets.get("TAVILY_API_KEY"),
        google_cse_id=secrets.get("GOOGLE_CSE_ID"),
        google_cse_api_key=secrets.get("GOOGLE_CSE_API_KEY"),
        exa_api_key=secrets.get("EXA_API_KEY"),
        web_search_provider=os.getenv("WEB_SEARCH_PROVIDER", "exa"),
    )
    
    enabled_providers = config.get_enabled_providers()
    logger.info(f"✅ Worker configured with {len(enabled_providers)} providers: {', '.join(enabled_providers)}")
    
    if not enabled_providers:
        logger.warning("⚠️  No enrichment providers configured - only basic vision analysis will run")
    
    return config

