"""
Test Moondream Poster Detection and Cropping

Purpose:
    Test Moondream's /detect API to find posters in images and crop them.
    Saves both the original with bounding boxes drawn and the cropped posters
    for visual verification.

Usage:
    poetry run python scripts/test_poster_detection.py [IMAGE_PATH]
    
    # Test single image
    poetry run python scripts/test_poster_detection.py images/6ED769E0-13AC-4886-A597-6F79995BD05E.JPG
    
    # Or use default test image
    poetry run python scripts/test_poster_detection.py
"""

import argparse
import base64
import json
import logging
import os
import sys
from pathlib import Path

import requests
from dotenv import load_dotenv
from PIL import Image, ImageDraw, ImageFont

# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class MoondreamPosterDetector:
    """
    Moondream poster detector using /detect API.
    """
    
    def __init__(self, api_key: str):
        """
        Initialize detector.
        
        @param api_key: Moondream API key
        """
        self.api_key = api_key
        self.api_url = "https://api.moondream.ai/v1/detect"
    
    def detect_posters(self, image_path: str):
        """
        Detect posters in an image using Moondream.
        
        @param image_path: Path to image file
        @return: Detection result with bounding boxes
        """
        logger.info(f"🔍 Detecting posters in: {Path(image_path).name}")
        
        # Read and encode image
        with open(image_path, 'rb') as f:
            image_data = f.read()
        image_b64 = base64.b64encode(image_data).decode('utf-8')
        
        # Prepare API request (must use data URI format)
        headers = {
            "X-Moondream-Auth": self.api_key,
            "Content-Type": "application/json"
        }
        
        payload = {
            "image_url": f"data:image/jpeg;base64,{image_b64}",  # Data URI format
            "object": "poster"  # Detect posters
        }
        
        # Make API call
        try:
            response = requests.post(
                self.api_url,
                headers=headers,
                json=payload,
                timeout=30.0
            )
            response.raise_for_status()
            
            result = response.json()
            
            num_posters = len(result.get("objects", []))
            logger.info(f"✅ Found {num_posters} poster(s)")
            
            return result
            
        except Exception as e:
            logger.error(f"❌ Detection failed: {e}")
            raise


def draw_bounding_boxes(image_path: str, detections: dict, output_path: str):
    """
    Draw bounding boxes on image and save.
    
    @param image_path: Path to original image
    @param detections: Detection results from Moondream
    @param output_path: Path to save annotated image
    """
    image = Image.open(image_path)
    draw = ImageDraw.Draw(image)
    
    # Try to use a nice font, fall back to default
    try:
        font = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 40)
    except (OSError, IOError):
        font = ImageFont.load_default()
    
    objects = detections.get("objects", [])
    
    for i, obj in enumerate(objects, 1):
        # Convert normalized coordinates to pixels
        x_min = int(obj["x_min"] * image.width)
        y_min = int(obj["y_min"] * image.height)
        x_max = int(obj["x_max"] * image.width)
        y_max = int(obj["y_max"] * image.height)
        
        # Draw rectangle
        draw.rectangle(
            [(x_min, y_min), (x_max, y_max)],
            outline="red",
            width=5
        )
        
        # Draw label
        label = f"Poster {i}"
        draw.text(
            (x_min + 10, y_min + 10),
            label,
            fill="red",
            font=font
        )
        
        logger.info(
            f"  Poster {i}: "
            f"x={x_min}-{x_max} ({x_max-x_min}px), "
            f"y={y_min}-{y_max} ({y_max-y_min}px)"
        )
    
    # Save annotated image
    image.save(output_path)
    logger.info(f"💾 Saved annotated image: {output_path}")


def crop_posters(image_path: str, detections: dict, output_dir: str, padding_percent: float = 0.02):
    """
    Crop detected posters and save individually with padding.
    
    @param image_path: Path to original image
    @param detections: Detection results from Moondream
    @param output_dir: Directory to save cropped posters
    @param padding_percent: Percentage of padding to add on all sides (default: 2% = 0.02)
    """
    image = Image.open(image_path)
    objects = detections.get("objects", [])
    
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    
    original_filename = Path(image_path).stem
    
    cropped_paths = []
    
    for i, obj in enumerate(objects, 1):
        # Convert normalized coordinates to pixels
        x_min = int(obj["x_min"] * image.width)
        y_min = int(obj["y_min"] * image.height)
        x_max = int(obj["x_max"] * image.width)
        y_max = int(obj["y_max"] * image.height)
        
        # Calculate padding in pixels
        width = x_max - x_min
        height = y_max - y_min
        padding_x = int(width * padding_percent)
        padding_y = int(height * padding_percent)
        
        # Apply padding (crop inward)
        x_min_padded = max(0, x_min + padding_x)
        y_min_padded = max(0, y_min + padding_y)
        x_max_padded = min(image.width, x_max - padding_x)
        y_max_padded = min(image.height, y_max - padding_y)
        
        logger.info(
            f"  Padding applied: {padding_percent*100:.1f}% "
            f"({padding_x}px horizontal, {padding_y}px vertical)"
        )
        
        # Crop poster with padding
        cropped = image.crop((x_min_padded, y_min_padded, x_max_padded, y_max_padded))
        
        # Save cropped poster
        crop_filename = f"{original_filename}_poster_{i}_crop.jpg"
        crop_path = output_dir / crop_filename
        cropped.save(crop_path, quality=95)
        
        cropped_paths.append(str(crop_path))
        
        logger.info(f"✂️  Cropped poster {i}: {crop_path}")
        logger.info(f"   Size: {cropped.width}x{cropped.height}px")
    
    return cropped_paths


