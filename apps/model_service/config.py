"""Model service configuration."""

from __future__ import annotations

import os
from dataclasses import dataclass

from apps.shared.environment import is_cloud_run

LOCAL_DEFAULT_MODEL_NAME = "mobilenet_v3_large"
LOCAL_DEFAULT_EMBEDDING_DIM = 960
LOCAL_DEFAULT_SIMILARITY_THRESHOLD = 0.90
LOCAL_DEFAULT_TOP_N_SIMILAR = 5
LOCAL_DEFAULT_HOST = "0.0.0.0"  # nosec B104
LOCAL_DEFAULT_PORT = 8080


def _env_or_default(name: str, default: str | None) -> str:
    value = os.getenv(name)
    if value:
        return value
    if is_cloud_run() and default is None:
        raise ValueError(f"{name} environment variable is required in Cloud Run")
    if is_cloud_run() and default is not None:
        raise ValueError(f"{name} environment variable is required in Cloud Run")
    return default or ""


@dataclass(frozen=True)
class ModelServiceConfig:
    """Configuration for model service."""

    model_name: str
    embedding_dim: int
    similarity_threshold: float
    top_n_similar: int
    database_url: str
    host: str
    port: int

    @classmethod
    def from_env(cls) -> "ModelServiceConfig":
        model_name = _env_or_default("MODEL_NAME", LOCAL_DEFAULT_MODEL_NAME)
        embedding_dim = int(_env_or_default("EMBEDDING_DIM", str(LOCAL_DEFAULT_EMBEDDING_DIM)))
        similarity_threshold = float(
            _env_or_default("SIMILARITY_THRESHOLD", str(LOCAL_DEFAULT_SIMILARITY_THRESHOLD))
        )
        top_n_similar = int(_env_or_default("TOP_N_SIMILAR", str(LOCAL_DEFAULT_TOP_N_SIMILAR)))
        database_url = _env_or_default("SUPABASE_DATABASE_URL", None)
        host = _env_or_default("HOST", LOCAL_DEFAULT_HOST)
        port = int(_env_or_default("PORT", str(LOCAL_DEFAULT_PORT)))

        return cls(
            model_name=model_name,
            embedding_dim=embedding_dim,
            similarity_threshold=similarity_threshold,
            top_n_similar=top_n_similar,
            database_url=database_url,
            host=host,
            port=port,
        )


def load_config() -> ModelServiceConfig:
    return ModelServiceConfig.from_env()
