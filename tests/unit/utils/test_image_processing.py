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


def test_load_image_invalid_file():
    """Test loading invalid image file."""
    # Create a text file with image extension
    with tempfile.NamedTemporaryFile(suffix='.jpg', mode='w', delete=False) as temp_file:
        temp_file.write("This is not an image")
        temp_path = temp_file.name
    
    try:
        with pytest.raises(ImageError):
            load_image(temp_path)
    finally:
        os.unlink(temp_path)


def test_load_image_from_path_object():
    """Test loading image using Path object."""
    image_path = create_test_image()
    
    try:
        result = load_image(Path(image_path))
        assert isinstance(result, np.ndarray)
    finally:
        os.unlink(image_path)


def test_load_image_from_bytes_valid():
    """Test loading image from bytes."""
    # Create test image bytes
    image = Image.new('RGB', (100, 100), color='blue')
    
    with tempfile.BytesIO() as bytes_io:
        image.save(bytes_io, format='JPEG')
        image_bytes = bytes_io.getvalue()
    
    result = load_image_from_bytes(image_bytes)
    
    assert isinstance(result, np.ndarray)
    assert len(result.shape) == 3
    assert result.shape[2] == 3


def test_load_image_from_bytes_invalid():
    """Test loading invalid bytes as image."""
    invalid_bytes = b"This is not image data"
    
    with pytest.raises(ImageError):
        load_image_from_bytes(invalid_bytes)


def test_load_image_from_bytes_empty():
    """Test loading empty bytes."""
    with pytest.raises(ImageError):
        load_image_from_bytes(b"")


def test_validate_image_file_valid():
    """Test validating a valid image file."""
    image_path = create_test_image()
    
    try:
        # Should not raise exception
        validate_image_file(image_path)
    finally:
        os.unlink(image_path)


def test_validate_image_file_nonexistent():
    """Test validating non-existent file."""
    with pytest.raises(ImageError, match="Image file not found"):
        validate_image_file("nonexistent.jpg")


def test_validate_image_file_invalid_extension():
    """Test validating file with invalid extension."""
    with tempfile.NamedTemporaryFile(suffix='.txt', delete=False) as temp_file:
        temp_file.write(b"test")
        temp_path = temp_file.name
    
    try:
        with pytest.raises(ImageError, match="Invalid image file extension"):
            validate_image_file(temp_path)
    finally:
        os.unlink(temp_path)


def test_validate_image_file_directory():
    """Test validating directory instead of file."""
    with tempfile.TemporaryDirectory() as temp_dir:
        with pytest.raises(ImageError, match="Path is not a file"):
            validate_image_file(temp_dir)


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
        assert 'format' in info
        
    finally:
        os.unlink(image_path)


def test_get_image_info_different_formats():
    """Test getting info for different image formats."""
    formats = ['JPEG', 'PNG']
    
    for fmt in formats:
        image_path = create_test_image(format=fmt)
        
        try:
            info = get_image_info(image_path)
            assert info['format'].upper() == fmt
            assert info['width'] == 100
            assert info['height'] == 100
            
        finally:
            os.unlink(image_path)


def test_get_image_info_invalid_file():
    """Test getting info for invalid file."""
    with pytest.raises(ImageError):
        get_image_info("nonexistent.jpg")


def test_resize_image_if_needed_no_resize():
    """Test resize function when no resize is needed."""
    image_path = create_test_image(800, 600)
    
    try:
        original_image = load_image(image_path)
        resized_image = resize_image_if_needed(original_image, max_dimension=1000)
        
        # Should be the same since 800x600 < 1000
        assert resized_image.shape == original_image.shape
        
    finally:
        os.unlink(image_path)


def test_resize_image_if_needed_with_resize():
    """Test resize function when resize is needed."""
    image_path = create_test_image(1500, 1000)
    
    try:
        original_image = load_image(image_path)
        resized_image = resize_image_if_needed(original_image, max_dimension=800)
        
        # Should be resized
        assert max(resized_image.shape[:2]) <= 800
        assert resized_image.shape[2] == 3  # Channels preserved
        
    finally:
        os.unlink(image_path)


def test_resize_image_if_needed_square_image():
    """Test resize function with square image."""
    image_path = create_test_image(1000, 1000)
    
    try:
        original_image = load_image(image_path)
        resized_image = resize_image_if_needed(original_image, max_dimension=500)
        
        # Should maintain aspect ratio
        assert resized_image.shape[0] == resized_image.shape[1]  # Still square
        assert resized_image.shape[0] <= 500
        
    finally:
        os.unlink(image_path)


def test_resize_image_if_needed_very_small():
    """Test resize function with very small image."""
    image_path = create_test_image(50, 30)
    
    try:
        original_image = load_image(image_path)
        resized_image = resize_image_if_needed(original_image, max_dimension=1000)
        
        # Should not be upscaled
        assert resized_image.shape == original_image.shape
        
    finally:
        os.unlink(image_path)


def test_resize_image_if_needed_invalid_input():
    """Test resize function with invalid input."""
    # Test with None
    result = resize_image_if_needed(None, max_dimension=800)
    assert result is None
    
    # Test with empty array
    empty_array = np.array([])
    result = resize_image_if_needed(empty_array, max_dimension=800)
    assert result is not None  # Should handle gracefully


def test_image_processing_chain():
    """Test complete image processing chain."""
    image_path = create_test_image(1200, 800)
    
    try:
        # Load image
        image = load_image(image_path)
        assert isinstance(image, np.ndarray)
        
        # Get info
        info = get_image_info(image_path)
        assert info['width'] == 1200
        assert info['height'] == 800
        
        # Resize if needed
        resized = resize_image_if_needed(image, max_dimension=600)
        assert max(resized.shape[:2]) <= 600
        
        # Validate
        validate_image_file(image_path)  # Should not raise
        
    finally:
        os.unlink(image_path)


def test_image_processing_with_different_channels():
    """Test image processing with different channel counts."""
    # Create grayscale image
    image = Image.new('L', (100, 100), color=128)  # Grayscale
    
    with tempfile.NamedTemporaryFile(suffix='.png', delete=False) as temp_file:
        image.save(temp_file.name)
        temp_path = temp_file.name
    
    try:
        loaded = load_image(temp_path)
        # OpenCV should convert grayscale to BGR (3 channels)
        assert loaded.shape[2] == 3
        
        info = get_image_info(temp_path)
        assert info['width'] == 100
        assert info['height'] == 100
        
    finally:
        os.unlink(temp_path)


def test_error_handling_consistency():
    """Test that all functions handle errors consistently."""
    invalid_path = "definitely_not_an_image.xyz"
    
    # All functions should raise ImageError for invalid files
    with pytest.raises(ImageError):
        load_image(invalid_path)
    
    with pytest.raises(ImageError):
        validate_image_file(invalid_path)
    
    with pytest.raises(ImageError):
        get_image_info(invalid_path)
