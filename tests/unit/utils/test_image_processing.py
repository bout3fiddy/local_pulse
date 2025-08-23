"""
Functional tests for image processing utilities.

Tests image loading, validation, and processing functions.

@author: Local Pulse Team
@version: 3.0.0
"""

import pytest
import os
import tempfile
import numpy as np
from pathlib import Path
from PIL import Image

from local_pulse.utils.image_processing import (
    ImageError,
    load_image,
    load_image_from_bytes,
    validate_image_file,
    get_image_info,
    resize_image_if_needed
)


def create_test_image(width=100, height=100, format='JPEG'):
    """Create a test image file and return its path."""
    # Create a simple test image
    image = Image.new('RGB', (width, height), color='red')
    
    # Save to temporary file
    temp_file = tempfile.NamedTemporaryFile(suffix=f'.{format.lower()}', delete=False)
    image.save(temp_file.name, format=format)
    temp_file.close()
    
    return temp_file.name


def test_load_image_valid_file():
    """Test loading a valid image file."""
    image_path = create_test_image(200, 150)
    
    try:
        result = load_image(image_path)
        
        assert isinstance(result, np.ndarray)
        assert len(result.shape) == 3  # Height, Width, Channels
        assert result.shape[2] == 3  # BGR channels
        assert result.shape[0] == 150  # Height
        assert result.shape[1] == 200  # Width
        
    finally:
        os.unlink(image_path)


def test_load_image_nonexistent_file():
    """Test loading non-existent image file."""
    with pytest.raises(ImageError, match="Image file not found"):
        load_image("nonexistent_image.jpg")


def test_load_image_from_bytes_valid():
    """Test loading image from bytes."""
    # Create test image bytes
    image = Image.new('RGB', (100, 100), color='blue')
    
    from io import BytesIO
    with BytesIO() as bytes_io:
        image.save(bytes_io, format='JPEG')
        image_bytes = bytes_io.getvalue()
    
    result = load_image_from_bytes(image_bytes)
    
    assert isinstance(result, np.ndarray)
    assert len(result.shape) == 3
    assert result.shape[2] == 3


def test_validate_image_file_valid():
    """Test validating a valid image file."""
    image_path = create_test_image()
    
    try:
        # Should not raise exception
        validate_image_file(image_path)
    finally:
        os.unlink(image_path)


def test_get_image_info_valid():
    """Test getting image information."""
    image_path = create_test_image(300, 200)
    
    try:
        info = get_image_info(image_path)
        
        assert isinstance(info, dict)
        assert info['width'] == 300
        assert info['height'] == 200
        assert info['channels'] == 3
        assert info['filename'].endswith('.jpeg')
        assert info['file_size_bytes'] > 0
        
    finally:
        os.unlink(image_path)


def test_resize_image_if_needed_no_resize():
    """Test resize function when no resize is needed."""
    image_path = create_test_image(800, 600)
    
    try:
        original_image = load_image(image_path)
        resized_image = resize_image_if_needed(original_image, max_size=1000)
        
        # Should be the same since 800x600 < 1000
        assert resized_image.shape == original_image.shape
        
    finally:
        os.unlink(image_path)


def test_resize_image_if_needed_with_resize():
    """Test resize function when resize is needed."""
    image_path = create_test_image(1500, 1000)
    
    try:
        original_image = load_image(image_path)
        resized_image = resize_image_if_needed(original_image, max_size=800)
        
        # Should be resized
        assert max(resized_image.shape[:2]) <= 800
        assert resized_image.shape[2] == 3  # Channels preserved
        
    finally:
        os.unlink(image_path)
