"""
Configuration Management for De Onderbuik v3

This module provides type-safe configuration management using Pydantic Settings
with environment variable loading and validation as specified in Phase 1.

Key Features:
- Automatic environment variable loading
- Type validation with clear error messages  
- Secret handling for API keys
- Environment-specific defaults
- Validation on startup to fail fast

@author: De Onderbuik v3 Team
@version: 1.0.0
"""

import os
from typing import Optional

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    Application settings with environment variable loading and validation.
    
    This class defines all configuration parameters required for Phase 1,
    including required API keys, optional performance tuning parameters,
    and feature flags. All settings are validated on instantiation.
    """
    
    model_config = SettingsConfigDict(
        env_file=".env",  # Look for .env file in the current working directory (root when run with poetry)
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore"  # Ignore unknown environment variables
    )
    
    # Required API Keys (will fail fast if missing)
    openrouter_api_key: SecretStr = Field(
        ...,
        description="OpenRouter API key for LLM and embedding services"
    )
    
    pinecone_api_key: SecretStr = Field(
        ...,
        description="Pinecone API key for vector database access"
    )
    
    pinecone_index_name: str = Field(
        default="contexts",
        description="Name of the Pinecone index to use"
    )
    
    pinecone_namespace: str = Field(
        default="",  # Empty string means default namespace
        description="Pinecone namespace for environment separation"
    )
    
    # Optional Model Configuration with smart defaults
    vector_dimensions: int = Field(
        default=768,
        ge=1,
        le=3072,
        description="Vector embedding dimensions (must match embedding model)"
    )
    

    
    # Feature Flags
    enable_enrichment: bool = Field(
        default=True,
        description="Enable background context enrichment"
    )
    
    enable_deduplication: bool = Field(
        default=True,
        description="Enable duplicate detection via embedding similarity"
    )
    
    # Performance Tuning
    embedding_batch_size: int = Field(
        default=100,
        ge=1,
        le=1000,
        description="Number of texts to embed in a single batch"
    )
    
    search_top_k: int = Field(
        default=10,
        ge=1,
        le=100,
        description="Maximum number of results to return from vector search"
    )
    
    max_context_length: int = Field(
        default=3200,
        ge=100,
        le=10000,
        description="Maximum context length in tokens"
    )
    
    # Optional Google Cloud Configuration
    google_cloud_project: Optional[str] = Field(
        default=None,
        description="Google Cloud Project ID for Firestore"
    )
    
    google_application_credentials: Optional[str] = Field(
        default=None,
        description="Path to Google Cloud service account JSON file"
    )
    
    # Redis Configuration for Caching
    redis_host: str = Field(
        default="localhost",
        description="Redis server host for caching"
    )
    
    redis_port: int = Field(
        default=6379,
        ge=1,
        le=65535,
        description="Redis server port"
    )
    
    redis_db: int = Field(
        default=0,
        ge=0,
        le=15,
        description="Redis database number"
    )
    
    redis_password: Optional[SecretStr] = Field(
        default=None,
        description="Redis password (optional)"
    )
    
    redis_url: Optional[str] = Field(
        default=None,
        description="Redis connection URL (overrides host/port if provided)"
    )
    
    # Cache Configuration
    enable_caching: bool = Field(
        default=True,
        description="Enable multi-tier caching system"
    )
    
    cache_ttl_seconds: int = Field(
        default=3600,
        ge=60,
        le=86400*7,
        description="Default cache TTL in seconds"
    )
    
    memory_cache_size: int = Field(
        default=1000,
        ge=10,
        le=10000,
        description="Maximum items in memory cache"
    )
    
    # Monitoring Configuration
    prometheus_enabled: bool = Field(
        default=False,
        description="Enable Prometheus metrics export"
    )
    
    # Logging Configuration
    log_level: str = Field(
        default="INFO",
        description="Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)"
    )
    
    enable_structured_logging: bool = Field(
        default=True,
        description="Enable structured logging with correlation IDs"
    )
    
    # Environment Configuration
    environment: str = Field(
        default="dev",
        description="Current environment (dev, staging, prod)"
    )
    
    @field_validator("pinecone_namespace")
    @classmethod
    def validate_namespace(cls, v):
        """
        Validate that pinecone_namespace is one of the allowed values.
        
        @param v: The namespace value to validate
        @return: The validated namespace value
        @raises: ValueError if namespace is invalid
        """
        allowed_namespaces = {"", "dev", "staging", "prod"}  # Empty string = default namespace
        if v not in allowed_namespaces:
            raise ValueError(
                f"pinecone_namespace must be one of {allowed_namespaces}, got: {v}"
            )
        return v
    
    @field_validator("log_level")
    @classmethod
    def validate_log_level(cls, v):
        """
        Validate that log_level is a valid logging level.
        
        @param v: The log level value to validate
        @return: The validated log level value (uppercase)
        @raises: ValueError if log level is invalid
        """
        allowed_levels = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        v_upper = v.upper()
        if v_upper not in allowed_levels:
            raise ValueError(
                f"log_level must be one of {allowed_levels}, got: {v}"
            )
        return v_upper
    
    @field_validator("environment")
    @classmethod
    def validate_environment(cls, v):
        """
        Validate that environment is one of the allowed values.
        
        @param v: The environment value to validate
        @return: The validated environment value
        @raises: ValueError if environment is invalid
        """
        allowed_environments = {"dev", "staging", "prod"}
        if v not in allowed_environments:
            raise ValueError(
                f"environment must be one of {allowed_environments}, got: {v}"
            )
        return v
    
    @field_validator("vector_dimensions")
    @classmethod
    def validate_dimensions(cls, v):
        """
        Validate that vector dimensions are reasonable.
        
        @param v: The vector dimensions value
        @return: The validated dimensions value
        @raises: ValueError if dimensions are invalid
        """
        # Common embedding dimensions
        valid_dimensions = [384, 512, 768, 1024, 1536, 3072]
        
        if v not in valid_dimensions:
            raise ValueError(
                f"vector_dimensions should be one of {valid_dimensions}, got: {v}"
            )
        
        return v
    
    def get_pinecone_config(self) -> dict:
        """
        Get Pinecone-specific configuration as a dictionary.
        
        @return: Dictionary containing Pinecone configuration
        @rtype: dict
        """
        return {
            "api_key": self.pinecone_api_key.get_secret_value(),
            "index_name": self.pinecone_index_name,
            "namespace": self.pinecone_namespace,
            "dimensions": self.vector_dimensions,
        }
    
    def get_openrouter_config(self) -> dict:
        """
        Get OpenRouter-specific configuration as a dictionary.
        
        @return: Dictionary containing OpenRouter configuration
        @rtype: dict
        """
        return {
            "api_key": self.openrouter_api_key.get_secret_value(),
            "batch_size": self.embedding_batch_size,
        }
    
    def is_production(self) -> bool:
        """
        Check if running in production environment.
        
        @return: True if environment is production
        @rtype: bool
        """
        return self.environment == "prod"
    
    def is_development(self) -> bool:
        """
        Check if running in development environment.
        
        @return: True if environment is development
        @rtype: bool
        """
        return self.environment == "dev"
    
    def get_redis_config(self) -> dict:
        """
        Get Redis-specific configuration as a dictionary.
        
        @return: Dictionary containing Redis configuration
        @rtype: dict
        """
        if self.redis_url:
            return {"url": self.redis_url}
        
        config = {
            "host": self.redis_host,
            "port": self.redis_port,
            "db": self.redis_db,
            "decode_responses": True,
            "socket_timeout": 5,
            "socket_connect_timeout": 5,
            "retry_on_timeout": True,
            "max_connections": 50
        }
        
        if self.redis_password:
            config["password"] = self.redis_password.get_secret_value()
        
        return config
    

    
    def validate_required_services(self) -> list[str]:
        """
        Validate that all required external services are properly configured.
        
        @return: List of validation errors (empty if all valid)
        @rtype: list[str]
        """
        errors = []
        
        # Check API key formats
        openrouter_key = self.openrouter_api_key.get_secret_value()
        if not openrouter_key or openrouter_key == "your_openrouter_api_key_here":
            errors.append("OpenRouter API key is missing or not set")
        
        pinecone_key = self.pinecone_api_key.get_secret_value()
        if not pinecone_key or pinecone_key == "your_pinecone_api_key_here":
            errors.append("Pinecone API key is missing or not set")
        
        # Check Google Cloud configuration if provided
        if self.google_cloud_project:
            if self.google_application_credentials:
                if not os.path.exists(self.google_application_credentials):
                    errors.append(
                        f"Google Cloud credentials file not found: {self.google_application_credentials}"
                    )
            else:
                errors.append(
                    "google_application_credentials must be set when google_cloud_project is provided"
                )
        
        return errors


# Global settings instance
settings: Optional[Settings] = None


def get_settings() -> Settings:
    """
    Get the global settings instance, creating it if necessary.
    
    This function implements a singleton pattern to ensure settings
    are loaded only once and validation errors are caught early.
    
    @return: The global settings instance
    @rtype: Settings
    @raises: ValidationError if settings are invalid
    """
    global settings
    
    if settings is None:
        settings = Settings()
        
        # Validate required services on first load
        validation_errors = settings.validate_required_services()
        if validation_errors:
            error_msg = "Configuration validation failed:\n" + "\n".join(
                f"  - {error}" for error in validation_errors
            )
            raise ValueError(error_msg)
    
    return settings
