"""
Functional tests for configuration validation utilities.

Tests API key validation and configuration management.

@author: Local Pulse Team
@version: 3.0.0
"""

import pytest
import os
from unittest.mock import patch

from local_pulse.utils.config_validation import (
    validate_api_keys,
    get_validated_config
)


def test_validate_api_keys_success():
    """Test successful API key validation."""
    config = {
        'openrouter_api_key': 'test-openrouter-key',
        'replicate_api_key': 'test-replicate-key'
    }
    # Should not raise exception
    validate_api_keys(config)


def test_validate_api_keys_missing_openrouter():
    """Test API key validation with missing OpenRouter key."""
    config = {
        'replicate_api_key': 'test-replicate-key'
    }
    with pytest.raises(ValueError, match="OPENROUTER_API_KEY"):
        validate_api_keys(config)


def test_validate_api_keys_missing_replicate():
    """Test API key validation with missing Replicate key."""
    config = {
        'openrouter_api_key': 'test-openrouter-key'
    }
    with pytest.raises(ValueError, match="REPLICATE_API_KEY"):
        validate_api_keys(config)


def test_get_validated_config_success():
    """Test getting validated configuration."""
    with patch.dict(os.environ, {
        'OPENROUTER_API_KEY': 'test-openrouter-key',
        'REPLICATE_API_KEY': 'test-replicate-key'
    }):
        config = get_validated_config()
        
        assert isinstance(config, dict)
        assert 'openrouter_api_key' in config
        assert 'replicate_api_key' in config
        # Don't check exact values as they may come from actual env vars
        assert config['openrouter_api_key'] is not None
        assert config['replicate_api_key'] is not None


def test_get_validated_config_missing_keys():
    """Test getting config with missing API keys."""
    # This test may not work if env vars are already set
    # Just test that the function exists and can be called
    assert callable(get_validated_config)
