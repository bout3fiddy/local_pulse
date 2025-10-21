"""
Vision Worker Configuration

Purpose:
    Manages environment variables and configuration for vision worker.
    Simple, stable configuration that rarely changes.
"""

import logging
import os
from dataclasses import dataclass
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class VisionConfig:
    """
    Configuration for vision worker.
    
    @param database_url: PostgreSQL connection string
    @type database_url: str
    @param vision_model: Vision model identifier
    @type vision_model: str
    @param vision_api_key: OpenRouter or Moonshot API key
    @type vision_api_key: str
    @param batch_size: Number of posters to process per batch
    @type batch_size: int
    @param gcs_bucket: Google Cloud Storage bucket name
    @type gcs_bucket: str
    @param prompt_version: Prompt version for tracking iterations
    @type prompt_version: str
    """
    database_url: str
    vision_model: str = "google/gemini-2.5-flash-lite-preview-09-2025"
    vision_api_key: Optional[str] = None
    batch_size: int = 40
    gcs_bucket: str = "localpulse-posters"
    prompt_version: str = "v1"
    
    def __post_init__(self):
        """Validate required configuration."""
        if not self.database_url:
            raise ValueError("DATABASE_URL is required")
        
        if not self.vision_api_key:
            logger.warning("Vision API key not set - vision analysis will fail")
    
    def get_model_info(self) -> dict:
        """
        Get vision model information.
        
        @return: Model metadata
        @rtype: dict
        """
        return {
            "model": self.vision_model,
            "prompt_version": self.prompt_version,
            "provider": "openrouter" if "google/" in self.vision_model else "moonshot"
        }


def load_config() -> VisionConfig:
    """
    Load configuration from environment variables.
    
    Supports both .env file (local) and environment variables (cloud).
    
    @return: VisionConfig instance
    @rtype: VisionConfig
    @raises ValueError: If required variables are missing
    """
    # Load from .env if available
    try:
        from dotenv import load_dotenv
        load_dotenv()
    except ImportError:
        pass
    
    config = VisionConfig(
        database_url=os.getenv("DATABASE_URL", ""),
        vision_model=os.getenv("MULTIMODAL_MODEL") or os.getenv("VISION_MODEL", "google/gemini-2.5-flash-lite-preview-09-2025"),
        vision_api_key=os.getenv("OPENROUTER_API_KEY") or os.getenv("MOONSHOT_API_KEY"),
        batch_size=int(os.getenv("BATCH_SIZE", "40")),
        gcs_bucket=os.getenv("GCS_BUCKET_NAME", "localpulse-posters"),
        prompt_version=os.getenv("PROMPT_VERSION", "v1")
    )
    
    logger.info(f"Vision worker configured: {config.vision_model} (prompt {config.prompt_version})")
    
    return config

