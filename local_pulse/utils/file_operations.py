"""
File System Utilities for Local Pulse

Contains utilities for file system operations and file handling.

@author: Local Pulse Team
@version: 3.0.0
"""

from pathlib import Path
from typing import Union

from .image_processing import validate_image_file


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


def ensure_directory_exists(directory: Union[str, Path]) -> None:
    """
    Ensure a directory exists, create it if it doesn't.
    
    @param directory: Path to directory
    """
    Path(directory).mkdir(parents=True, exist_ok=True)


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
