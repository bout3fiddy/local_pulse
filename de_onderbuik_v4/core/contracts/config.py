# core/contracts/config.py

"""
Configuration contracts - V4 Clean Architecture

Purpose:
    Clean configuration that matches V4's actual ChromaDB-only architecture.
    No Redis, no Firestore, no Pinecone - just ChromaDB + OpenRouter.

Critical Components:
    - ChromaDBConfig: Local/cloud ChromaDB settings
    - ModelConfig: Gemini 2.5 Flash models via OpenRouter
    - PerformanceConfig: Rate limits and cost controls

Design Decisions:
    - ChromaDB for everything (vectors, structured data, cache, queue)
    - Two Gemini models: Flash Image Preview for images, Flash Lite for text
    - ChromaDB's default embedding model (no OpenAI embeddings)
    - Direct environment variable access with sensible defaults

Dependencies:
    - Used by: Tests and any code that needs structured config
    - Depends on: pydantic-settings for validation
"""

from pydantic_settings import BaseSettings
from pydantic import Field
from typing import Optional

class ChromaDBConfig(BaseSettings):
    """ChromaDB configuration - unified storage for everything."""

    # Local ChromaDB (default)
    persist_directory: str = Field(default="./chromadb_data")
    
    # Cloud ChromaDB (optional)
    host: Optional[str] = Field(None, env="CHROMADB_HOST")
    port: Optional[int] = Field(None, env="CHROMADB_PORT")
    
    # Timeouts
    timeout: float = Field(default=5.0, gt=0)
    
    # Collection settings
    max_batch_size: int = Field(default=100, gt=0)

class ModelConfig(BaseSettings):
    """AI model configuration - Gemini models via OpenRouter."""

    # Required API key (with fallback for testing)
    openrouter_api_key: str = Field(default="missing-openrouter-key", env="OPENROUTER_API_KEY")
    
    # V4 Model Strategy: Two Gemini models
    image_model: str = Field(default="google/gemini-2.5-flash-image-preview")  # For image ingestion
    text_model: str = Field(default="google/gemini-2.5-flash-lite")  # For everything else
    
    # Model settings
    model_timeout: float = Field(default=30.0, gt=0)
    max_tokens: int = Field(default=4000, gt=0)
    temperature: float = Field(default=0.1, ge=0.0, le=2.0)
    
    # Rate limiting
    requests_per_minute: int = Field(default=60, gt=0)
    
    # Cost estimates (for monitoring)
    image_cost_per_request: float = Field(default=0.002)  # ~$2 per 1000 images
    text_cost_per_1k_tokens: float = Field(default=0.0001)  # Very cheap

class PerformanceConfig(BaseSettings):
    """Performance and cost controls."""

    # Circuit breaker
    failure_threshold: int = Field(default=3, gt=0)
    recovery_timeout: int = Field(default=30, gt=0)

    # Cache (ChromaDB-based)
    cache_ttl_seconds: int = Field(default=3600, gt=0)  # 1 hour
    max_cache_entries: int = Field(default=10000, gt=0)

    # Request limits
    max_concurrent_requests: int = Field(default=50, gt=0)
    request_timeout: float = Field(default=30.0, gt=0)

    # Cost protection
    max_cost_per_hour: float = Field(default=5.0, gt=0)
    cost_alert_threshold: float = Field(default=3.0, gt=0)

class V4Config(BaseSettings):
    """Complete V4 system configuration."""

    chromadb: ChromaDBConfig = ChromaDBConfig()
    models: ModelConfig = ModelConfig()
    performance: PerformanceConfig = PerformanceConfig()

    # Environment
    environment: str = Field(default="development")
    debug: bool = Field(default=False)
    log_level: str = Field(default="INFO")

    class Config:
        env_file = ".env"
        case_sensitive = False
