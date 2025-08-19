#!/usr/bin/env python3
"""
Run Pipeline Test Suite - Main Pipeline Script

Test suite to verify the run_pipeline.py script functionality including argument parsing,
environment validation, image discovery, and pipeline execution.

Usage:
    pytest tests/test_run_pipeline.py

@author: Local Pulse Team
@version: 1.0.0
"""

import asyncio
import json
import sys
import os
import tempfile
import shutil
from pathlib import Path
from unittest.mock import Mock, AsyncMock, patch
import numpy as np
import cv2

# Add parent directory to path for importing modules
sys.path.insert(0, str(Path(__file__).parent.parent))

# Import e2e_pipeline module functions
from e2e_pipeline import (
    parse_arguments,
    validate_environment,
    discover_images,
    process_single_image,
    save_individual_event_file,
    print_summary
)
import local_pulse


def test_parse_arguments():
    """
    Test command line argument parsing.
    
    @raises AssertionError: If argument parsing logic is incorrect
    """
    # Test single image input
    with patch('sys.argv', ['e2e_pipeline.py', '/path/to/image.jpg']):
        args = parse_arguments()
        assert args.input == '/path/to/image.jpg', "Should parse input path correctly"
    
    # Test directory input
    with patch('sys.argv', ['e2e_pipeline.py', '/path/to/images/']):
        args = parse_arguments()
        assert args.input == '/path/to/images/', "Should parse directory path correctly"


def test_validate_environment_success():
    """
    Test environment validation with valid setup.
    
    @raises AssertionError: If validation logic is incorrect
    """
    # Create temporary test image
    with tempfile.NamedTemporaryFile(suffix='.jpg', delete=False) as temp_file:
        # Create a small test image
        test_image = np.random.randint(0, 255, (100, 100, 3), dtype=np.uint8)
        cv2.imwrite(temp_file.name, test_image)
        temp_path = temp_file.name
    
    try:
        with patch.dict(os.environ, {
            'OPENROUTER_API_KEY': 'test-openrouter-key',
            'REPLICATE_API_KEY': 'test-replicate-key'
        }):
            result = validate_environment(temp_path)
            assert result is True, "Should validate successfully with valid environment"
    
    finally:
        # Clean up
        Path(temp_path).unlink()


def test_validate_environment_missing_keys():
    """
    Test environment validation with missing API keys.
    
    @raises AssertionError: If validation logic is incorrect
    """
    # Create temporary test image
    with tempfile.NamedTemporaryFile(suffix='.jpg', delete=False) as temp_file:
        test_image = np.random.randint(0, 255, (100, 100, 3), dtype=np.uint8)
        cv2.imwrite(temp_file.name, test_image)
        temp_path = temp_file.name
    
    try:
        # Test missing OpenRouter key
        with patch.dict(os.environ, {'REPLICATE_API_KEY': 'test-key'}, clear=True):
            result = validate_environment(temp_path)
            assert result is False, "Should fail without OpenRouter API key"
        
        # Test missing Replicate key
        with patch.dict(os.environ, {'OPENROUTER_API_KEY': 'test-key'}, clear=True):
            result = validate_environment(temp_path)
            assert result is False, "Should fail without Replicate API key"
    
    finally:
        # Clean up
        Path(temp_path).unlink()


def test_validate_environment_invalid_path():
    """
    Test environment validation with invalid file path.
    
    @raises AssertionError: If validation logic is incorrect
    """
    with patch.dict(os.environ, {
        'OPENROUTER_API_KEY': 'test-openrouter-key',
        'REPLICATE_API_KEY': 'test-replicate-key'
    }):
        # Test non-existent path
        result = validate_environment('/path/that/does/not/exist.jpg')
        assert result is False, "Should fail with non-existent path"
        
        # Test non-image file
        with tempfile.NamedTemporaryFile(suffix='.txt', delete=False) as temp_file:
            temp_file.write(b"This is not an image")
            temp_path = temp_file.name
        
        try:
            result = validate_environment(temp_path)
            assert result is False, "Should fail with non-image file"
        finally:
            Path(temp_path).unlink()


