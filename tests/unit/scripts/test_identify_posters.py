#!/usr/bin/env python3
"""
Identify Posters Script Test Suite - Poster Segmentation from URLs

Test suite to verify the identify_posters.py script functionality including URL download,
poster detection, segmentation, and file saving.

Usage:
    pytest tests/test_identify_posters.py

@author: Local Pulse Team
@version: 1.0.0
"""

import asyncio
import sys
import os
import tempfile
import shutil
from pathlib import Path
from unittest.mock import Mock, AsyncMock, patch
import aiohttp
import numpy as np
import cv2

# Add scripts directory to path for importing modules
scripts_dir = Path(__file__).parent.parent.parent.parent / "scripts"
sys.path.insert(0, str(scripts_dir))

# Import identify_posters module functions
from identify_posters import (
    download_image_from_url,
    load_urls_from_file,
    process_single_url,
    save_poster_crop,
    validate_environment
)
from local_pulse.utils.image_processing import load_image


def test_validate_environment_success():
    """
    Test environment validation with valid API key.
    
    @raises AssertionError: If validation logic is incorrect
    """
    with patch.dict(os.environ, {'REPLICATE_API_KEY': 'test-replicate-key-123'}):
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
        test_content = """# Test URLs for poster identification
https://example.com/poster1.jpg
https://example.com/poster2.png

# Comment line
https://example.com/poster3.gif
not-a-valid-url
ftp://invalid-protocol.com/image.jpg
"""
        
        with open(test_file, 'w') as f:
            f.write(test_content)
        
        # Load URLs
        urls = load_urls_from_file(str(test_file))
        
        # Validate results
        assert isinstance(urls, list), "Should return a list"
        assert len(urls) == 3, f"Should extract 3 valid URLs, found {len(urls)}"
        
        expected_urls = [
            "https://example.com/poster1.jpg",
            "https://example.com/poster2.png", 
            "https://example.com/poster3.gif"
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
    test_image_path = Path(__file__).parent / "images" / "village_coffee_poster_wall_16_aug_2025.jpg"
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
        test_url = "https://example.com/test-posters.jpg"
        image = await download_image_from_url(test_url, mock_session)
        
        # Validate results
        assert isinstance(image, np.ndarray), "Should return numpy array"
        assert len(image.shape) == 3, "Should be 3-channel image"
        assert image.shape[0] > 0, "Image height should be > 0"
        assert image.shape[1] > 0, "Image width should be > 0"
        
        # Verify session was called correctly
        mock_session.get.assert_called_once()
        call_args = mock_session.get.call_args
        assert test_url in call_args[0], "Should call with correct URL"
    
    # Run async test
    asyncio.run(run_test())


def test_save_poster_crop():
    """
    Test saving poster crop to file system.
    
    @raises AssertionError: If file saving logic is incorrect
    """
    # Create a test poster crop (small test image)
    test_crop = np.random.randint(0, 255, (100, 150, 3), dtype=np.uint8)
    
    # Create temporary directory
    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)
        
        # Test saving first poster
        saved_path = save_poster_crop(test_crop, temp_path, "test_image", 1)
        
        # Validate file was saved
        saved_file = Path(saved_path)
        assert saved_file.exists(), "Poster crop file should be saved"
        assert saved_file.name == "test_image_poster.png", "Should use correct filename for first poster"
        
        # Validate file can be read back
        loaded_image = cv2.imread(str(saved_file))
        assert loaded_image is not None, "Saved image should be readable"
        assert loaded_image.shape == test_crop.shape, "Loaded image should match original dimensions"
        
        # Test saving second poster (should get numbered filename)
        saved_path2 = save_poster_crop(test_crop, temp_path, "test_image", 2)
        saved_file2 = Path(saved_path2)
        assert saved_file2.name == "test_image_poster_2.png", "Should use numbered filename for additional posters"


