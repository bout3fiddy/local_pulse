"""
Tests for ServiceConfiguration - Environment-based API Configuration

Tests cover:
    - Configuration loading from environment
    - Service validation and error handling
    - Rate limit and cost limit configuration
    - Enabled services detection
    - Configuration serialization
"""

import pytest
import os
from unittest.mock import patch

from de_onderbuik_v4.core.services.service_config import (
    ServiceConfiguration,
    GoogleKGConfig,
    GooglePlacesConfig,
    TavilyConfig,
    OpenRouterConfig,
    OpenAIConfig,
    ConfigurationFactory,
    TavilySearchDepth,
    TavilyTopic
)


class TestServiceConfiguration:
    """Test service configuration creation and validation."""
    
    def test_default_configuration(self):
        """Test default configuration values."""
        config = ServiceConfiguration()
        
        assert config.total_cost_limit_per_day == 10.0
        assert config.cache_first is True
        assert config.fallback_enabled is True
        assert config.monitoring_enabled is True
        assert config.environment == "development"
    
    def test_get_enabled_services_none_enabled(self):
        """Test getting enabled services when none are enabled."""
        config = ServiceConfiguration()
        
        enabled = config.get_enabled_services()
        
        assert len(enabled) == 0
    
    def test_get_enabled_services_some_enabled(self):
        """Test getting enabled services when some are enabled."""
        config = ServiceConfiguration()
        config.tavily.enabled = True
        config.google_kg.enabled = True
        
        enabled = config.get_enabled_services()
        
        assert "tavily" in enabled
        assert "google_kg" in enabled
        assert len(enabled) == 2
    
    def test_get_rate_limits(self):
        """Test getting rate limits for all services."""
        config = ServiceConfiguration()
        
        rate_limits = config.get_rate_limits()
        
        assert "tavily" in rate_limits
        assert "google_kg" in rate_limits
        assert "google_places" in rate_limits
        assert "openrouter" in rate_limits
        assert "openai" in rate_limits
        
        # Check default values
        assert rate_limits["tavily"] == 2
        assert rate_limits["google_kg"] == 10
        assert rate_limits["google_places"] == 5
    
    def test_get_cost_limits(self):
        """Test getting cost limits and estimates."""
        config = ServiceConfiguration()
        
        cost_limits = config.get_cost_limits()
        
        assert "daily_limit" in cost_limits
        assert "per_request_limit" in cost_limits
        assert cost_limits["daily_limit"] == 10.0
        assert cost_limits["google_kg_cost"] == 0.0  # Free tier
        assert cost_limits["google_places_cost"] == 0.017
        assert cost_limits["tavily_cost"] == 0.008
    
    def test_to_dict_serialization(self):
        """Test configuration serialization to dictionary."""
        config = ServiceConfiguration()
        config.tavily.enabled = True
        config.google_kg.enabled = True
        
        config_dict = config.to_dict()
        
        assert "tavily" in config_dict
        assert "google_kg" in config_dict
        assert "global" in config_dict
        
        # Check structure
        assert config_dict["tavily"]["enabled"] is True
        assert config_dict["google_kg"]["enabled"] is True
        assert config_dict["global"]["cache_first"] is True