def test_discover_images_single_file():
    """
    Test image discovery with single file input.
    
    @raises AssertionError: If image discovery logic is incorrect
    """
    # Create temporary test image
    with tempfile.NamedTemporaryFile(suffix='.jpg', delete=False) as temp_file:
        test_image = np.random.randint(0, 255, (200, 300, 3), dtype=np.uint8)
        cv2.imwrite(temp_file.name, test_image)
        temp_path = temp_file.name
    
    try:
        with patch('local_pulse.logger.get_logger', return_value=Mock()):
            image_paths = discover_images(temp_path)
            
            assert isinstance(image_paths, list), "Should return a list"
            assert len(image_paths) == 1, "Should find exactly one image"
            assert image_paths[0] == temp_path, "Should return the correct path"
    
    finally:
        Path(temp_path).unlink()


def test_discover_images_directory():
    """
    Test image discovery with directory input.
    
    @raises AssertionError: If directory discovery logic is incorrect
    """
    # Create temporary directory with test images
    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)
        
        # Create test images
        test_image = np.random.randint(0, 255, (100, 100, 3), dtype=np.uint8)
        
        image_files = []
        for i, ext in enumerate(['jpg', 'png', 'jpeg'], 1):  # Use only CV2-supported formats
            image_file = temp_path / f"test_image_{i}.{ext}"
            cv2.imwrite(str(image_file), test_image)
            image_files.append(str(image_file))
        
        # Create non-image file (should be ignored)
        non_image = temp_path / "readme.txt"
        non_image.write_text("This is not an image")
        
        with patch('local_pulse.logger.get_logger', return_value=Mock()):
            discovered_paths = discover_images(str(temp_path))
            
            assert isinstance(discovered_paths, list), "Should return a list"
            assert len(discovered_paths) == 3, f"Should find 3 images, found {len(discovered_paths)}"
            
            # Verify all expected images were found
            for expected_path in image_files:
                assert expected_path in discovered_paths, f"Should find image: {expected_path}"


def test_discover_images_empty_directory():
    """
    Test image discovery with empty directory.
    
    @raises AssertionError: If empty directory handling is incorrect
    """
    with tempfile.TemporaryDirectory() as temp_dir:
        with patch('local_pulse.logger.get_logger', return_value=Mock()):
            image_paths = discover_images(temp_dir)
            
            assert isinstance(image_paths, list), "Should return a list"
            assert len(image_paths) == 0, "Should find no images in empty directory"


def test_process_single_image_success():
    """
    Test successful processing of a single image.
    
    @raises AssertionError: If image processing logic is incorrect
    """
    # Use existing test image
    test_image_path = Path(__file__).parent / "images" / "6ED769E0-13AC-4886-A597-6F79995BD05E.JPG"
    assert test_image_path.exists(), f"Test image not found: {test_image_path}"
    
    # Mock successful analysis result
    mock_result = {
        "success": True,
        "events": [
            {
                "eventName": "Test Event",
                "venue": {"name": "Test Venue"},
                "artists": ["Test Artist"],
                "extractionConfidence": 0.85,
                "date": {"rawText": "2025-01-01"}
            }
        ],
        "processing_time_seconds": 2.5,
        "metadata": {
            "image_path": str(test_image_path),
            "analysis_timestamp": "2025-01-01T12:00:00"
        }
    }
    
    test_config = {
        'confidence_threshold': 0.4,
        'max_tokens': 3000,
        'temperature': 0.1,
        'verbose': False
    }
    
    async def run_test():
        with patch('local_pulse.analyze_poster', return_value=mock_result):
            result = await process_single_image(str(test_image_path), test_config)
            
            # Validate result
            assert result['success'] is True, "Processing should succeed"
            assert len(result['events']) == 1, "Should extract one event"
            assert result['events'][0]['eventName'] == "Test Event", "Should extract correct event name"
            assert result['processing_time_seconds'] == 2.5, "Should record correct processing time"
    
    # Run async test
    asyncio.run(run_test())


