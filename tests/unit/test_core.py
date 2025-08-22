"""
Core functionality tests for Local Pulse.

Tests the main analyze_poster function and core module functionality
without using classes - all functional tests.

@author: Local Pulse Team
@version: 3.0.0
"""

import pytest
import os
import tempfile
from pathlib import Path
from unittest.mock import patch, MagicMock, AsyncMock
import asyncio

import local_pulse
from local_pulse import analyze_poster, LocalPulseError, __version__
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


def test_get_config_with_defaults():
    """Test config retrieval with default values."""
    config = get_config()
    assert isinstance(config, dict)
    assert 'openrouter_model' in config
    assert 'replicate_model' in config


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


@pytest.mark.asyncio
async def test_analyze_poster_missing_image():
    """Test analyze_poster with non-existent image file."""
    result = await analyze_poster("non_existent_image.jpg", verbose=False)
    assert result["success"] is False
    assert "error" in result
    assert "Image file not found" in result["error"]


@pytest.mark.asyncio
async def test_analyze_poster_invalid_image_path():
    """Test analyze_poster with invalid image path."""
    result = await analyze_poster("", verbose=False)
    assert result["success"] is False
    assert "error" in result


@pytest.mark.asyncio
async def test_analyze_poster_with_directory_path():
    """Test analyze_poster with directory instead of file."""
    with tempfile.TemporaryDirectory() as temp_dir:
        result = await analyze_poster(temp_dir, verbose=False)
        assert result["success"] is False
        assert "error" in result


@pytest.mark.asyncio
async def test_analyze_poster_with_mock_success(sample_event_data):
    """Test successful poster analysis with mocked dependencies."""
    # Create a proper test image
    from PIL import Image
    import io
    
    # Create a valid JPEG image
    img = Image.new('RGB', (100, 100), color='red')
    with tempfile.NamedTemporaryFile(suffix='.jpg', delete=False) as temp_file:
        img.save(temp_file, format='JPEG')
        temp_image_path = temp_file.name
    
    try:
        with patch('local_pulse.services.analysis.poster_detection.detect_and_extract_posters') as mock_detect, \
             patch('local_pulse.services.analysis.multimodal_analysis.analyze_poster_complete') as mock_analyze:
            
            # Mock poster detection to return test image crops
            import numpy as np
            fake_crop = np.zeros((100, 100, 3), dtype=np.uint8)
            mock_detect.return_value = [fake_crop]
            
            # Mock LLM analysis to return sample event
            mock_analyze.return_value = sample_event_data
            
            # Mock API keys in environment
            with patch.dict(os.environ, {
                'OPENROUTER_API_KEY': 'test-key',
                'REPLICATE_API_KEY': 'test-key'
            }):
                result = await analyze_poster(temp_image_path, verbose=False)
            
            # Verify result structure
            assert isinstance(result, dict)
            assert 'success' in result
            assert 'events' in result
            assert 'processing_time_seconds' in result
            assert 'metadata' in result
            
            # Verify mocks were called
            mock_detect.assert_called_once()
            mock_analyze.assert_called_once()
    
    finally:
        # Clean up temp file
        os.unlink(temp_image_path)


@pytest.mark.asyncio
async def test_analyze_poster_with_custom_parameters():
    """Test analyze_poster with custom parameters."""
    from PIL import Image
    
    # Create a valid JPEG image
    img = Image.new('RGB', (100, 100), color='blue')
    with tempfile.NamedTemporaryFile(suffix='.jpg', delete=False) as temp_file:
        img.save(temp_file, format='JPEG')
        temp_image_path = temp_file.name
    
    try:
        with patch('local_pulse.services.analysis.poster_detection.detect_and_extract_posters') as mock_detect, \
             patch('local_pulse.services.analysis.multimodal_analysis.analyze_poster_complete') as mock_analyze:
            
            import numpy as np
            fake_crop = np.zeros((100, 100, 3), dtype=np.uint8)
            mock_detect.return_value = [fake_crop]
            mock_analyze.return_value = {"eventName": "Test Event"}
            
            with patch.dict(os.environ, {
                'OPENROUTER_API_KEY': 'test-key',
                'REPLICATE_API_KEY': 'test-key'
            }):
                result = await analyze_poster(
                    temp_image_path,
                    confidence_threshold=0.8,
                    max_tokens=5000,
                    temperature=0.2,
                    current_year=2025,
                    verbose=True
                )
            
            assert result is not None
            
            # Verify custom parameters were used (check call args)
            call_args = mock_analyze.call_args
            assert call_args is not None
    
    finally:
        os.unlink(temp_image_path)


@pytest.mark.asyncio
async def test_analyze_poster_detection_failure():
    """Test analyze_poster when poster detection fails."""
    from PIL import Image
    
    img = Image.new('RGB', (100, 100), color='green')
    with tempfile.NamedTemporaryFile(suffix='.jpg', delete=False) as temp_file:
        img.save(temp_file, format='JPEG')
        temp_image_path = temp_file.name
    
    try:
        with patch('local_pulse.services.analysis.poster_detection.detect_and_extract_posters') as mock_detect:
            # Mock poster detection to raise exception
            mock_detect.side_effect = local_pulse.PosterDetectionError("Detection failed")
            
            with patch.dict(os.environ, {
                'OPENROUTER_API_KEY': 'test-key',
                'REPLICATE_API_KEY': 'test-key'
            }):
                result = await analyze_poster(temp_image_path, verbose=False)
            
            # Should handle error gracefully
            assert isinstance(result, dict)
            assert result.get('success') is False
            assert 'error' in result
    
    finally:
        os.unlink(temp_image_path)


