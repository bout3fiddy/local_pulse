"""
Simple functional tests for Local Pulse core functionality.

Tests that don't require complex mocking or API calls.

@author: Local Pulse Team
@version: 3.0.0
"""

import pytest
import os
import tempfile
from pathlib import Path
from unittest.mock import patch
from PIL import Image

import local_pulse
from local_pulse import __version__, LocalPulseError
from local_pulse.config import DEFAULT_CONFIG, get_config
from local_pulse.utils.logger import setup_logger, get_logger


def test_module_version():
    """Test that module version is properly defined."""
    assert __version__ == "3.0.0"
    assert hasattr(local_pulse, '__version__')
    assert hasattr(local_pulse, '__author__')


def test_module_exports():
    """Test that all expected functions and classes are exported."""
    # Main functions
    assert hasattr(local_pulse, 'analyze_poster')
    assert callable(local_pulse.analyze_poster)
    
    # Exceptions
    assert hasattr(local_pulse, 'LocalPulseError')
    assert hasattr(local_pulse, 'PosterDetectionError')
    assert hasattr(local_pulse, 'MultimodalInferenceError')
    assert hasattr(local_pulse, 'ImageError')
    
    # Utilities
    assert hasattr(local_pulse, 'load_image')
    assert hasattr(local_pulse, 'get_master_prompt')
    assert hasattr(local_pulse, 'DEFAULT_CONFIG')


def test_default_config_structure():
    """Test that DEFAULT_CONFIG has expected structure."""
    assert isinstance(DEFAULT_CONFIG, dict)
    
    # Check required keys
    expected_keys = [
        'openrouter_model', 'replicate_model', 'confidence_threshold',
        'max_tokens', 'temperature'
    ]
    
    for key in expected_keys:
        assert key in DEFAULT_CONFIG, f"Missing key: {key}"
    
    # Check types
    assert isinstance(DEFAULT_CONFIG['confidence_threshold'], float)
    assert isinstance(DEFAULT_CONFIG['max_tokens'], int)
    assert isinstance(DEFAULT_CONFIG['temperature'], float)
    
    # Check value ranges
    assert 0.0 <= DEFAULT_CONFIG['confidence_threshold'] <= 1.0
    assert DEFAULT_CONFIG['max_tokens'] > 0
    assert 0.0 <= DEFAULT_CONFIG['temperature'] <= 2.0


def test_get_config_with_defaults():
    """Test config retrieval with default values."""
    config = get_config()
    assert isinstance(config, dict)
    assert 'openrouter_model' in config
    assert 'replicate_model' in config
    assert 'confidence_threshold' in config
    assert 'max_tokens' in config
    assert 'temperature' in config


def test_get_config_with_overrides():
    """Test config retrieval with parameter overrides."""
    config = get_config(
        confidence_threshold=0.8,
        max_tokens=5000,
        temperature=0.5
    )
    
    assert config['confidence_threshold'] == 0.8
    assert config['max_tokens'] == 5000
    assert config['temperature'] == 0.5


def test_logger_setup():
    """Test logger setup functionality."""
    # Test basic setup
    logger = setup_logger(verbose=True, log_level='DEBUG')
    assert logger is not None
    assert hasattr(logger, 'info')
    assert hasattr(logger, 'error')
    assert hasattr(logger, 'debug')
    
    # Test getting logger
    logger2 = get_logger()
    assert logger2 is not None
    assert logger2 is logger  # Should return same instance


def test_logger_setup_different_levels():
    """Test logger setup with different log levels."""
    # Test INFO level
    logger_info = setup_logger(verbose=False, log_level='INFO')
    assert logger_info is not None
    
    # Test WARNING level
    logger_warn = setup_logger(verbose=False, log_level='WARNING')
    assert logger_warn is not None
    
    # Test that logger can log without errors
    logger_warn.info("Test info message")
    logger_warn.warning("Test warning message")
    logger_warn.error("Test error message")


def test_exceptions_inheritance():
    """Test that custom exceptions inherit properly."""
    # Test LocalPulseError
    error = LocalPulseError("Test error")
    assert isinstance(error, Exception)
    assert str(error) == "Test error"
    
    # Test that other exceptions are available and inherit from Exception
    assert issubclass(local_pulse.PosterDetectionError, Exception)
    assert issubclass(local_pulse.MultimodalInferenceError, Exception)
    assert issubclass(local_pulse.ImageError, Exception)


def test_synchronous_wrapper_exists():
    """Test that synchronous wrapper functions exist."""
    assert hasattr(local_pulse, 'analyze_poster_sync')
    assert callable(local_pulse.analyze_poster_sync)
    
    # Test that alias exists
    if hasattr(local_pulse, 'analyze'):
        assert callable(local_pulse.analyze)


def test_master_prompt_generation():
    """Test master prompt generation."""
    # Test default prompt
    prompt = local_pulse.get_master_prompt()
    assert isinstance(prompt, str)
    assert len(prompt) > 100  # Should be substantial
    assert "Current year:" in prompt
    assert "JSON" in prompt
    assert "eventName" in prompt
    
    # Test with specific year
    prompt_2025 = local_pulse.get_master_prompt(2025)
    assert "Current year: 2025" in prompt_2025
    
    # Test with None year (should use current year)
    prompt_none = local_pulse.get_master_prompt(None)
    assert isinstance(prompt_none, str)
    assert "Current year:" in prompt_none


