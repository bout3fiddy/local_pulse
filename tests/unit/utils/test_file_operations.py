"""
Functional tests for file operations utilities.

Tests file system operations and utilities.

@author: Local Pulse Team
@version: 3.0.0
"""

import pytest
import os
import tempfile
from pathlib import Path

from local_pulse.utils.file_operations import (
    is_image_file,
    find_images_in_directory,
    ensure_directory_exists,
    format_file_size
)


def test_is_image_file_valid_extensions():
    """Test image file detection with valid extensions."""
    valid_files = [
        "test.jpg", "test.jpeg", "test.png", "test.gif",
        "test.bmp", "test.tiff", "test.webp",
        "TEST.JPG", "Test.PNG"  # Case variations
    ]
    
    for filename in valid_files:
        assert is_image_file(filename), f"Should detect {filename} as image file"


def test_is_image_file_invalid_extensions():
    """Test image file detection with invalid extensions."""
    invalid_files = [
        "test.txt", "test.pdf", "test.doc", "test.mp4",
        "test.zip", "test.exe", "test", "test."
    ]
    
    for filename in invalid_files:
        assert not is_image_file(filename), f"Should not detect {filename} as image file"


def test_is_image_file_path_objects():
    """Test image file detection with Path objects."""
    assert is_image_file(Path("test.jpg"))
    assert not is_image_file(Path("test.txt"))


def test_is_image_file_edge_cases():
    """Test image file detection edge cases."""
    # Empty string
    assert not is_image_file("")
    
    # None
    assert not is_image_file(None)
    
    # Multiple extensions
    assert is_image_file("test.backup.jpg")
    assert not is_image_file("test.jpg.backup")


def test_find_images_in_directory_with_images():
    """Test finding images in directory with actual image files."""
    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)
        
        # Create test files
        image_files = ["test1.jpg", "test2.png", "test3.gif"]
        non_image_files = ["test.txt", "test.pdf"]
        
        for filename in image_files + non_image_files:
            (temp_path / filename).touch()
        
        # Find images (non-recursive)
        result = find_images_in_directory(temp_path, recursive=False)
        
        assert len(result) == 3
        assert all(Path(path).name in image_files for path in result)
        assert all(is_image_file(path) for path in result)


def test_find_images_in_directory_recursive():
    """Test finding images recursively."""
    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)
        
        # Create subdirectory with images
        sub_dir = temp_path / "subdir"
        sub_dir.mkdir()
        
        # Create images in both directories
        (temp_path / "root.jpg").touch()
        (sub_dir / "sub.png").touch()
        
        # Find images recursively
        result = find_images_in_directory(temp_path, recursive=True)
        
        assert len(result) == 2
        assert any("root.jpg" in path for path in result)
        assert any("sub.png" in path for path in result)


def test_find_images_in_directory_no_images():
    """Test finding images in directory with no images."""
    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)
        
        # Create only non-image files
        (temp_path / "test.txt").touch()
        (temp_path / "test.pdf").touch()
        
        result = find_images_in_directory(temp_path)
        assert len(result) == 0


def test_find_images_in_directory_empty():
    """Test finding images in empty directory."""
    with tempfile.TemporaryDirectory() as temp_dir:
        result = find_images_in_directory(temp_dir)
        assert len(result) == 0


def test_find_images_in_directory_nonexistent():
    """Test finding images in non-existent directory."""
    result = find_images_in_directory("nonexistent_directory")
    assert len(result) == 0


def test_find_images_in_directory_file_instead():
    """Test finding images when path is a file."""
    image_path = create_test_image()
    
    try:
        # Should handle gracefully when given a file instead of directory
        result = find_images_in_directory(image_path)
        assert len(result) == 0  # Should return empty list
    finally:
        os.unlink(image_path)


def test_ensure_directory_exists_new_directory():
    """Test creating new directory."""
    with tempfile.TemporaryDirectory() as temp_dir:
        new_dir = Path(temp_dir) / "new_directory"
        
        # Directory shouldn't exist yet
        assert not new_dir.exists()
        
        # Create it
        ensure_directory_exists(new_dir)
        
        # Should now exist
        assert new_dir.exists()
        assert new_dir.is_dir()