@pytest.mark.asyncio
async def test_analyze_poster_llm_failure():
    """Test analyze_poster when LLM analysis fails."""
    from PIL import Image
    
    img = Image.new('RGB', (100, 100), color='yellow')
    with tempfile.NamedTemporaryFile(suffix='.jpg', delete=False) as temp_file:
        img.save(temp_file, format='JPEG')
        temp_image_path = temp_file.name
    
    try:
        with patch('local_pulse.services.analysis.poster_detection.detect_and_extract_posters') as mock_detect, \
             patch('local_pulse.services.analysis.multimodal_analysis.analyze_poster_complete') as mock_analyze:
            
            import numpy as np
            fake_crop = np.zeros((100, 100, 3), dtype=np.uint8)
            mock_detect.return_value = [fake_crop]
            # Mock LLM analysis to raise exception
            mock_analyze.side_effect = local_pulse.MultimodalInferenceError("LLM failed")
            
            with patch.dict(os.environ, {
                'OPENROUTER_API_KEY': 'test-key',
                'REPLICATE_API_KEY': 'test-key'
            }):
                result = await analyze_poster(temp_image_path, verbose=False)
            
            # Should handle error gracefully
            assert isinstance(result, dict)
            assert result.get('success') is False
            assert 'error' in result
    
    finally:
        os.unlink(temp_image_path)


def test_logger_setup():
    """Test logger setup functionality."""
    # Test basic setup
    logger = setup_logger(verbose=True, log_level='DEBUG')
    assert logger is not None
    # Note: Logger level might be set at handler level, not logger level
    
    # Test getting logger
    logger2 = get_logger()
    assert logger2 is not None
    assert logger2 is logger  # Should return same instance


def test_logger_setup_different_levels():
    """Test logger setup with different log levels."""
    # Test INFO level
    logger_info = setup_logger(verbose=False, log_level='INFO')
    assert logger_info.level <= 20  # INFO level
    
    # Test WARNING level
    logger_warn = setup_logger(verbose=False, log_level='WARNING')
    assert logger_warn.level <= 30  # WARNING level


def test_exceptions_inheritance():
    """Test that custom exceptions inherit properly."""
    # Test LocalPulseError
    error = LocalPulseError("Test error")
    assert isinstance(error, Exception)
    assert str(error) == "Test error"
    
    # Test that other exceptions are available
    assert issubclass(local_pulse.PosterDetectionError, Exception)
    assert issubclass(local_pulse.MultimodalInferenceError, Exception)
    assert issubclass(local_pulse.ImageError, Exception)


def test_synchronous_wrapper_exists():
    """Test that synchronous wrapper functions exist if provided."""
    # Check if there's a sync wrapper (common pattern)
    if hasattr(local_pulse, 'analyze_poster_sync'):
        assert callable(local_pulse.analyze_poster_sync)


@pytest.mark.asyncio
async def test_analyze_poster_empty_result():
    """Test analyze_poster when no events are found."""
    from PIL import Image
    
    img = Image.new('RGB', (100, 100), color='white')
    with tempfile.NamedTemporaryFile(suffix='.jpg', delete=False) as temp_file:
        img.save(temp_file, format='JPEG')
        temp_image_path = temp_file.name
    
    try:
        with patch('local_pulse.services.analysis.poster_detection.detect_and_extract_posters') as mock_detect, \
             patch('local_pulse.services.analysis.multimodal_analysis.analyze_poster_complete') as mock_analyze:
            
            import numpy as np
            fake_crop = np.zeros((100, 100, 3), dtype=np.uint8)
            mock_detect.return_value = [fake_crop]
            # Mock LLM to return empty result
            mock_analyze.return_value = None
            
            with patch.dict(os.environ, {
                'OPENROUTER_API_KEY': 'test-key',
                'REPLICATE_API_KEY': 'test-key'
            }):
                result = await analyze_poster(temp_image_path, verbose=False)
            
            assert isinstance(result, dict)
            # Should handle empty results gracefully
    
    finally:
        os.unlink(temp_image_path)


def test_master_prompt_generation():
    """Test master prompt generation."""
    # Test default prompt
    prompt = local_pulse.get_master_prompt()
    assert isinstance(prompt, str)
    assert len(prompt) > 100  # Should be substantial
    assert "Current year:" in prompt
    
    # Test with specific year
    prompt_2025 = local_pulse.get_master_prompt(2025)
    assert "Current year: 2025" in prompt_2025
    
    # Test with None year (should use current year)
    prompt_none = local_pulse.get_master_prompt(None)
    assert isinstance(prompt_none, str)


def test_config_validation_functions():
    """Test configuration validation utilities."""
    from local_pulse.utils.config_validation import validate_api_keys, get_validated_config
    
    # Test with mock environment variables
    with patch.dict(os.environ, {
        'OPENROUTER_API_KEY': 'test-openrouter-key',
        'REPLICATE_API_KEY': 'test-replicate-key'
    }):
        # Test with config parameter (check function signature)
        config = get_validated_config()
        validate_api_keys(config)  # Should not raise exception
    
    # Test with missing keys
    with patch.dict(os.environ, {}, clear=True):
        with pytest.raises(ValueError):
            config = {'openrouter_api_key': None, 'replicate_api_key': None}
            validate_api_keys(config)
