"""Model service configuration."""

from __future__ import annotations

from dataclasses import dataclass

from apps.shared.settings import settings

LOCAL_DEFAULT_HOST = "0.0.0.0"  # nosec B104
LOCAL_DEFAULT_PORT = 8080


@dataclass(frozen=True)
class ModelServiceConfig:
    """Configuration for model service."""

    model_name: str
    embedding_dim: int
    similarity_threshold: float
    top_n_similar: int
    model_cache_dir: str
    database_url: str
    host: str
    port: int

    @classmethod
    def from_env(cls) -> ModelServiceConfig:
        model_name = settings.model_name
        embedding_dim = settings.embedding_dim
        similarity_threshold = settings.sscd_threshold
        top_n_similar = settings.top_n_similar
        model_cache_dir = settings.model_cache_dir
        database_url = settings.supabase_database_url or ""
        if settings.is_cloud_run and not database_url:
            raise ValueError("SUPABASE_DATABASE_URL environment variable is required in Cloud Run")
        host = settings.resolve_host(LOCAL_DEFAULT_HOST)
        port = settings.resolve_port(LOCAL_DEFAULT_PORT)

        return cls(
            model_name=model_name,
            embedding_dim=embedding_dim,
            similarity_threshold=similarity_threshold,
            top_n_similar=top_n_similar,
            model_cache_dir=model_cache_dir,
            database_url=database_url,
            host=host,
            port=port,
        )


def load_config() -> ModelServiceConfig:
    return ModelServiceConfig.from_env()