def test_ensure_directory_exists_existing_directory():
    """Test ensuring existing directory exists."""
    with tempfile.TemporaryDirectory() as temp_dir:
        # Directory already exists
        ensure_directory_exists(temp_dir)
        
        # Should still exist and not cause errors
        assert Path(temp_dir).exists()


def test_ensure_directory_exists_nested_directories():
    """Test creating nested directories."""
    with tempfile.TemporaryDirectory() as temp_dir:
        nested_dir = Path(temp_dir) / "level1" / "level2" / "level3"
        
        ensure_directory_exists(nested_dir)
        
        assert nested_dir.exists()
        assert nested_dir.is_dir()


def test_ensure_directory_exists_with_string():
    """Test ensure directory with string path."""
    with tempfile.TemporaryDirectory() as temp_dir:
        new_dir_str = os.path.join(temp_dir, "string_dir")
        
        ensure_directory_exists(new_dir_str)
        
        assert Path(new_dir_str).exists()


def test_format_file_size_bytes():
    """Test file size formatting for bytes."""
    assert format_file_size(0) == "0 B"
    assert format_file_size(512) == "512 B"
    assert format_file_size(1023) == "1023 B"


def test_format_file_size_kilobytes():
    """Test file size formatting for kilobytes."""
    assert format_file_size(1024) == "1.0 KB"
    assert format_file_size(1536) == "1.5 KB"
    assert format_file_size(2048) == "2.0 KB"


def test_format_file_size_megabytes():
    """Test file size formatting for megabytes."""
    assert format_file_size(1024 * 1024) == "1.0 MB"
    assert format_file_size(1024 * 1024 * 2.5) == "2.5 MB"


def test_format_file_size_gigabytes():
    """Test file size formatting for gigabytes."""
    assert format_file_size(1024 * 1024 * 1024) == "1.0 GB"
    assert format_file_size(1024 * 1024 * 1024 * 1.5) == "1.5 GB"


def test_format_file_size_terabytes():
    """Test file size formatting for terabytes."""
    assert format_file_size(1024 * 1024 * 1024 * 1024) == "1.0 TB"


def test_format_file_size_negative():
    """Test file size formatting with negative input."""
    # Should handle gracefully
    result = format_file_size(-100)
    assert isinstance(result, str)


def test_format_file_size_zero():
    """Test file size formatting with zero."""
    assert format_file_size(0) == "0 B"


def test_format_file_size_very_large():
    """Test file size formatting with very large numbers."""
    very_large = 1024 ** 6  # Petabytes
    result = format_file_size(very_large)
    assert isinstance(result, str)
    assert "PB" in result or "TB" in result


def test_file_operations_integration():
    """Test integration of file operations."""
    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)
        
        # Create subdirectory
        sub_dir = temp_path / "images"
        ensure_directory_exists(sub_dir)
        
        # Create test image files
        image_files = ["photo1.jpg", "photo2.png", "document.pdf"]
        for filename in image_files:
            (sub_dir / filename).touch()
        
        # Find images
        found_images = find_images_in_directory(sub_dir)
        
        # Should find only image files
        assert len(found_images) == 2
        assert all(is_image_file(path) for path in found_images)
        
        # Test file size formatting on actual files
        for image_path in found_images:
            size = os.path.getsize(image_path)
            formatted_size = format_file_size(size)
            assert isinstance(formatted_size, str)
            assert any(unit in formatted_size for unit in ['B', 'KB', 'MB', 'GB'])


def test_path_handling_consistency():
    """Test that all functions handle Path objects and strings consistently."""
    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)
        
        # Test with Path object
        ensure_directory_exists(temp_path / "path_test")
        assert (temp_path / "path_test").exists()
        
        # Test with string
        ensure_directory_exists(os.path.join(temp_dir, "string_test"))
        assert (temp_path / "string_test").exists()
        
        # Create test image
        (temp_path / "test.jpg").touch()
        
        # Test image detection with both types
        assert is_image_file(temp_path / "test.jpg")
        assert is_image_file(str(temp_path / "test.jpg"))
        
        # Test directory search with both types
        result1 = find_images_in_directory(temp_path)
        result2 = find_images_in_directory(str(temp_path))
        assert len(result1) == len(result2) == 1