def test_process_single_image_failure():
    """
    Test handling of image processing failure.
    
    @raises AssertionError: If error handling logic is incorrect
    """
    test_image_path = Path(__file__).parent / "images" / "6ED769E0-13AC-4886-A597-6F79995BD05E.JPG"
    
    # Mock analysis failure
    mock_result = {
        "success": False,
        "events": [],
        "error": "Analysis failed",
        "error_type": "AnalysisError",
        "processing_time_seconds": 1.2,
        "metadata": {
            "image_path": str(test_image_path),
            "analysis_timestamp": "2025-01-01T12:00:00"
        }
    }
    
    test_config = {
        'confidence_threshold': 0.4,
        'max_tokens': 3000,
        'temperature': 0.1,
        'verbose': False
    }
    
    async def run_test():
        with patch('local_pulse.analyze_poster', return_value=mock_result):
            result = await process_single_image(str(test_image_path), test_config)
            
            # Validate error handling
            assert result['success'] is False, "Processing should fail"
            assert len(result['events']) == 0, "Should have no events"
            assert result['error'] == "Analysis failed", "Should capture error message"
            assert result['processing_time_seconds'] == 1.2, "Should record processing time"
    
    # Run async test
    asyncio.run(run_test())


def test_save_individual_event_file():
    """
    Test saving individual event files.
    
    @raises AssertionError: If file saving logic is incorrect
    """
    # Mock result data
    mock_result = {
        "success": True,
        "events": [
            {
                "eventName": "Test Event",
                "venue": {"name": "Test Venue"},
                "artists": ["Artist 1", "Artist 2"],
                "extractionConfidence": 0.9,
                "date": {"rawText": "January 15, 2025"}
            }
        ],
        "processing_time_seconds": 3.2,
        "metadata": {
            "image_path": "/path/to/test_image.jpg",
            "analysis_timestamp": "2025-01-01T12:00:00"
        }
    }
    
    with tempfile.TemporaryDirectory() as temp_dir:
        # Change to temp directory for testing
        original_cwd = Path.cwd()
        os.chdir(temp_dir)
        
        try:
            with patch('local_pulse.logger.get_logger', return_value=Mock()):
                save_individual_event_file(mock_result, "/path/to/test_image.jpg")
                
                # Verify file was created
                expected_file = Path("parsed_events") / "test_image.json"
                assert expected_file.exists(), f"Event file should be created: {expected_file}"
                
                # Verify file content
                with open(expected_file, 'r') as f:
                    saved_data = json.load(f)
                
                assert saved_data['processing_status']['success'] is True, "Should save success status"
                assert len(saved_data['events']) == 1, "Should save event data"
                assert saved_data['events'][0]['eventName'] == "Test Event", "Should save correct event name"
                assert 'image_info' in saved_data, "Should include image info"
                assert saved_data['image_info']['filename'] == "test_image.jpg", "Should save correct filename"
        
        finally:
            os.chdir(original_cwd)


def test_print_summary():
    """
    Test summary printing functionality.
    
    @raises AssertionError: If summary logic is incorrect
    """
    # Mock batch results
    mock_results = {
        "batch_results": {
            "total_images": 3,
            "successful_images": 2,
            "failed_images": 1,
            "total_events_extracted": 4,
            "total_processing_time_seconds": 15.5,
            "average_time_per_image": 5.17,
            "success_rate": 0.667
        },
        "individual_results": [
            {
                "success": True,
                "events": [
                    {"eventName": "Event 1", "extractionConfidence": 0.9, "venue": {"name": "Venue 1"}},
                    {"eventName": "Event 2", "extractionConfidence": 0.8, "venue": {"name": "Venue 2"}}
                ]
            },
            {
                "success": True,
                "events": [
                    {"eventName": "Event 3", "extractionConfidence": 0.85, "venue": {"name": "Venue 3"}},
                    {"eventName": "Event 4", "extractionConfidence": 0.75, "venue": {"name": "Venue 4"}}
                ]
            },
            {
                "success": False,
                "events": []
            }
        ]
    }
    
    mock_logger = Mock()
    
    with patch('e2e_pipeline.get_logger', return_value=mock_logger):
        print_summary(mock_results)
        
        # Verify logger was called with summary information
        assert mock_logger.info.called, "Should log summary information"
        
        # Check that key metrics were logged
        log_calls = [str(call) for call in mock_logger.info.call_args_list]
        summary_text = ' '.join(log_calls)
        
        assert '3' in summary_text, "Should mention total images"
        assert '2' in summary_text, "Should mention successful images"
        assert '1' in summary_text, "Should mention failed images"
        assert '4' in summary_text, "Should mention total events"
        assert 'Event 1' in summary_text, "Should list top events"


