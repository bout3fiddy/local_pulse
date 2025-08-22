"""
Configuration module for Local Pulse WhatsApp integration.

This module provides centralized configuration management using Pydantic settings,
supporting both environment variables and .env file configuration for Railway deployment.
"""

from pydantic_settings import BaseSettings
from pydantic import ConfigDict


class Settings(BaseSettings):
    """
    Application settings with validation and environment variable support.
    
    Attributes:
        GCP_PROJECT_ID: Google Cloud Project ID
        GCS_BUCKET_NAME: Google Cloud Storage bucket name for poster storage
        FIRESTORE_COLLECTION: Firestore collection name for event data (default: "events")
        TWILIO_ACCOUNT_SID: Twilio Account SID for WhatsApp integration
        TWILIO_AUTH_TOKEN: Twilio Auth Token for WhatsApp integration
        TAVILY_API_KEY: Tavily API key for research enrichment
        OPENROUTER_API_KEY: OpenRouter API key for LLM synthesis
        REDIS_URL: Redis URL for Celery broker and backend
    """
    
    GCP_PROJECT_ID: str = "test-project-id"  # Default for testing
    GCS_BUCKET_NAME: str = "test-bucket"  # Default for testing
    FIRESTORE_COLLECTION: str = "events"
    TWILIO_ACCOUNT_SID: str = "test-twilio-sid"  # Default for testing
    TWILIO_AUTH_TOKEN: str = "test-twilio-token"  # Default for testing
    
    # Enrichment pipeline settings
    TAVILY_API_KEY: str = "test-tavily-key"  # Default for testing
    OPENROUTER_API_KEY: str = "test-openrouter-key"  # Default for testing
    REDIS_URL: str = "redis://localhost:6379"  # Default for local development

    model_config = ConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"  # Ignore extra environment variables
    )


# Global settings instance
settings = Settings()
