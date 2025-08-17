"""
Utility functions for Local Pulse

Common utilities for image processing, file handling, and data validation.

@author: Local Pulse Team
@version: 3.0.0
"""

import os
import time
import cv2
import numpy as np
from pathlib import Path
from typing import Union, Tuple

from .logger import get_logger, timing_context


class ImageError(Exception):
    """Exception for image processing errors."""
    pass


def load_image(image_path: Union[str, Path]) -> np.ndarray:
    """
    Load and validate an image file.
    
    @param image_path: Path to the image file
    @return: Loaded image as numpy array (BGR format)
    @raise ImageError: If image cannot be loaded
    """
    logger = get_logger()
    image_path = str(image_path)  # Convert Path to string if needed
    
    with timing_context("Image Loading", log_result=False):
        logger.debug(f"📸 Loading image: {image_path}")
        
        if not os.path.exists(image_path):
            raise ImageError(f"Image file not found: {image_path}")
        
        # Check file size
        file_size = os.path.getsize(image_path)
        if file_size == 0:
            raise ImageError(f"Image file is empty: {image_path}")
        
        # Load image
        image = cv2.imread(image_path)
        if image is None:
            raise ImageError(f"Could not read image file: {image_path}")
        
        # Validate image dimensions
        if len(image.shape) not in [2, 3]:
            raise ImageError(f"Invalid image format: {image.shape}")
        
        height, width = image.shape[:2]
        if width == 0 or height == 0:
            raise ImageError(f"Invalid image dimensions: {width}x{height}")
        
        logger.debug(f"✅ Image loaded successfully: {width}x{height}, {file_size} bytes")
        return image


def load_image_from_bytes(image_bytes: bytes) -> np.ndarray:
    """
    Load and validate an image from bytes.
    
    @param image_bytes: Raw image bytes
    @return: Loaded image as numpy array (BGR format)
    @raise ImageError: If image cannot be decoded
    """
    logger = get_logger()
    
    with timing_context("Image Loading from Bytes", log_result=False):
        logger.debug(f"📸 Loading image from {len(image_bytes)} bytes")
        
        try:
            # Convert bytes to numpy array
            nparr = np.frombuffer(image_bytes, np.uint8)
            
            # Decode image
            image = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
            if image is None:
                raise ImageError("Could not decode image from bytes")
            
            # Validate image dimensions
            height, width = image.shape[:2]
            if width == 0 or height == 0:
                raise ImageError(f"Invalid image dimensions: {width}x{height}")
            
            logger.debug(f"✅ Image loaded from bytes: {width}x{height}")
            return image
            
        except Exception as e:
            raise ImageError(f"Could not load image from bytes: {e}")


def validate_image_file(image_path: Union[str, Path]) -> bool:
    """
    Validate that a file is a readable image.
    
    @param image_path: Path to the image file
    @return: True if valid image file, False otherwise
    """
    try:
        load_image(image_path)
        return True
    except ImageError:
        return False


def get_image_info(image_path: Union[str, Path]) -> dict:
    """
    Get information about an image file.
    
    @param image_path: Path to the image file
    @return: Dictionary with image information
    @raise ImageError: If image cannot be processed
    """
    image_path = str(image_path)
    
    if not os.path.exists(image_path):
        raise ImageError(f"Image file not found: {image_path}")
    
    # Get file info
    file_size = os.path.getsize(image_path)
    file_ext = Path(image_path).suffix.lower()
    
    # Load image to get dimensions
    image = load_image(image_path)
    height, width = image.shape[:2]
    channels = image.shape[2] if len(image.shape) == 3 else 1
    
    return {
        "path": image_path,
        "filename": os.path.basename(image_path),
        "file_size_bytes": file_size,
        "file_extension": file_ext,
        "width": width,
        "height": height,
        "channels": channels,
        "aspect_ratio": round(width / height, 3),
        "megapixels": round((width * height) / 1_000_000, 2)
    }


