"""
Configuration module for Local Pulse WhatsApp integration.

This module provides centralized configuration management using Pydantic settings,
supporting both environment variables and .env file configuration for Railway deployment.
"""

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """
    Application settings with validation and environment variable support.
    
    Attributes:
        GCP_PROJECT_ID: Google Cloud Project ID
        GCS_BUCKET_NAME: Google Cloud Storage bucket name for poster storage
        FIRESTORE_COLLECTION: Firestore collection name for event data (default: "events")
        TWILIO_ACCOUNT_SID: Twilio Account SID for WhatsApp integration
        TWILIO_AUTH_TOKEN: Twilio Auth Token for WhatsApp integration
    """
    
    GCP_PROJECT_ID: str = "test-project-id"  # Default for testing
    GCS_BUCKET_NAME: str = "test-bucket"  # Default for testing
    FIRESTORE_COLLECTION: str = "events"
    TWILIO_ACCOUNT_SID: str = "test-twilio-sid"  # Default for testing
    TWILIO_AUTH_TOKEN: str = "test-twilio-token"  # Default for testing

    class Config:
        """Pydantic configuration."""
        env_file = ".env"
        env_file_encoding = "utf-8"
        extra = "ignore"  # Ignore extra environment variables


# Global settings instance
settings = Settings()
