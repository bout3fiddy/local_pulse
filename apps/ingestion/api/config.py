"""
Ingestion Configuration

Purpose:
    Configuration dataclasses for ingestion pipeline components.

@summary: Configuration for ingestion services
"""

import os
from dataclasses import dataclass, field

# Default batch size for processing posters. Set to 40 to balance throughput
# with memory usage and API rate limits during concurrent enrichment operations.
DEFAULT_BATCH_SIZE = 40


@dataclass
class CombinedConfig:
    """
    Configuration for CombinedProcessor (Stage 1 ingestion).

    Uses field(default_factory=...) to defer os.getenv() evaluation until
    instantiation time, ensuring .env file is loaded before reading env vars.
    """

    database_url: str = field(default_factory=lambda: os.getenv("SUPABASE_DATABASE_URL", ""))
    vision_model: str = field(
        default_factory=lambda: os.getenv(
            "MULTIMODAL_MODEL", "google/gemini-2.5-flash-lite-preview-09-2025"
        )
    )
    vision_api_key: str = field(default_factory=lambda: os.getenv("OPENROUTER_API_KEY", ""))
    storage_dir: str = field(
        default_factory=lambda: os.getenv("POSTER_STORAGE_DIR", "storage/posters")
    )
    similarity_threshold: float = field(
        default_factory=lambda: float(os.getenv("SSCD_THRESHOLD", "0.90"))
    )
    batch_size: int = field(
        default_factory=lambda: int(os.getenv("BATCH_SIZE", str(DEFAULT_BATCH_SIZE)))
    )
    gcs_bucket: str = field(
        default_factory=lambda: os.getenv("GCS_BUCKET_NAME", "localpulse-posters")
    )
