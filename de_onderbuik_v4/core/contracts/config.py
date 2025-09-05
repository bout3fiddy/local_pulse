# core/contracts/config.py

"""
Configuration contracts - centralized settings with validation.
"""

from pydantic import BaseSettings, Field, validator
from typing import Optional, Dict, Any
import os

class DatabaseConfig(BaseSettings):
    """Database configuration with fallbacks."""

    # ChromaDB (unified vector and structured data storage)
    chromadb_persist_directory: str = Field(default="./chromadb_data")
    chromadb_host: Optional[str] = Field(None, env="CHROMADB_HOST")  # For cloud deployment
    chromadb_port: Optional[int] = Field(None, env="CHROMADB_PORT")  # For cloud deployment
    chromadb_timeout: float = Field(default=5.0, gt=0)

    # Firestore (structured data - DEPRECATED, kept for migration)
    gcp_project: str = Field(..., env="GCP_PROJECT")
    firestore_timeout: float = Field(default=3.0, gt=0)

    # Redis (caching and sessions)
    redis_url: str = Field(default="redis://localhost:6379")
    redis_timeout: float = Field(default=1.0, gt=0)

class ModelConfig(BaseSettings):
    """AI model configuration with fallbacks."""

    # API Keys for different services
    openrouter_api_key: str = Field(..., env="OPENROUTER_API_KEY")  # For LLM calls
    openai_api_key: Optional[str] = Field(None, env="OPENAI_API_KEY")  # Optional - only if using OpenAI embeddings instead of ChromaDB's free default
    
    # Primary models
    extraction_model: str = Field(default="google/gemini-2.5-flash-lite")  # OpenRouter
    translation_model: str = Field(default="google/gemini-2.5-flash-lite")  # OpenRouter
    embedding_model: str = Field(default="text-embedding-3-small")  # OpenAI only
    
    # Vision model for poster/image analysis
    vision_model: str = Field(default="google/gemini-2.0-flash-exp")  # OpenRouter multimodal
    vision_cost_per_image: float = Field(default=0.00124)  # ~$1.24 per 1000 images

    # Fallback models (cheaper/faster) - all via OpenRouter
    fallback_extraction_model: str = Field(default="google/gemini-2.5-flash-lite")
    fallback_translation_model: str = Field(default="google/gemini-2.5-flash-lite")
    fallback_vision_model: str = Field(default="google/gemini-2.0-flash")  # Cheaper vision fallback

    # Timeouts and limits
    model_timeout: float = Field(default=10.0, gt=0)
    max_tokens_per_request: int = Field(default=4000, gt=0)
    max_requests_per_minute: int = Field(default=100, gt=0)

class PerformanceConfig(BaseSettings):
    """Performance and resilience configuration."""

    # Circuit breaker settings
    failure_threshold: int = Field(default=5, gt=0)
    recovery_timeout: int = Field(default=60, gt=0)

    # Cache settings
    cache_ttl_seconds: int = Field(default=1800, gt=0)
    max_cache_size_mb: int = Field(default=100, gt=0)

    # Request limits
    max_concurrent_requests: int = Field(default=100, gt=0)
    request_timeout: float = Field(default=30.0, gt=0)

    # Cost controls
    max_cost_per_hour: float = Field(default=10.0, gt=0)
    cost_alert_threshold: float = Field(default=5.0, gt=0)

class SystemConfig(BaseSettings):
    """Complete system configuration."""

    database: DatabaseConfig = DatabaseConfig()
    models: ModelConfig = ModelConfig()
    performance: PerformanceConfig = PerformanceConfig()

    # Environment
    environment: str = Field(default="development")
    debug: bool = Field(default=False)

    class Config:
        env_file = ".env"
        case_sensitive = False
