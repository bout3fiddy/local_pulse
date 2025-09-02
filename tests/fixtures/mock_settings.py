"""
Mock settings for testing without requiring real API keys.

This module provides mock settings that can be used in tests
to avoid needing real API credentials.
"""

from pydantic import SecretStr
from de_onderbuik_v3.core.config.settings import Settings


class MockSettings(Settings):
    """Mock settings for testing."""
    
    def __init__(self):
        """Initialize with mock values."""
        # Override the __init__ to not load from environment
        super().__init__(
            openrouter_api_key=SecretStr("mock-openrouter-key"),
            pinecone_api_key=SecretStr("mock-pinecone-key"),
            pinecone_index_name="mock-index",
            pinecone_namespace="dev",  # Use valid namespace
            llm_model="gpt-4o-mini",
            embedding_model="text-embedding-3-small",
            temperature=0.7,
            max_tokens=800,
            top_p=0.9,
            frequency_penalty=0.0,
            presence_penalty=0.0,
            enable_streaming=True,
            enable_logging=True,
            log_level="INFO",
            environment="dev",  # Use valid environment
            batch_size=10,
            max_retries=3,
            timeout_seconds=30,
            enable_caching=False,  # Disable caching for tests
            cache_ttl_hours=24,
            enable_monitoring=False,
            enable_enrichment=False,
            google_cloud_project=None,
            google_application_credentials=None,
            primary_model="gpt-4o-mini",
            fallback_model="gemini/gemini-2.0-flash-thinking-exp:free",
            model_router_config={
                "default": "gpt-4o-mini",
                "metadata_extraction": "gemini/gemini-2.0-flash-thinking-exp:free",
                "narrative_generation": "gpt-4o-mini"
            }
        )
    
    def validate_required_services(self):
        """Override validation to always pass for tests."""
        return []
    
    @property 
    def PRIMARY_MODEL(self):
        """Alias for llm_model for compatibility."""
        return self.llm_model
    
    @property
    def OPENROUTER_BASE_URL(self):
        """Return OpenRouter base URL."""
        return "https://openrouter.ai/api/v1"
    
    @property
    def OPENROUTER_API_KEY(self):
        """Alias for openrouter_api_key for compatibility."""
        return self.openrouter_api_key.get_secret_value()


def get_mock_settings() -> MockSettings:
    """Get mock settings for testing."""
    return MockSettings()