class TestConfigurationValidation:
    """Test configuration validation logic."""
    
    def test_validate_config_no_services_enabled(self):
        """Test validation with no services enabled."""
        config = ServiceConfiguration()
        
        validation = config.validate_config()
        
        assert validation["valid"] is True  # Valid to have no services
        assert len(validation["enabled_services"]) == 0
        assert validation["estimated_daily_cost"] == 0.0
    
    def test_validate_config_missing_api_keys(self):
        """Test validation with enabled services but missing API keys."""
        config = ServiceConfiguration()
        config.tavily.enabled = True
        config.tavily.api_key = None  # Missing key
        
        validation = config.validate_config()
        
        assert validation["valid"] is False
        assert len(validation["errors"]) > 0
        assert any("tavily" in error for error in validation["errors"])
    
    def test_validate_config_with_valid_keys(self):
        """Test validation with valid API keys."""
        config = ServiceConfiguration()
        config.tavily.enabled = True
        config.tavily.api_key = "test_key"
        config.google_kg.enabled = True
        config.google_kg.api_key = "test_key"
        
        validation = config.validate_config()
        
        assert validation["valid"] is True
        assert len(validation["enabled_services"]) == 2
        assert "tavily" in validation["enabled_services"]
        assert "google_kg" in validation["enabled_services"]
    
    def test_validate_config_cost_warnings(self):
        """Test cost warning generation."""
        config = ServiceConfiguration()
        config.total_cost_limit_per_day = 1.0  # Low limit
        config.tavily.enabled = True
        config.tavily.api_key = "test_key"
        config.google_places.enabled = True
        config.google_places.api_key = "test_key"
        
        validation = config.validate_config()
        
        # Should have warnings about estimated cost
        assert len(validation["warnings"]) > 0
        assert validation["estimated_daily_cost"] > config.total_cost_limit_per_day
    
    def test_validate_tavily_best_practices_warnings(self):
        """Test Tavily best practices validation."""
        config = ServiceConfiguration()
        config.tavily.enabled = True
        config.tavily.api_key = "test_key"
        config.tavily.max_results = 15  # Exceeds recommended 10
        config.tavily.include_domains = ["dom1.com", "dom2.com", "dom3.com", 
                                         "dom4.com", "dom5.com", "dom6.com"]  # Exceeds 5
        
        validation = config.validate_config()
        
        # Should have warnings about Tavily best practices
        assert len(validation["warnings"]) >= 2
        assert any("max_results" in warning for warning in validation["warnings"])
        assert any("include_domains" in warning for warning in validation["warnings"])


class TestEnvironmentLoading:
    """Test loading configuration from environment variables."""
    
    @patch.dict(os.environ, {
        'TAVILY_API_KEY': 'test_tavily_key',
        'OPENROUTER_API_KEY': 'test_openrouter_key',
        'GOOGLE_APPLICATION_CREDENTIALS': './test_credentials.json',
        'DAILY_COST_LIMIT': '5.0',
        'TAVILY_RATE_LIMIT': '3'
    })
    def test_load_from_env_with_keys(self):
        """Test loading configuration with environment variables."""
        config = ServiceConfiguration.load_from_env()
        
        assert config.tavily.enabled is True
        assert config.tavily.api_key == 'test_tavily_key'
        assert config.tavily.rate_limit == 3
        
        assert config.openrouter.enabled is True
        assert config.openrouter.api_key == 'test_openrouter_key'
        
        assert config.google_kg.enabled is True
        assert config.google_places.enabled is True
        
        assert config.total_cost_limit_per_day == 5.0
    
    @patch.dict(os.environ, {}, clear=True)
    def test_load_from_env_no_keys(self):
        """Test loading configuration with no environment variables."""
        config = ServiceConfiguration.load_from_env()
        
        assert config.tavily.enabled is False
        assert config.openrouter.enabled is False
        assert config.google_kg.enabled is False
        assert config.google_places.enabled is False
        assert config.openai.enabled is False
        
        # Should use defaults
        assert config.total_cost_limit_per_day == 10.0
        assert config.cache_first is True
    
    @patch.dict(os.environ, {
        'TAVILY_SEARCH_DEPTH': 'advanced',
        'TAVILY_MAX_RESULTS': '8',
        'TAVILY_AUTO_PARAMETERS': 'false'
    })
    def test_load_tavily_specific_config(self):
        """Test loading Tavily-specific configuration."""
        config = ServiceConfiguration.load_from_env()
        
        assert config.tavily.search_depth == TavilySearchDepth.ADVANCED
        assert config.tavily.max_results == 8
        assert config.tavily.auto_parameters is False