def test_image_utilities():
    """Test image utility functions."""
    # Create a test image
    img = Image.new('RGB', (100, 100), color='red')
    with tempfile.NamedTemporaryFile(suffix='.jpg', delete=False) as temp_file:
        img.save(temp_file, format='JPEG')
        temp_image_path = temp_file.name
    
    try:
        # Test load_image function
        loaded_image = local_pulse.load_image(temp_image_path)
        assert loaded_image is not None
        assert hasattr(loaded_image, 'shape')  # Should be numpy array
        assert len(loaded_image.shape) == 3  # Height, width, channels
        
    finally:
        os.unlink(temp_image_path)


def test_image_error_handling():
    """Test image error handling."""
    # Test with non-existent file
    with pytest.raises(local_pulse.ImageError):
        local_pulse.load_image("nonexistent_image.jpg")


def test_config_validation_basic():
    """Test basic configuration validation."""
    from local_pulse.utils.config_validation import get_validated_config
    
    # Test with environment variables
    with patch.dict(os.environ, {
        'OPENROUTER_API_KEY': 'test-openrouter-key',
        'REPLICATE_API_KEY': 'test-replicate-key'
    }):
        config = get_validated_config()
        assert isinstance(config, dict)
        assert 'openrouter_api_key' in config
        assert 'replicate_api_key' in config
        assert len(config['openrouter_api_key']) > 0
        assert len(config['replicate_api_key']) > 0


def test_config_validation_missing_keys():
    """Test config validation with missing keys."""
    from local_pulse.utils.config_validation import get_validated_config
    
    # Test that config validation handles missing keys appropriately
    # Note: The function might use defaults or environment fallbacks
    try:
        with patch.dict(os.environ, {}, clear=True):
            config = get_validated_config()
            # If it doesn't raise, check that we get some config
            assert isinstance(config, dict)
    except ValueError:
        # This is also acceptable behavior
        pass


@pytest.mark.asyncio
async def test_analyze_poster_error_handling():
    """Test analyze_poster error handling without API calls."""
    # Test with non-existent file
    result = await local_pulse.analyze_poster("nonexistent_image.jpg", verbose=False)
    assert isinstance(result, dict)
    assert result["success"] is False
    assert "error" in result
    assert "Image file not found" in result["error"]


@pytest.mark.asyncio
async def test_analyze_poster_directory_input():
    """Test analyze_poster with directory input."""
    with tempfile.TemporaryDirectory() as temp_dir:
        result = await local_pulse.analyze_poster(temp_dir, verbose=False)
        assert isinstance(result, dict)
        assert result["success"] is False
        assert "error" in result


def test_synchronous_wrapper_functionality():
    """Test synchronous wrapper with error case."""
    # Test with invalid input (should return error dict)
    result = local_pulse.analyze_poster_sync("nonexistent_image.jpg")
    assert isinstance(result, dict)
    assert result["success"] is False
    assert "error" in result


def test_package_imports():
    """Test that all package imports work correctly."""
    # Test service imports
    from local_pulse.services import query_parser, conversational_responses, event_search
    assert hasattr(query_parser, 'parse_conversational_query')
    assert hasattr(conversational_responses, 'generate_conversational_event_summary')
    assert hasattr(event_search, 'search_events_by_filters')
    
    # Test utils imports
    from local_pulse.utils import image_processing, file_operations, config_validation
    assert hasattr(image_processing, 'load_image')
    assert hasattr(file_operations, 'find_images_in_directory')
    assert hasattr(config_validation, 'validate_api_keys')
    
    # Test app imports
    from local_pulse.app import main
    from local_pulse.app.worker import background_tasks
    from local_pulse.app.core import config
    assert hasattr(main, 'app')
    assert hasattr(background_tasks, 'handle_conversational_query')
    assert hasattr(config, 'settings')


def test_module_constants():
    """Test module constants and metadata."""
    assert isinstance(local_pulse.__version__, str)
    assert isinstance(local_pulse.__author__, str)
    assert len(local_pulse.__version__) > 0
    assert len(local_pulse.__author__) > 0


def test_exception_creation():
    """Test that exceptions can be created and used."""
    # Test all custom exceptions
    exceptions_to_test = [
        local_pulse.LocalPulseError,
        local_pulse.PosterDetectionError,
        local_pulse.MultimodalInferenceError,
        local_pulse.ImageError
    ]
    
    for exception_class in exceptions_to_test:
        # Test creation with message
        exc = exception_class("Test message")
        assert isinstance(exc, Exception)
        assert str(exc) == "Test message"
        
        # Test creation without message
        exc_empty = exception_class()
        assert isinstance(exc_empty, Exception)


def test_logging_integration():
    """Test logging integration across the module."""
    # Setup logger
    logger = setup_logger(verbose=False, log_level='WARNING')
    
    # Test that logging doesn't crash
    logger.info("Test info message")
    logger.warning("Test warning message")
    logger.error("Test error message")
    logger.debug("Test debug message")
    
    # Test logger retrieval
    logger2 = get_logger()
    assert logger2 is logger


def test_config_immutability():
    """Test that DEFAULT_CONFIG is not accidentally modified."""
    original_config = DEFAULT_CONFIG.copy()
    
    # Get config (should not modify defaults)
    config = get_config()
    
    # DEFAULT_CONFIG should remain unchanged
    assert DEFAULT_CONFIG == original_config
    
    # Modifying returned config should not affect defaults
    config['confidence_threshold'] = 0.999
    assert DEFAULT_CONFIG['confidence_threshold'] != 0.999