def main():
    """Main test function."""
    
    parser = argparse.ArgumentParser(
        description="Test Moondream poster detection and cropping"
    )
    parser.add_argument(
        'image_path',
        nargs='?',
        default='images/6ED769E0-13AC-4886-A597-6F79995BD05E.JPG',
        help='Path to image (default: problematic image with multiple posters)'
    )
    parser.add_argument(
        '--output-dir',
        default='outputs/poster_crops',
        help='Output directory for cropped posters'
    )
    parser.add_argument(
        '--padding',
        type=float,
        default=0.03,
        help='Padding percentage to crop inward (default: 0.03 = 3%%)'
    )
    
    args = parser.parse_args()
    
    # Check API key
    api_key = os.getenv('MOONDREAM_API_KEY')
    if not api_key:
        logger.error("❌ MOONDREAM_API_KEY not found in .env")
        sys.exit(1)
    
    # Check image exists
    if not Path(args.image_path).exists():
        logger.error(f"❌ Image not found: {args.image_path}")
        sys.exit(1)
    
    print("\n" + "="*70)
    print("MOONDREAM POSTER DETECTION TEST")
    print("="*70)
    print(f"\nImage: {args.image_path}\n")
    
    # Initialize detector
    detector = MoondreamPosterDetector(api_key)
    
    # Detect posters
    detections = detector.detect_posters(args.image_path)
    
    # Save detection results
    detection_json_path = Path(args.output_dir) / f"{Path(args.image_path).stem}_detections.json"
    detection_json_path.parent.mkdir(parents=True, exist_ok=True)
    with open(detection_json_path, 'w') as f:
        json.dump(detections, f, indent=2)
    logger.info(f"💾 Saved detection JSON: {detection_json_path}")
    
    num_posters = len(detections.get("objects", []))
    
    if num_posters == 0:
        print("\n" + "="*70)
        print("❌ NO POSTERS DETECTED")
        print("="*70)
        print("\nThe image may not contain any posters, or they may be")
        print("too small/unclear for detection.")
        print("="*70 + "\n")
        return
    
    # Draw bounding boxes
    print("\n" + "-"*70)
    print("DRAWING BOUNDING BOXES")
    print("-"*70 + "\n")
    
    annotated_path = Path(args.output_dir) / f"{Path(args.image_path).stem}_annotated.jpg"
    draw_bounding_boxes(args.image_path, detections, str(annotated_path))
    
    # Crop posters
    print("\n" + "-"*70)
    print(f"CROPPING POSTERS (with {args.padding*100:.1f}% padding)")
    print("-"*70 + "\n")
    
    cropped_paths = crop_posters(args.image_path, detections, args.output_dir, args.padding)
    
    # Summary
    print("\n" + "="*70)
    print("SUMMARY")
    print("="*70)
    print(f"\nOriginal image:  {args.image_path}")
    print(f"Posters found:   {num_posters}")
    print("\nGenerated files:")
    print(f"  1. Annotated:  {annotated_path}")
    for i, path in enumerate(cropped_paths, 2):
        print(f"  {i}. Cropped:   {path}")
    print(f"  {len(cropped_paths)+2}. JSON:      {detection_json_path}")
    print("\n" + "="*70)
    print("NEXT STEPS")
    print("="*70)
    print("\n1. Open the annotated image to see bounding boxes")
    print("2. Open the cropped images to verify they contain only the poster")
    print("3. If cropping looks good, we can integrate into the pipeline")
    print("\nTo view images:")
    print(f"  open {annotated_path}")
    for path in cropped_paths:
        print(f"  open {path}")
    print("="*70 + "\n")


if __name__ == "__main__":
    main()

