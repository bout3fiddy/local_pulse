"""
Mock settings for testing without requiring real API keys.

This module provides mock settings that can be used in tests
to avoid needing real API credentials. Matches V4's clean architecture.
"""

from de_onderbuik_v4.core.contracts.config import V4Config, ChromaDBConfig, ModelConfig, PerformanceConfig


class MockV4Config:
    """Mock V4 configuration for testing - plain Python class to avoid env loading."""
    
    def __init__(self):
        """Initialize with mock values that don't require real APIs."""
        
        # Mock ChromaDB config
        self.chromadb = MockChromaDBConfig()
        
        # Mock model config
        self.models = MockModelConfig()
        
        # Mock performance config
        self.performance = MockPerformanceConfig()
        
        # Environment settings
        self.environment = "test"
        self.debug = True
        self.log_level = "DEBUG"


class MockChromaDBConfig:
    """Mock ChromaDB configuration."""
    
    def __init__(self):
        self.persist_directory = "./test_chromadb_data"
        self.host = None
        self.port = None
        self.timeout = 1.0
        self.max_batch_size = 100


class MockModelConfig:
    """Mock model configuration."""
    
    def __init__(self):
        self.openrouter_api_key = "mock-openrouter-key-for-testing"
        self.image_model = "google/gemini-2.5-flash-image-preview"
        self.text_model = "google/gemini-2.5-flash-lite"
        self.model_timeout = 5.0
        self.max_tokens = 1000
        self.temperature = 0.1
        self.requests_per_minute = 100
        self.image_cost_per_request = 0.002
        self.text_cost_per_1k_tokens = 0.0001


class MockPerformanceConfig:
    """Mock performance configuration."""
    
    def __init__(self):
        self.failure_threshold = 2
        self.recovery_timeout = 10
        self.cache_ttl_seconds = 60
        self.max_cache_entries = 100
        self.max_concurrent_requests = 10
        self.request_timeout = 30.0
        self.max_cost_per_hour = 0.50
        self.cost_alert_threshold = 0.30


def get_mock_config() -> MockV4Config:
    """Get mock V4 configuration for testing."""
    return MockV4Config()

# Backward compatibility
def get_mock_settings() -> MockV4Config:
    """Get mock settings for testing (backward compatibility)."""
    return get_mock_config()
