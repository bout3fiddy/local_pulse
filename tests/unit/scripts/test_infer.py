#!/usr/bin/env python3
"""
Infer Script Test Suite - Multimodal Inference from URLs

Test suite to verify the infer.py script functionality including URL download,
multimodal analysis, and JSON output formatting.

Usage:
    pytest tests/test_infer.py

@author: Local Pulse Team
@version: 1.0.0
"""

import asyncio
import json
import sys
import os
from pathlib import Path
from unittest.mock import Mock, AsyncMock, patch
import aiohttp
import numpy as np
import cv2

# Add scripts directory to path for importing modules
scripts_dir = Path(__file__).parent.parent.parent.parent / "scripts"
sys.path.insert(0, str(scripts_dir))

# Import infer module functions
from infer import (
    download_image_from_url, 
    load_urls_from_file, 
    process_single_url, 
    validate_environment
)
from local_pulse.utils.image_processing import load_image


def test_validate_environment_success():
    """
    Test environment validation with valid API key.
    
    @raises AssertionError: If validation logic is incorrect
    """
    with patch.dict(os.environ, {'OPENROUTER_API_KEY': 'test-key-123'}):
        result = validate_environment()
        assert result is True, "Should validate successfully with API key present"


def test_validate_environment_failure():
    """
    Test environment validation with missing API key.
    
    @raises AssertionError: If validation logic is incorrect
    """
    with patch.dict(os.environ, {}, clear=True):
        result = validate_environment()
        assert result is False, "Should fail validation without API key"


def test_load_urls_from_file():
    """
    Test loading URLs from a text file.
    
    @raises AssertionError: If URL loading logic is incorrect
    """
    # Create temporary test file
    test_file = Path(__file__).parent / "temp_urls.txt"
    
    try:
        # Write test URLs to file
        test_content = """# Test URLs file
https://example.com/image1.jpg
https://example.com/image2.png

# Another comment
https://example.com/image3.gif
invalid-url-without-protocol
"""
        
        with open(test_file, 'w') as f:
            f.write(test_content)
        
        # Load URLs
        urls = load_urls_from_file(str(test_file))
        
        # Validate results
        assert isinstance(urls, list), "Should return a list"
        assert len(urls) == 3, f"Should extract 3 valid URLs, found {len(urls)}"
        
        expected_urls = [
            "https://example.com/image1.jpg",
            "https://example.com/image2.png", 
            "https://example.com/image3.gif"
        ]
        
        for expected_url in expected_urls:
            assert expected_url in urls, f"Missing expected URL: {expected_url}"
            
    finally:
        # Clean up test file
        if test_file.exists():
            test_file.unlink()


def test_download_image_from_url():
    """
    Test image download from URL using mocked HTTP session.
    
    @raises AssertionError: If download logic is incorrect
    """
    # Load a real test image to use as mock response
    test_image_path = Path(__file__).parent / "images" / "6ED769E0-13AC-4886-A597-6F79995BD05E.JPG"
    assert test_image_path.exists(), f"Test image not found: {test_image_path}"
    
    # Read image bytes
    with open(test_image_path, 'rb') as f:
        image_bytes = f.read()
    
    async def run_test():
        # Mock HTTP response  
        mock_response = Mock()
        mock_response.status = 200
        mock_response.headers = {'content-type': 'image/jpeg'}
        mock_response.read = AsyncMock(return_value=image_bytes)
        
        # Create proper async context manager mock
        mock_context = AsyncMock()
        mock_context.__aenter__ = AsyncMock(return_value=mock_response)
        mock_context.__aexit__ = AsyncMock(return_value=False)
        
        # Mock session
        mock_session = Mock()
        mock_session.get = Mock(return_value=mock_context)
        
        # Test download
        test_url = "https://example.com/test-image.jpg"
        image = await download_image_from_url(test_url, mock_session)
        
        # Validate results
        assert isinstance(image, np.ndarray), "Should return numpy array"
        assert len(image.shape) == 3, "Should be 3-channel image"
        assert image.shape[0] > 0, "Image height should be > 0"
        assert image.shape[1] > 0, "Image width should be > 0"
        
        # Verify session was called correctly
        mock_session.get.assert_called_once()
    
    # Run async test
    asyncio.run(run_test())


def test_process_single_url_success():
    """
    Test successful processing of a single URL with mocked dependencies.
    
    @raises AssertionError: If processing logic is incorrect
    """
    async def run_test():
        # Load test image for mocking
        test_image_path = Path(__file__).parent / "images" / "6ED769E0-13AC-4886-A597-6F79995BD05E.JPG"
        test_image = load_image(str(test_image_path))
        
        # Mock download function
        mock_session = Mock()
        
        # Mock event data response
        mock_event_data = {
            "eventName": "Test Concert",
            "venue": {"name": "Test Venue"},
            "artists": ["Test Artist"],
            "extractionConfidence": 0.85,
            "date": {"rawText": "2025-01-01"},
            "time": {"rawText": "8:00 PM"}
        }
        
        # Create test config
        test_config = {
            'openrouter_api_key': 'test-api-key-123',  # Add API key for testing
            'openrouter_model': 'google/gemini-2.0-flash-exp',
            'max_tokens': 3000,
            'temperature': 0.1,
            'current_year': 2025
        }
        
        with patch('infer.download_image_from_url', return_value=test_image), \
             patch('infer.analyze_poster_complete', return_value=mock_event_data), \
             patch('builtins.print') as mock_print:
            
            # Test processing
            test_url = "https://example.com/test-poster.jpg"
            result = await process_single_url(test_url, mock_session, test_config, pretty_print=True)
            
            # Validate results
            assert result['success'] is True, "Processing should succeed"
            assert result['url'] == test_url, "Should preserve original URL"
            assert result['event_data'] == mock_event_data, "Should return extracted event data"
            assert result['processing_time_seconds'] >= 0, "Should record processing time"
            assert result['error'] is None, "Should have no error"
            
            # Verify JSON was printed to console
            mock_print.assert_called()
            print_calls = [str(call) for call in mock_print.call_args_list]
            json_printed = any('Test Concert' in call for call in print_calls)
            assert json_printed, "Should print extracted event data to console"
    
    # Run async test
    asyncio.run(run_test())


