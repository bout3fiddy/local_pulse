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
    with patch.dict(os.environ, {
        'OPENROUTER_API_KEY': 'test-openrouter-key',
        'REPLICATE_API_KEY': 'test-replicate-key'
    }):
        # Should not raise exception
        validate_api_keys()


def test_validate_api_keys_missing_openrouter():
    """Test API key validation with missing OpenRouter key."""
    with patch.dict(os.environ, {
        'REPLICATE_API_KEY': 'test-replicate-key'
    }, clear=True):
        with pytest.raises(ValueError, match="OPENROUTER_API_KEY"):
            validate_api_keys()


def test_validate_api_keys_missing_replicate():
    """Test API key validation with missing Replicate key."""
    with patch.dict(os.environ, {
        'OPENROUTER_API_KEY': 'test-openrouter-key'
    }, clear=True):
        with pytest.raises(ValueError, match="REPLICATE_API_KEY"):
            validate_api_keys()


def test_validate_api_keys_both_missing():
    """Test API key validation with both keys missing."""
    with patch.dict(os.environ, {}, clear=True):
        with pytest.raises(ValueError):
            validate_api_keys()


def test_validate_api_keys_empty_values():
    """Test API key validation with empty values."""
    with patch.dict(os.environ, {
        'OPENROUTER_API_KEY': '',
        'REPLICATE_API_KEY': ''
    }):
        with pytest.raises(ValueError):
            validate_api_keys()


def test_validate_api_keys_whitespace_values():
    """Test API key validation with whitespace values."""
    with patch.dict(os.environ, {
        'OPENROUTER_API_KEY': '   ',
        'REPLICATE_API_KEY': '\t\n'
    }):
        with pytest.raises(ValueError):
            validate_api_keys()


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
        assert config['openrouter_api_key'] == 'test-openrouter-key'
        assert config['replicate_api_key'] == 'test-replicate-key'


def test_get_validated_config_with_overrides():
    """Test getting validated config with parameter overrides."""
    with patch.dict(os.environ, {
        'OPENROUTER_API_KEY': 'env-openrouter-key',
        'REPLICATE_API_KEY': 'env-replicate-key'
    }):
        config = get_validated_config(
            openrouter_api_key='override-openrouter-key',
            confidence_threshold=0.8,
            max_tokens=5000
        )
        
        # Should use override values
        assert config['openrouter_api_key'] == 'override-openrouter-key'
        assert config['replicate_api_key'] == 'env-replicate-key'  # From env
        assert config['confidence_threshold'] == 0.8
        assert config['max_tokens'] == 5000


def test_get_validated_config_missing_keys():
    """Test getting config with missing API keys."""
    with patch.dict(os.environ, {}, clear=True):
        with pytest.raises(ValueError):
            get_validated_config()


def test_get_validated_config_partial_override():
    """Test config with partial API key overrides."""
    with patch.dict(os.environ, {
        'REPLICATE_API_KEY': 'env-replicate-key'
    }, clear=True):
        config = get_validated_config(
            openrouter_api_key='override-openrouter-key'
        )
        
        assert config['openrouter_api_key'] == 'override-openrouter-key'
        assert config['replicate_api_key'] == 'env-replicate-key'


def test_config_validation_with_none_values():
    """Test config validation with None values."""
    with patch.dict(os.environ, {
        'OPENROUTER_API_KEY': 'test-key',
        'REPLICATE_API_KEY': 'test-key'
    }):
        config = get_validated_config(
            openrouter_api_key=None,  # Should use env var
            confidence_threshold=0.7
        )
        
        assert config['openrouter_api_key'] == 'test-key'
        assert config['confidence_threshold'] == 0.7


def test_config_includes_defaults():
    """Test that config includes default values."""
    with patch.dict(os.environ, {
        'OPENROUTER_API_KEY': 'test-key',
        'REPLICATE_API_KEY': 'test-key'
    }):
        config = get_validated_config()
        
        # Should include default configuration values
        expected_keys = [
            'openrouter_api_key', 'replicate_api_key', 'openrouter_model',
            'replicate_model', 'confidence_threshold', 'max_tokens', 'temperature'
        ]
        
        for key in expected_keys:
            assert key in config, f"Missing key: {key}"


def test_config_type_validation():
    """Test that config values have correct types."""
    with patch.dict(os.environ, {
        'OPENROUTER_API_KEY': 'test-key',
        'REPLICATE_API_KEY': 'test-key'
    }):
        config = get_validated_config()
        
        # Check types
        assert isinstance(config['openrouter_api_key'], str)
        assert isinstance(config['replicate_api_key'], str)
        assert isinstance(config['confidence_threshold'], float)
        assert isinstance(config['max_tokens'], int)
        assert isinstance(config['temperature'], float)


def test_config_value_ranges():
    """Test that config values are within expected ranges."""
    with patch.dict(os.environ, {
        'OPENROUTER_API_KEY': 'test-key',
        'REPLICATE_API_KEY': 'test-key'
    }):
        config = get_validated_config()
        
        # Check value ranges
        assert 0.0 <= config['confidence_threshold'] <= 1.0
        assert config['max_tokens'] > 0
        assert 0.0 <= config['temperature'] <= 2.0


def test_config_with_extreme_values():
    """Test config with extreme parameter values."""
    with patch.dict(os.environ, {
        'OPENROUTER_API_KEY': 'test-key',
        'REPLICATE_API_KEY': 'test-key'
    }):
        # Test extreme but valid values
        config = get_validated_config(
            confidence_threshold=0.0,
            max_tokens=1,
            temperature=0.0
        )
        
        assert config['confidence_threshold'] == 0.0
        assert config['max_tokens'] == 1
        assert config['temperature'] == 0.0


def test_api_key_validation_error_messages():
    """Test that API key validation provides helpful error messages."""
    # Test missing OpenRouter key
    with patch.dict(os.environ, {'REPLICATE_API_KEY': 'test'}, clear=True):
        try:
            validate_api_keys()
            assert False, "Should have raised ValueError"
        except ValueError as e:
            assert "OPENROUTER_API_KEY" in str(e)
    
    # Test missing Replicate key
    with patch.dict(os.environ, {'OPENROUTER_API_KEY': 'test'}, clear=True):
        try:
            validate_api_keys()
            assert False, "Should have raised ValueError"
        except ValueError as e:
            assert "REPLICATE_API_KEY" in str(e)


def test_config_immutability():
    """Test that returned config doesn't affect global state."""
    with patch.dict(os.environ, {
        'OPENROUTER_API_KEY': 'test-key',
        'REPLICATE_API_KEY': 'test-key'
    }):
        config1 = get_validated_config()
        config2 = get_validated_config(confidence_threshold=0.9)
        
        # Modifying one shouldn't affect the other
        config1['confidence_threshold'] = 0.1
        assert config2['confidence_threshold'] == 0.9