def is_image_file(file_path: Union[str, Path]) -> bool:
    """
    Check if a file is likely an image based on extension.
    
    @param file_path: Path to the file
    @return: True if file extension suggests it's an image
    """
    image_extensions = {'.jpg', '.jpeg', '.png', '.gif', '.bmp', '.tiff', '.tif', '.webp'}
    return Path(file_path).suffix.lower() in image_extensions


def find_images_in_directory(directory: Union[str, Path], recursive: bool = False) -> list:
    """
    Find all image files in a directory.
    
    @param directory: Path to directory to search
    @param recursive: Whether to search subdirectories
    @return: List of image file paths
    """
    directory = Path(directory)
    
    if not directory.exists():
        return []
    
    if not directory.is_dir():
        return []
    
    images = []
    
    # Search pattern
    pattern = "**/*" if recursive else "*"
    
    for file_path in directory.glob(pattern):
        if file_path.is_file() and is_image_file(file_path):
            # Validate it's actually a readable image
            if validate_image_file(file_path):
                images.append(str(file_path))
    
    return sorted(images)


def resize_image_if_needed(image: np.ndarray, max_size: int = 2048) -> np.ndarray:
    """
    Resize image if it's larger than max_size while preserving aspect ratio.
    
    @param image: Input image array
    @param max_size: Maximum width or height in pixels
    @return: Resized image array
    """
    height, width = image.shape[:2]
    
    # Check if resizing is needed
    if max(width, height) <= max_size:
        return image
    
    # Calculate new dimensions
    if width > height:
        new_width = max_size
        new_height = int(height * max_size / width)
    else:
        new_height = max_size
        new_width = int(width * max_size / height)
    
    # Resize image
    resized = cv2.resize(image, (new_width, new_height), interpolation=cv2.INTER_AREA)
    
    logger = get_logger()
    logger.debug(f"🔄 Image resized: {width}x{height} -> {new_width}x{new_height}")
    
    return resized


def format_file_size(size_bytes: int) -> str:
    """
    Format file size in human-readable format.
    
    @param size_bytes: Size in bytes
    @return: Formatted string
    """
    if size_bytes == 0:
        return "0 bytes"
    elif size_bytes < 1024:
        return f"{size_bytes} bytes"
    elif size_bytes < 1024 ** 2:
        return f"{size_bytes / 1024:.1f} KB"
    elif size_bytes < 1024 ** 3:
        return f"{size_bytes / (1024 ** 2):.1f} MB"
    else:
        return f"{size_bytes / (1024 ** 3):.1f} GB"


def ensure_directory_exists(directory: Union[str, Path]) -> None:
    """
    Ensure a directory exists, create it if it doesn't.
    
    @param directory: Path to directory
    """
    Path(directory).mkdir(parents=True, exist_ok=True)


def validate_api_keys(config: dict) -> None:
    """
    Validate that required API keys are present in configuration.
    
    @param config: Configuration dictionary
    @raise ValueError: If required API keys are missing
    """
    if not config.get('openrouter_api_key'):
        raise ValueError(
            "OpenRouter API key is required. Set OPENROUTER_API_KEY environment variable "
            "or pass openrouter_api_key parameter."
        )
    
    if not config.get('replicate_api_key'):
        raise ValueError(
            "Replicate API key is required. Set REPLICATE_API_KEY environment variable "
            "or pass replicate_api_key parameter."
        )


def get_validated_config(**overrides) -> dict:
    """
    Get configuration with validation.
    
    This combines configuration retrieval with API key validation
    to ensure all required settings are present and valid.
    
    @param overrides: Configuration values to override defaults
    @return: Validated configuration dictionary
    @raise ValueError: If configuration is invalid
    """
    # Import here to avoid circular imports
    from .config import get_config
    
    config = get_config(**overrides)
    validate_api_keys(config)
    return config