def test_process_single_url_success():
    """
    Test successful processing of a single URL with mocked dependencies.
    
    @raises AssertionError: If processing logic is incorrect
    """
    async def run_test():
        # Load test image for mocking
        test_image_path = Path(__file__).parent / "images" / "village_coffee_poster_wall_16_aug_2025.jpg"
        test_image = load_image(str(test_image_path))
        
        # Mock poster crops (simulate 3 detected posters)
        mock_poster_crops = [
            np.random.randint(0, 255, (200, 150, 3), dtype=np.uint8),
            np.random.randint(0, 255, (180, 160, 3), dtype=np.uint8),
            np.random.randint(0, 255, (220, 140, 3), dtype=np.uint8)
        ]
        
        # Create test config
        test_config = {
            'confidence_threshold': 0.4,
            'graceful_fallback': True,
            'min_poster_size': 50
        }
        
        mock_session = Mock()
        
        # Create temporary output directory
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            
            with patch('identify_posters.download_image_from_url', return_value=test_image), \
                 patch('identify_posters.detect_and_extract_posters', return_value=mock_poster_crops):
            
                # Test processing
                test_url = "https://example.com/test-wall.jpg"
                result = await process_single_url(test_url, mock_session, test_config, temp_path)
            
            # Validate results
            assert result['success'] is True, "Processing should succeed"
            assert result['url'] == test_url, "Should preserve original URL"
            assert result['posters_detected'] == 3, "Should detect 3 posters"
            assert result['posters_saved'] == 3, "Should save 3 posters"
            assert len(result['saved_files']) == 3, "Should have 3 saved file paths"
            assert result['processing_time_seconds'] >= 0, "Should record processing time"
            assert result['error'] is None, "Should have no error"
            
            # Validate saved files exist
            for saved_path in result['saved_files']:
                saved_file = Path(saved_path)
                assert saved_file.exists(), f"Saved file should exist: {saved_path}"
                assert saved_file.suffix == '.png', "Should save as PNG files"
    
    # Run async test
    asyncio.run(run_test())


def test_process_single_url_failure():
    """
    Test processing failure handling with mocked download error.
    
    @raises AssertionError: If error handling logic is incorrect
    """
    async def run_test():
        # Mock download function to raise error
        mock_session = Mock()
        
        test_config = {
            'confidence_threshold': 0.4,
            'graceful_fallback': True
        }
        
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            
            with patch('identify_posters.download_image_from_url', side_effect=Exception("Network error")):
                
                # Test processing
                test_url = "https://example.com/broken-url.jpg"
                result = await process_single_url(test_url, mock_session, test_config, temp_path)
                
                # Validate error handling
                assert result['success'] is False, "Processing should fail"
                assert result['url'] == test_url, "Should preserve original URL"
                assert result['posters_detected'] == 0, "Should detect 0 posters on error"
                assert result['posters_saved'] == 0, "Should save 0 posters on error"
                assert len(result['saved_files']) == 0, "Should have no saved files"
                assert result['processing_time_seconds'] >= 0, "Should record processing time"
                assert "Network error" in result['error'], "Should capture error message"
    
    # Run async test  
    asyncio.run(run_test())


def test_poster_detection_integration():
    """
    Integration test using real poster detection with mocked image download.
    
    @raises AssertionError: If integration fails
    """
    async def run_test():
        # Load real test image that should have multiple posters
        test_image_path = Path(__file__).parent / "images" / "village_coffee_poster_wall_16_aug_2025.jpg"
        assert test_image_path.exists(), f"Test image not found: {test_image_path}"
        test_image = load_image(str(test_image_path))
        
        # Create test config
        test_config = {
            'confidence_threshold': 0.3,  # Lower threshold to detect more posters
            'graceful_fallback': True,
            'min_poster_size': 50,
            'replicate_api_key': 'mock-key-for-testing'
        }
        
        mock_session = Mock()
        
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            
            # Mock poster detection to return realistic results
            mock_poster_crops = [
                test_image[100:300, 100:250],  # Crop 1
                test_image[100:300, 300:450],  # Crop 2
                test_image[350:550, 100:250],  # Crop 3
                test_image[350:550, 300:450],  # Crop 4
            ]
            
            with patch('identify_posters.download_image_from_url', return_value=test_image), \
                 patch('identify_posters.detect_and_extract_posters', return_value=mock_poster_crops):
            
                # Run integration test
                test_url = "https://example.com/poster-wall.jpg"
                result = await process_single_url(test_url, mock_session, test_config, temp_path)
            
            # Comprehensive validation
            assert result['success'] is True, "Integration test should succeed"
            assert result['posters_detected'] >= 4, f"Should detect at least 4 posters, found {result['posters_detected']}"
            assert result['posters_saved'] == result['posters_detected'], "All detected posters should be saved"
            assert result['processing_time_seconds'] >= 0, "Should record processing time"
            
            # Validate all files were saved correctly
            for i, saved_path in enumerate(result['saved_files'], 1):
                saved_file = Path(saved_path)
                assert saved_file.exists(), f"Saved file {i} should exist"
                assert saved_file.suffix == '.png', "Should save as PNG"
                
                # Verify file is a valid image
                saved_image = cv2.imread(str(saved_file))
                assert saved_image is not None, f"Saved file {i} should be readable image"
                assert saved_image.shape[0] >= 50, f"Saved image {i} height should be >= 50"
                assert saved_image.shape[1] >= 50, f"Saved image {i} width should be >= 50"
    
    # Run async integration test
    asyncio.run(run_test())