class TestTavilyConfig:
    """Test Tavily-specific configuration."""
    
    def test_tavily_config_defaults(self):
        """Test Tavily configuration defaults."""
        config = TavilyConfig()
        
        assert config.search_depth == TavilySearchDepth.BASIC
        assert config.max_results == 5
        assert config.max_query_length == 400
        assert config.auto_parameters is True
        assert config.topic == TavilyTopic.GENERAL
        
        # Default exclude domains for social media
        assert 'pinterest.com' in config.exclude_domains
        assert 'instagram.com' in config.exclude_domains
        assert 'facebook.com' in config.exclude_domains
    
    def test_tavily_config_custom_values(self):
        """Test Tavily configuration with custom values."""
        config = TavilyConfig(
            search_depth=TavilySearchDepth.ADVANCED,
            max_results=8,
            include_domains=['example.com', 'test.com'],
            auto_parameters=False
        )
        
        assert config.search_depth == TavilySearchDepth.ADVANCED
        assert config.max_results == 8
        assert config.include_domains == ['example.com', 'test.com']
        assert config.auto_parameters is False


class TestConfigurationFactory:
    """Test configuration factory singleton pattern."""
    
    def test_get_config_singleton(self):
        """Test that factory returns same instance."""
        # Reset factory
        ConfigurationFactory.reset()
        
        with patch.object(ServiceConfiguration, 'load_from_env') as mock_load:
            mock_config = ServiceConfiguration()
            mock_load.return_value = mock_config
            
            config1 = ConfigurationFactory.get_config()
            config2 = ConfigurationFactory.get_config()
            
            assert config1 is config2
            mock_load.assert_called_once()  # Should only load once
    
    def test_get_config_reload(self):
        """Test forcing configuration reload."""
        ConfigurationFactory.reset()
        
        with patch.object(ServiceConfiguration, 'load_from_env') as mock_load:
            mock_config = ServiceConfiguration()
            mock_load.return_value = mock_config
            
            config1 = ConfigurationFactory.get_config()
            config2 = ConfigurationFactory.get_config(reload=True)
            
            assert mock_load.call_count == 2  # Should reload
    
    def test_factory_validation_error(self):
        """Test factory behavior with invalid configuration."""
        ConfigurationFactory.reset()
        
        with patch.object(ServiceConfiguration, 'load_from_env') as mock_load:
            # Create invalid config
            invalid_config = ServiceConfiguration()
            invalid_config.tavily.enabled = True
            invalid_config.tavily.api_key = None  # Missing key
            mock_load.return_value = invalid_config
            
            # Mock validation to return errors
            with patch.object(invalid_config, 'validate_config', return_value={
                "valid": False,
                "errors": ["tavily: Missing API key"],
                "warnings": []
            }):
                with pytest.raises(ValueError, match="Configuration errors"):
                    ConfigurationFactory.get_config()


class TestIndividualServiceConfigs:
    """Test individual service configuration classes."""
    
    def test_google_kg_config_defaults(self):
        """Test Google KG configuration defaults."""
        config = GoogleKGConfig()
        
        assert config.enabled is False
        assert config.rate_limit == 10
        assert config.timeout == 5.0
        assert config.cache_ttl == 86400  # 24 hours
        assert config.cost_per_request == 0.0  # Free tier
        assert 'en' in config.languages
        assert 'nl' in config.languages
    
    def test_google_places_config_defaults(self):
        """Test Google Places configuration defaults."""
        config = GooglePlacesConfig()
        
        assert config.enabled is False
        assert config.rate_limit == 5
        assert config.timeout == 5.0
        assert config.cache_ttl == 604800  # 7 days
        assert config.cost_per_request == 0.017
        
        # Check default fields
        expected_fields = ['name', 'formatted_address', 'rating', 'opening_hours']
        for field in expected_fields:
            assert field in config.fields
    
    def test_openrouter_config_defaults(self):
        """Test OpenRouter configuration defaults."""
        config = OpenRouterConfig()
        
        assert config.enabled is False
        assert config.multimodal_model == 'google/gemini-2.5-flash-lite'
        assert config.rate_limit == 10
        assert config.timeout == 30.0
        assert config.max_tokens == 500
        assert config.temperature == 0.3
    
    def test_openai_config_defaults(self):
        """Test OpenAI configuration defaults."""
        config = OpenAIConfig()
        
        assert config.enabled is False
        assert config.embedding_model == 'text-embedding-3-small'
        assert config.rate_limit == 50
        assert config.timeout == 10.0
        assert config.cost_per_1k_tokens == 0.00002
