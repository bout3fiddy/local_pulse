"""
Combined Detection & Vision Worker Configuration

Purpose:
    Configuration for unified detection+vision service.
    Merges config from ingestion and vision workers.
"""

import logging
import os
from dataclasses import dataclass
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class CombinedWorkerConfig:
    """
    Configuration for combined detection & vision worker.
    
    @param database_url: PostgreSQL connection string
    @param vision_model: Vision model identifier
    @param vision_api_key: OpenRouter or Moonshot API key
    @param moondream_api_key: Moondream API key for detection
    @param storage_dir: Base directory for poster storage
    @param similarity_threshold: SSCD similarity threshold for deduplication
    @param batch_size: Number of posters to process per batch
    @param gcs_bucket: Google Cloud Storage bucket name
    """
    database_url: str
    vision_model: str = "google/gemini-2.5-flash-lite-preview-09-2025"
    vision_api_key: Optional[str] = None
    moondream_api_key: Optional[str] = None
    storage_dir: str = "storage/posters"
    similarity_threshold: float = 0.90
    batch_size: int = 40
    gcs_bucket: str = "localpulse-posters"
    
    def __post_init__(self):
        """Validate required configuration."""
        if not self.database_url:
            raise ValueError("DATABASE_URL is required")
        
        if not self.vision_api_key:
            logger.warning("Vision API key not set - vision analysis will fail")
        
        if not self.moondream_api_key:
            logger.warning("Moondream API key not set - poster detection will fail")


def load_config() -> CombinedWorkerConfig:
    """
    Load configuration from environment variables.
    
    @return: CombinedWorkerConfig instance
    @raises ValueError: If required variables are missing
    """
    # Load from .env if available
    try:
        from dotenv import load_dotenv
        load_dotenv()
    except ImportError:
        pass
    
    config = CombinedWorkerConfig(
        database_url=os.getenv("DATABASE_URL", ""),
        vision_model=os.getenv("MULTIMODAL_MODEL") or os.getenv("VISION_MODEL", "google/gemini-2.5-flash-lite-preview-09-2025"),
        vision_api_key=os.getenv("OPENROUTER_API_KEY") or os.getenv("MOONSHOT_API_KEY"),
        moondream_api_key=os.getenv("MOONDREAM_API_KEY"),
        storage_dir=os.getenv("STORAGE_DIR", "storage/posters"),
        similarity_threshold=float(os.getenv("SIMILARITY_THRESHOLD", "0.90")),
        batch_size=int(os.getenv("BATCH_SIZE", "40")),
        gcs_bucket=os.getenv("GCS_BUCKET_NAME", "localpulse-posters")
    )
    
    logger.info(f"Combined worker configured:")
    logger.info(f"  Vision model: {config.vision_model}")
    logger.info(f"  Similarity threshold: {config.similarity_threshold}")
    logger.info(f"  Storage: {config.storage_dir}")
    
    return config