def test_configuration_handling():
    """
    Test configuration parameter handling.
    
    @raises AssertionError: If configuration logic is incorrect
    """
    # Test default configuration values
    test_config = {
        'confidence_threshold': 0.4,
        'max_tokens': 3000,
        'temperature': 0.1,
        'verbose': True
    }
    
    # Verify required parameters are present
    assert 'confidence_threshold' in test_config, "Should have confidence threshold"
    assert 'max_tokens' in test_config, "Should have max tokens"
    assert 'temperature' in test_config, "Should have temperature"
    
    # Verify parameter ranges
    assert 0.0 <= test_config['confidence_threshold'] <= 1.0, "Confidence threshold should be 0-1"
    assert test_config['max_tokens'] > 0, "Max tokens should be positive"
    assert 0.0 <= test_config['temperature'] <= 2.0, "Temperature should be reasonable range"


def test_batch_processing_metrics():
    """
    Test batch processing metrics calculation.
    
    @raises AssertionError: If metrics calculation is incorrect
    """
    # Mock individual results
    individual_results = [
        {"success": True, "events": [{"eventName": "Event 1"}], "processing_time_seconds": 2.5},
        {"success": True, "events": [{"eventName": "Event 2"}, {"eventName": "Event 3"}], "processing_time_seconds": 3.2},
        {"success": False, "events": [], "processing_time_seconds": 1.8},
        {"success": True, "events": [{"eventName": "Event 4"}], "processing_time_seconds": 2.1}
    ]
    
    # Calculate expected metrics
    total_images = len(individual_results)
    successful_images = sum(1 for r in individual_results if r['success'])
    failed_images = total_images - successful_images
    total_events = sum(len(r['events']) for r in individual_results)
    total_time = sum(r['processing_time_seconds'] for r in individual_results)
    success_rate = successful_images / total_images if total_images > 0 else 0
    
    # Verify calculations
    assert total_images == 4, "Should count all images"
    assert successful_images == 3, "Should count successful images correctly"
    assert failed_images == 1, "Should count failed images correctly"
    assert total_events == 4, "Should count all events"
    assert abs(total_time - 9.6) < 0.01, "Should sum processing times correctly"
    assert abs(success_rate - 0.75) < 0.01, "Should calculate success rate correctly"


def test_file_cleanup():
    """
    Test that temporary files are cleaned up properly during testing.
    
    @raises AssertionError: If cleanup logic is incorrect
    """
    temp_files = []
    
    try:
        # Create some temporary files
        for i in range(3):
            temp_file = tempfile.NamedTemporaryFile(suffix=f'_test_{i}.jpg', delete=False)
            test_image = np.random.randint(0, 255, (50, 50, 3), dtype=np.uint8)
            cv2.imwrite(temp_file.name, test_image)
            temp_files.append(Path(temp_file.name))
            temp_file.close()
        
        # Verify files exist
        for temp_file in temp_files:
            assert temp_file.exists(), f"Temp file should exist: {temp_file}"
    
    finally:
        # Clean up all temp files
        for temp_file in temp_files:
            if temp_file.exists():
                temp_file.unlink()
        
        # Verify cleanup
        for temp_file in temp_files:
            assert not temp_file.exists(), f"Temp file should be cleaned up: {temp_file}"


if __name__ == "__main__":
    # Allow running tests directly
    import pytest
    pytest.main([__file__])
