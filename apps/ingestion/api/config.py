"""
Ingestion Configuration

Purpose:
    Configuration dataclasses for ingestion pipeline components.

@summary: Configuration for ingestion services
"""

from dataclasses import dataclass, field

from apps.shared.settings import DEFAULT_GCS_BUCKET_NAME, DEFAULT_MULTIMODAL_MODEL, settings

# Default batch size for processing posters. Set to 40 to balance throughput
# with memory usage and API rate limits during concurrent enrichment operations.
DEFAULT_BATCH_SIZE = 40


@dataclass
class CombinedConfig:
    """
    Configuration for CombinedProcessor (Stage 1 ingestion).

    Uses field(default_factory=...) to defer settings evaluation until
    instantiation time, ensuring environment overrides are loaded before use.
    """

    database_url: str = field(default_factory=lambda: settings.supabase_database_url or "")
    vision_model: str = field(
        default_factory=lambda: settings.multimodal_model or DEFAULT_MULTIMODAL_MODEL
    )
    vision_api_key: str = field(default_factory=lambda: settings.openrouter_api_key or "")
    storage_dir: str = field(default_factory=lambda: settings.poster_storage_dir)
    similarity_threshold: float = field(default_factory=lambda: settings.sscd_threshold)
    batch_size: int = field(default_factory=lambda: settings.batch_size)
    gcs_bucket: str = field(
        default_factory=lambda: settings.gcs_bucket_name or DEFAULT_GCS_BUCKET_NAME
    )
