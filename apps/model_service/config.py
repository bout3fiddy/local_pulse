"""
Model Service Configuration
"""

import os
from dataclasses import dataclass


@dataclass
class ModelServiceConfig:
    """Configuration for model service."""

    # Model settings
    model_name: str = "mobilenet_v3_large"
    embedding_dim: int = 960

    # Similarity search settings
    similarity_threshold: float = 0.90
    top_n_similar: int = 5

    # Database
    database_url: str = ""

    # Server settings (0.0.0.0 required for container networking)
    host: str = "0.0.0.0"  # nosec B104
    port: int = 8080

    @classmethod
    def from_env(cls) -> "ModelServiceConfig":
        """Load configuration from environment variables."""
        return cls(
            model_name=os.getenv("MODEL_NAME", "mobilenet_v3_large"),
            embedding_dim=int(os.getenv("EMBEDDING_DIM", "960")),
            similarity_threshold=float(os.getenv("SIMILARITY_THRESHOLD", "0.90")),
            top_n_similar=int(os.getenv("TOP_N_SIMILAR", "5")),
            database_url=os.getenv("SUPABASE_DATABASE_URL", ""),
            host=os.getenv("HOST", "0.0.0.0"),  # nosec B104
            port=int(os.getenv("PORT", "8080")),
        )


def load_config() -> ModelServiceConfig:
    """Load configuration from environment."""
    return ModelServiceConfig.from_env()
