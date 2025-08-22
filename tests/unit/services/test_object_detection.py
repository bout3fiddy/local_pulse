#!/usr/bin/env python3
"""
Object Detection Test Suite - Poster Segmentation

Test suite to verify poster detection and segmentation functionality.
Tests that the village_coffee_poster_wall image segments at least 4 valid posters.

Usage:
    pytest tests/test_object_detection.py

@author: Local Pulse Team
@version: 1.0.0
"""

import asyncio
import sys
import os
from pathlib import Path

# Add parent directory to path for importing local_pulse
sys.path.insert(0, str(Path(__file__).parent.parent))

import cv2
import numpy as np
from local_pulse.services.analysis.poster_detection import detect_and_extract_posters
from local_pulse.config import get_config


def test_poster_detection():
    """
    Test poster detection and segmentation with village_coffee image.
    
    Expected: At least 4 valid posters should be detected and segmented.
    
    @raises AssertionError: If poster detection fails validation
    """
    # Test image path
    test_image_path = Path(__file__).parent / "images" / "village_coffee_poster_wall_16_aug_2025.jpg"
    
    # Assert test image exists
    assert test_image_path.exists(), f"Test image not found: {test_image_path}"
    
    # Load image
    image = cv2.imread(str(test_image_path))
    assert image is not None, f"Could not load image: {test_image_path}"
    
    # Assert image has reasonable dimensions
    assert len(image.shape) == 3, "Image should be 3-channel (color)"
    assert image.shape[0] > 100, "Image height should be > 100px"
    assert image.shape[1] > 100, "Image width should be > 100px"
    
    # Get configuration
    config = get_config()
    assert isinstance(config, dict), "Config should be a dictionary"
    
    # Detect and extract posters using synchronous call
    poster_crops = asyncio.run(detect_and_extract_posters(image, config))
    
    # Print detection results for inspection
    print(f"\n🔍 POSTER DETECTION RESULTS:")
    print(f"Found {len(poster_crops)} posters in image")
    for i, poster in enumerate(poster_crops):
        if isinstance(poster, np.ndarray):
            print(f"  Poster {i+1}: {poster.shape[1]}x{poster.shape[0]} pixels")
    
    # Assert results
    assert isinstance(poster_crops, list), "Poster crops should be a list"
    
    num_posters = len(poster_crops)
    min_expected = 4
    
    # Main assertion: should find at least minimum expected posters
    assert num_posters >= min_expected, f"Expected at least {min_expected} posters, found {num_posters}"
    
    # Validate each detected poster
    for i, poster in enumerate(poster_crops):
        assert isinstance(poster, np.ndarray), f"Poster {i+1} should be numpy array"
        assert len(poster.shape) == 3, f"Poster {i+1} should be 3-channel image"
        assert poster.shape[0] > 0, f"Poster {i+1} height should be > 0"
        assert poster.shape[1] > 0, f"Poster {i+1} width should be > 0"
        
        # Assert reasonable poster size (not too small)
        min_size = config.get('min_poster_size', 50)
        assert poster.shape[0] >= min_size, f"Poster {i+1} height {poster.shape[0]} < min {min_size}"
        assert poster.shape[1] >= min_size, f"Poster {i+1} width {poster.shape[1]} < min {min_size}"


def test_poster_detection_config():
    """
    Test that poster detection respects configuration parameters.
    
    @raises AssertionError: If configuration validation fails
    """
    # Get configuration
    config = get_config()
    
    # Assert required config parameters exist
    assert 'confidence_threshold' in config, "Missing confidence_threshold in config"
    assert 'min_poster_size' in config, "Missing min_poster_size in config"
    
    # Assert reasonable values
    confidence_threshold = config['confidence_threshold']
    assert 0.0 <= confidence_threshold <= 1.0, f"Invalid confidence_threshold: {confidence_threshold}"
    
    min_poster_size = config['min_poster_size']
    assert min_poster_size > 0, f"Invalid min_poster_size: {min_poster_size}"