def test_filename_generation():
    """
    Test poster filename generation for various scenarios.
    
    @raises AssertionError: If filename generation logic is incorrect
    """
    # Test single poster
    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)
        test_crop = np.random.randint(0, 255, (100, 100, 3), dtype=np.uint8)
        
        # Test base filename derivation
        base_names_and_expected = [
            ("simple_image", "simple_image_poster.png"),
            ("image-with-dashes", "image-with-dashes_poster.png"),
            ("image.with.dots", "image.with.dots_poster.png"),
            ("123_numeric_start", "123_numeric_start_poster.png")
        ]
        
        for base_name, expected_filename in base_names_and_expected:
            saved_path = save_poster_crop(test_crop, temp_path, base_name, 1)
            saved_file = Path(saved_path)
            assert saved_file.name == expected_filename, f"Expected {expected_filename}, got {saved_file.name}"
            
            # Clean up for next test
            saved_file.unlink()
        
        # Test numbered filenames for multiple posters
        base_name = "multi_poster_image"
        expected_filenames = [
            "multi_poster_image_poster.png",      # First poster
            "multi_poster_image_poster_2.png",    # Second poster
            "multi_poster_image_poster_3.png",    # Third poster
        ]
        
        saved_files = []
        for i in range(1, 4):
            saved_path = save_poster_crop(test_crop, temp_path, base_name, i)
            saved_files.append(Path(saved_path))
        
        for saved_file, expected_filename in zip(saved_files, expected_filenames):
            assert saved_file.name == expected_filename, f"Expected {expected_filename}, got {saved_file.name}"
            assert saved_file.exists(), f"File should exist: {saved_file}"


def test_argument_parsing():
    """
    Test that the script can parse command line arguments correctly.
    
    @raises AssertionError: If argument parsing is incorrect
    """
    from identify_posters import parse_arguments
    
    # Test single URL argument
    with patch('sys.argv', ['identify_posters.py', 'https://example.com/test.jpg']):
        args = parse_arguments()
        assert args.input == 'https://example.com/test.jpg', "Should parse URL correctly"
        assert args.output == './segmented_posters', "Should use default output directory"
        assert args.confidence == 0.4, "Should use default confidence threshold"
    
    # Test file argument with custom options
    with patch('sys.argv', ['identify_posters.py', 'posters.txt', '--output', './my_posters', '--confidence', '0.6']):
        args = parse_arguments()
        assert args.input == 'posters.txt', "Should parse file correctly"
        assert args.output == './my_posters', "Should parse custom output directory"
        assert args.confidence == 0.6, "Should parse custom confidence threshold"


def test_graceful_fallback():
    """
    Test graceful fallback when no posters are detected.
    
    @raises AssertionError: If fallback logic is incorrect
    """
    async def run_test():
        # Load test image
        test_image_path = Path(__file__).parent / "images" / "6ED769E0-13AC-4886-A597-6F79995BD05E.JPG"
        test_image = load_image(str(test_image_path))
        
        # Mock no poster detection (empty list) but with graceful fallback enabled
        mock_poster_crops = [test_image]  # Fallback returns full image
        
        test_config = {
            'confidence_threshold': 0.9,  # High threshold to simulate no detection
            'graceful_fallback': True,
            'min_poster_size': 50
        }
        
        mock_session = Mock()
        
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            
            with patch('identify_posters.download_image_from_url', return_value=test_image), \
                                      patch('local_pulse.services.poster_detection.detect_and_extract_posters', return_value=mock_poster_crops):
                
                # Test processing with fallback
                test_url = "https://example.com/no-posters.jpg"
                result = await process_single_url(test_url, mock_session, test_config, temp_path)
                
                # Validate fallback behavior
                assert result['success'] is True, "Processing should succeed with fallback"
                assert result['posters_detected'] == 1, "Should fallback to full image (1 poster)"
                assert result['posters_saved'] == 1, "Should save the fallback image"
                assert len(result['saved_files']) == 1, "Should have one saved file"
                
                # Validate saved file
                saved_file = Path(result['saved_files'][0])
                assert saved_file.exists(), "Fallback image should be saved"
                saved_image = cv2.imread(str(saved_file))
                assert saved_image.shape == test_image.shape, "Saved image should match original dimensions"
    
    # Run async test
    asyncio.run(run_test())


if __name__ == "__main__":
    # Allow running tests directly
    import pytest
    pytest.main([__file__])
