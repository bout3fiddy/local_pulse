#!/usr/bin/env python3
"""
Create Test Image for Integration Tests

This script creates a simple test image for integration testing
if no test image exists in tests/images/Posters.png.

@author: AI Assistant
@version: 1.0.0
@since: 2024-12
"""

import cv2
import numpy as np
from pathlib import Path
import argparse


def create_poster_test_image(width: int = 800, height: int = 1200) -> np.ndarray:
    """
    Create a synthetic poster test image with text and graphics.
    
    Args:
        width: Image width in pixels
        height: Image height in pixels
        
    Returns:
        Test image as numpy array
    """
    # Create base image with gradient background
    image = np.zeros((height, width, 3), dtype=np.uint8)
    
    # Create gradient background
    for y in range(height):
        gradient_value = int(50 + (y / height) * 100)
        image[y, :] = [gradient_value, gradient_value//2, gradient_value//3]
    
    # Add some colored rectangles to simulate poster elements
    cv2.rectangle(image, (50, 50), (width-50, 200), (200, 100, 50), -1)  # Header
    cv2.rectangle(image, (100, 250), (width-100, 400), (50, 150, 200), 2)  # Main content area
    cv2.rectangle(image, (150, 450), (width-150, 600), (100, 200, 100), -1)  # Artist section
    cv2.rectangle(image, (75, height-200), (width-75, height-50), (180, 180, 50), -1)  # Footer
    
    # Add text (simulating poster text)
    font = cv2.FONT_HERSHEY_SIMPLEX
    
    # Title
    cv2.putText(image, 'MUSIC FESTIVAL 2025', (80, 130), font, 2.0, (255, 255, 255), 3)
    
    # Subtitle  
    cv2.putText(image, 'Live Concert Event', (120, 170), font, 1.2, (200, 200, 200), 2)
    
    # Artist names
    cv2.putText(image, 'THE AMAZING BAND', (180, 320), font, 1.5, (255, 255, 255), 2)
    cv2.putText(image, 'SPECIAL GUEST ARTIST', (170, 360), font, 1.0, (200, 200, 200), 2)
    
    # Venue and date info
    cv2.putText(image, 'Main Stage Arena', (180, 520), font, 1.3, (255, 255, 255), 2)
    cv2.putText(image, 'DECEMBER 31, 2025', (190, 560), font, 1.1, (200, 255, 200), 2)
    cv2.putText(image, '8:00 PM - DOORS OPEN', (180, 590), font, 0.9, (180, 255, 180), 2)
    
    # Footer info
    cv2.putText(image, 'Tickets: $45 - Available at venue', (100, height-140), font, 0.8, (0, 0, 0), 2)
    cv2.putText(image, 'www.musicfestival2025.com', (150, height-110), font, 0.7, (0, 0, 0), 2)
    cv2.putText(image, 'Contact: info@festival.com', (170, height-80), font, 0.7, (0, 0, 0), 2)
    
    # Add some decorative elements
    # Circles
    cv2.circle(image, (width-100, 100), 30, (255, 200, 100), -1)
    cv2.circle(image, (100, height-100), 25, (100, 255, 200), -1)
    
    # Lines
    cv2.line(image, (50, 220), (width-50, 220), (255, 255, 255), 2)
    cv2.line(image, (50, 430), (width-50, 430), (255, 255, 255), 2)
    
    return image


def main():
    """Create test image if it doesn't exist."""
    parser = argparse.ArgumentParser(description="Create test image for integration tests")
    parser.add_argument('--force', action='store_true', help='Overwrite existing test image')
    parser.add_argument('--width', type=int, default=800, help='Image width (default: 800)')
    parser.add_argument('--height', type=int, default=1200, help='Image height (default: 1200)')
    
    args = parser.parse_args()
    
    # Create images directory if it doesn't exist
    images_dir = Path("tests/images")
    images_dir.mkdir(parents=True, exist_ok=True)
    
    test_image_path = images_dir / "Posters.png"
    
    # Check if image already exists
    if test_image_path.exists() and not args.force:
        print(f"✅ Test image already exists: {test_image_path}")
        print("   Use --force to overwrite")
        return
    
    print(f"🎨 Creating test image: {test_image_path}")
    print(f"   Dimensions: {args.width} x {args.height}")
    
    # Create test image
    test_image = create_poster_test_image(args.width, args.height)
    
    # Save image
    success = cv2.imwrite(str(test_image_path), test_image)
    
    if success:
        print(f"✅ Test image created successfully!")
        print(f"   File size: {test_image_path.stat().st_size} bytes")
        print(f"   Shape: {test_image.shape}")
        
        # Create a preview
        preview_path = images_dir / "preview.png"
        preview = cv2.resize(test_image, (400, 600))
        cv2.imwrite(str(preview_path), preview)
        print(f"   Preview created: {preview_path}")
        
    else:
        print(f"❌ Failed to create test image")
        return
    
    print("\nTest image contains:")
    print("  - Event title: 'MUSIC FESTIVAL 2025'")
    print("  - Artists: 'THE AMAZING BAND', 'SPECIAL GUEST ARTIST'")
    print("  - Venue: 'Main Stage Arena'")
    print("  - Date: 'DECEMBER 31, 2025'")
    print("  - Time: '8:00 PM - DOORS OPEN'")
    print("  - Price: '$45'")
    print("  - Website: 'www.musicfestival2025.com'")
    print("  - Email: 'info@festival.com'")
    print("\nThis image is suitable for testing event data extraction.")


if __name__ == "__main__":
    main()