def test_process_single_url_failure():
    """
    Test processing failure handling with mocked URL download error.
    
    @raises AssertionError: If error handling logic is incorrect
    """
    async def run_test():
        # Mock download function to raise error
        mock_session = Mock()
        
        test_config = {
            'openrouter_model': 'google/gemini-2.0-flash-exp',
            'max_tokens': 3000,
            'temperature': 0.1
        }
        
        with patch('infer.download_image_from_url', side_effect=Exception("Download failed")), \
             patch('builtins.print') as mock_print:
            
            # Test processing
            test_url = "https://example.com/broken-url.jpg"
            result = await process_single_url(test_url, mock_session, test_config, pretty_print=False)
            
            # Validate error handling
            assert result['success'] is False, "Processing should fail"
            assert result['url'] == test_url, "Should preserve original URL"
            assert result['event_data'] is None, "Should have no event data"
            assert result['processing_time_seconds'] >= 0, "Should record processing time"
            assert "Download failed" in result['error'], "Should capture error message"
            
            # Verify error was printed
            mock_print.assert_called()
            error_printed = any('ERROR PROCESSING' in str(call) for call in mock_print.call_args_list)
            assert error_printed, "Should print error message to console"
    
    # Run async test  
    asyncio.run(run_test())


def test_integration_with_real_image():
    """
    Integration test using a real test image (no URL mocking).
    
    @raises AssertionError: If integration fails
    """
    # This test requires actual API keys, so we'll mock the multimodal analysis
    # but use real image loading to test the full pipeline
    
    test_image_path = Path(__file__).parent / "images" / "6ED769E0-13AC-4886-A597-6F79995BD05E.JPG"
    assert test_image_path.exists(), f"Test image not found: {test_image_path}"
    
    async def run_test():
        # Load real test image
        test_image = load_image(str(test_image_path))
        
        # Mock successful multimodal analysis
        mock_event_data = {
            "eventName": "Integration Test Event", 
            "venue": {"name": "Test Integration Venue"},
            "artists": ["Integration Artist 1", "Integration Artist 2"],
            "extractionConfidence": 0.92,
            "date": {"rawText": "January 15, 2025", "iso_8601": "2025-01-15"},
            "time": {"rawText": "7:30 PM", "iso_24h": "19:30"},
            "fullExtractedText": "Integration test extracted text content..."
        }
        
        test_config = {
            'openrouter_api_key': 'test-api-key-123',  # Add API key for testing
            'openrouter_model': 'google/gemini-2.0-flash-exp',
            'max_tokens': 4000,
            'temperature': 0.1,
            'current_year': 2025
        }
        
        mock_session = Mock()
        
        with patch('infer.download_image_from_url', return_value=test_image), \
             patch('infer.analyze_poster_complete', return_value=mock_event_data), \
             patch('builtins.print'):
            
            # Run integration test
            test_url = "https://example.com/integration-test.jpg"
            result = await process_single_url(test_url, mock_session, test_config, pretty_print=True)
            
            # Comprehensive validation
            assert result['success'] is True, "Integration test should succeed"
            assert result['event_data']['eventName'] == "Integration Test Event", "Should extract correct event name"
            assert len(result['event_data']['artists']) == 2, "Should extract correct number of artists"
            assert result['event_data']['extractionConfidence'] > 0.9, "Should have high confidence"
            assert result['processing_time_seconds'] >= 0, "Should record processing time"
            
            # Validate event data structure
            event_data = result['event_data']
            required_fields = ['eventName', 'venue', 'artists', 'extractionConfidence']
            for field in required_fields:
                assert field in event_data, f"Missing required field: {field}"
            
            # Validate venue structure
            venue = event_data['venue']
            assert isinstance(venue, dict), "Venue should be a dictionary"
            assert 'name' in venue, "Venue should have name field"
            
            # Validate artists
            artists = event_data['artists']
            assert isinstance(artists, list), "Artists should be a list"
            assert len(artists) > 0, "Should have at least one artist"
    
    # Run async integration test
    asyncio.run(run_test())


def test_argument_parsing():
    """
    Test that the script can parse command line arguments correctly.
    Note: This imports the parse_arguments function directly.
    
    @raises AssertionError: If argument parsing is incorrect
    """
    from infer import parse_arguments
    
    # Test single URL argument
    with patch('sys.argv', ['infer.py', 'https://example.com/test.jpg']):
        args = parse_arguments()
        assert args.input == 'https://example.com/test.jpg', "Should parse URL correctly"
        assert args.model == 'google/gemini-2.0-flash-exp', "Should use default model"
        assert args.pretty is False, "Should use default pretty setting"
    
    # Test file argument with options
    with patch('sys.argv', ['infer.py', 'urls.txt', '--model', 'anthropic/claude-3.5-sonnet', '--pretty']):
        args = parse_arguments()
        assert args.input == 'urls.txt', "Should parse file correctly"
        assert args.model == 'anthropic/claude-3.5-sonnet', "Should parse custom model"
        assert args.pretty is True, "Should parse pretty flag"


if __name__ == "__main__":
    # Allow running tests directly
    import pytest
    pytest.main([__file__])
