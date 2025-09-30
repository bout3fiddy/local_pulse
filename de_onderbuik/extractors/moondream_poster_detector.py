"""
Moondream Poster Detection and Cropping

Purpose:
    Detect and crop event posters from images using Moondream's /detect API.
    Handles images with multiple posters, surrounding text, and complex layouts.
    Crops to poster boundaries with configurable padding to exclude edge artifacts.

Critical Components:
    - MoondreamPosterDetector: Main detection class
    - detect_and_crop(): Detect posters and return cropped images
    - PosterCropResult: Rich result container

Navigation:
    1. Initialize with MoondreamPosterDetector(api_key)
    2. Call detect_and_crop(image_path) to get cropped poster(s)
    3. Use cropped images for classification and enrichment

Design Decisions:
    - Detects "event poster" specifically (not just "poster")
    - 3% padding on all sides to exclude edge text and artifacts
    - Saves cropped images to storage/poster_crops/ by default
    - Handles single and multiple poster scenarios
    - Comprehensive error handling and logging

Dependencies:
    - Used by: ingest_poster.py, enrichment pipeline
    - Depends on: Moondream Cloud API, PIL
    - External: Moondream /detect endpoint

Example Usage:
    from de_onderbuik.extractors.moondream_poster_detector import MoondreamPosterDetector
    
    detector = MoondreamPosterDetector(api_key=os.getenv('MOONDREAM_API_KEY'))
    result = detector.detect_and_crop("path/to/image.jpg")
    
    if result.num_posters == 1:
        # Use the cropped image for enrichment
        cropped_path = result.cropped_paths[0]
        enrich(cropped_path)

Performance Notes:
    - Detection time: ~5-7s per image (Moondream API)
    - Cropping time: ~50ms per poster
    - Memory: ~10-20MB for temporary image processing
    - Rate limit: 5000 requests/day (free tier)
"""

import base64
import hashlib
import logging
import os
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Tuple

import requests
from PIL import Image

logger = logging.getLogger(__name__)


@dataclass
class PosterCropResult:
    """
    Result container for poster detection and cropping.
    
    @param num_posters: Number of posters detected
    @type num_posters: int
    @param cropped_paths: Paths to cropped poster images
    @type cropped_paths: List[str]
    @param bounding_boxes: Original bounding box coordinates (normalized 0-1)
    @type bounding_boxes: List[dict]
    @param original_path: Path to original image
    @type original_path: str
    @param processing_time: Total detection and cropping time
    @type processing_time: float
    @param detection_successful: Whether detection succeeded
    @type detection_successful: bool
    """
    num_posters: int
    cropped_paths: List[str]
    bounding_boxes: List[dict]
    original_path: str
    processing_time: float
    detection_successful: bool


class MoondreamPosterDetectorError(Exception):
    """Base exception for poster detector errors."""
    pass


class MoondreamPosterDetector:
    """
    Moondream-based poster detector with cropping and padding.
    
    Uses Moondream's /detect API to find "event poster" objects in images,
    then crops with configurable padding to exclude edge artifacts.
    """
    
    def __init__(
        self,
        api_key: Optional[str] = None,
        api_url: str = "https://api.moondream.ai/v1/detect",
        padding_percent: float = 0.03,
        storage_dir: str = "storage/poster_crops",
        timeout: float = 30.0
    ):
        """
        Initialize Moondream poster detector.
        
        @param api_key: Moondream API key (defaults to MOONDREAM_API_KEY env var)
        @type api_key: Optional[str]
        @param api_url: Moondream detect API endpoint
        @type api_url: str
        @param padding_percent: Padding to crop inward (default: 3% = 0.03)
        @type padding_percent: float
        @param storage_dir: Directory to save cropped posters
        @type storage_dir: str
        @param timeout: Request timeout in seconds
        @type timeout: float
        @raises MoondreamPosterDetectorError: If API key not provided
        """
        self.api_key = api_key or os.getenv('MOONDREAM_API_KEY')
        
        if not self.api_key:
            raise MoondreamPosterDetectorError(
                "Moondream API key required. Set MOONDREAM_API_KEY environment variable "
                "or pass api_key parameter."
            )
        
        self.api_url = api_url
        self.padding_percent = padding_percent
        self.storage_dir = Path(storage_dir)
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        self.timeout = timeout
        
        # Statistics
        self.stats = {
            'total_detections': 0,
            'posters_found': 0,
            'total_processing_time': 0.0,
            'api_failures': 0
        }
        
        logger.info(f"✅ Moondream poster detector initialized (padding: {padding_percent*100:.1f}%)")
    
    def detect_posters(self, image_path: str) -> dict:
        """
        Detect "event poster" objects in an image using Moondream.
        
        @param image_path: Path to image file
        @type image_path: str
        @return: Detection result with bounding boxes
        @rtype: dict
        @raises MoondreamPosterDetectorError: If detection fails
        """
        logger.debug(f"🔍 Detecting event posters in: {Path(image_path).name}")
        
        # Read and encode image
        with open(image_path, 'rb') as f:
            image_data = f.read()
        image_b64 = base64.b64encode(image_data).decode('utf-8')
        
        # Prepare API request
        headers = {
            "X-Moondream-Auth": self.api_key,
            "Content-Type": "application/json"
        }
        
        payload = {
            "image_url": f"data:image/jpeg;base64,{image_b64}",
            "object": "event poster with date"  # Detect event posters with dates specifically
        }
        
        # Make API call
        try:
            response = requests.post(
                self.api_url,
                headers=headers,
                json=payload,
                timeout=self.timeout
            )
            response.raise_for_status()
            
            result = response.json()
            num_posters = len(result.get("objects", []))
            
            logger.debug(f"✅ Found {num_posters} event poster(s)")
            
            self.stats['total_detections'] += 1
            self.stats['posters_found'] += num_posters
            
            return result
            
        except requests.exceptions.RequestException as e:
            self.stats['api_failures'] += 1
            logger.error(f"❌ Moondream detection failed: {e}")
            raise MoondreamPosterDetectorError(f"Detection API failed: {e}")
    
    def crop_with_padding(
        self,
        image: Image.Image,
        bounding_box: dict,
        padding_percent: Optional[float] = None
    ) -> Image.Image:
        """
        Crop image to bounding box with padding.
        
        @param image: PIL Image to crop
        @type image: Image.Image
        @param bounding_box: Normalized bounding box (x_min, y_min, x_max, y_max)
        @type bounding_box: dict
        @param padding_percent: Override default padding (optional)
        @type padding_percent: Optional[float]
        @return: Cropped PIL Image
        @rtype: Image.Image
        """
        padding = padding_percent if padding_percent is not None else self.padding_percent
        
        # Convert normalized coordinates to pixels
        x_min = int(bounding_box["x_min"] * image.width)
        y_min = int(bounding_box["y_min"] * image.height)
        x_max = int(bounding_box["x_max"] * image.width)
        y_max = int(bounding_box["y_max"] * image.height)
        
        # Calculate padding in pixels
        width = x_max - x_min
        height = y_max - y_min
        padding_x = int(width * padding)
        padding_y = int(height * padding)
        
        # Apply padding (crop inward)
        x_min_padded = max(0, x_min + padding_x)
        y_min_padded = max(0, y_min + padding_y)
        x_max_padded = min(image.width, x_max - padding_x)
        y_max_padded = min(image.height, y_max - padding_y)
        
        logger.debug(
            f"  Cropping with {padding*100:.1f}% padding: "
            f"{padding_x}px horizontal, {padding_y}px vertical"
        )
        
        # Crop
        cropped = image.crop((x_min_padded, y_min_padded, x_max_padded, y_max_padded))
        
        return cropped
    
    def save_cropped_poster(
        self,
        cropped_image: Image.Image,
        original_path: str,
        poster_index: int = 1
    ) -> str:
        """
        Save cropped poster image to storage.
        
        @param cropped_image: Cropped PIL Image
        @type cropped_image: Image.Image
        @param original_path: Path to original image (for naming)
        @type original_path: str
        @param poster_index: Poster number if multiple detected
        @type poster_index: int
        @return: Path to saved cropped image
        @rtype: str
        """
        # Generate filename
        original_filename = Path(original_path).stem
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        
        if poster_index == 1:
            crop_filename = f"{original_filename}_{timestamp}_cropped.jpg"
        else:
            crop_filename = f"{original_filename}_{timestamp}_poster{poster_index}_cropped.jpg"
        
        crop_path = self.storage_dir / crop_filename
        
        # Save with high quality
        cropped_image.save(crop_path, quality=95, optimize=True)
        
        logger.debug(f"💾 Saved cropped poster: {crop_path} ({cropped_image.width}x{cropped_image.height}px)")
        
        return str(crop_path)
    
    def detect_and_crop(self, image_path: str) -> PosterCropResult:
        """
        Detect event posters and crop them with padding.
        
        Main entry point for poster detection and cropping pipeline.
        
        @param image_path: Path to image file
        @type image_path: str
        @return: PosterCropResult with cropped poster paths
        @rtype: PosterCropResult
        @raises FileNotFoundError: If image doesn't exist
        @raises MoondreamPosterDetectorError: If detection/cropping fails
        """
        start_time = time.time()
        
        # Validate image exists
        if not Path(image_path).exists():
            raise FileNotFoundError(f"Image not found: {image_path}")
        
        logger.info(f"🔍 Detecting and cropping posters: {Path(image_path).name}")
        
        try:
            # Step 1: Detect posters
            detections = self.detect_posters(image_path)
            objects = detections.get("objects", [])
            num_posters = len(objects)
            
            if num_posters == 0:
                logger.info("❌ No event posters detected in image")
                processing_time = time.time() - start_time
                self.stats['total_processing_time'] += processing_time
                
                return PosterCropResult(
                    num_posters=0,
                    cropped_paths=[],
                    bounding_boxes=[],
                    original_path=image_path,
                    processing_time=processing_time,
                    detection_successful=True
                )
            
            logger.info(f"✅ Found {num_posters} event poster(s)")
            
            # Step 2: Load image
            image = Image.open(image_path)
            
            # Step 3: Crop each detected poster
            cropped_paths = []
            for i, bbox in enumerate(objects, 1):
                cropped = self.crop_with_padding(image, bbox)
                crop_path = self.save_cropped_poster(cropped, image_path, i)
                cropped_paths.append(crop_path)
            
            processing_time = time.time() - start_time
            self.stats['total_processing_time'] += processing_time
            
            logger.info(
                f"✅ Cropped {num_posters} poster(s) in {processing_time:.2f}s"
            )
            
            return PosterCropResult(
                num_posters=num_posters,
                cropped_paths=cropped_paths,
                bounding_boxes=objects,
                original_path=image_path,
                processing_time=processing_time,
                detection_successful=True
            )
            
        except Exception as e:
            processing_time = time.time() - start_time
            logger.error(f"❌ Detection and cropping failed: {e}")
            
            return PosterCropResult(
                num_posters=0,
                cropped_paths=[],
                bounding_boxes=[],
                original_path=image_path,
                processing_time=processing_time,
                detection_successful=False
            )
    
    def get_statistics(self) -> dict:
        """
        Get detection statistics.
        
        @return: Dictionary with detection statistics
        @rtype: dict
        """
        stats = self.stats.copy()
        
        if stats['total_detections'] > 0:
            stats['avg_posters_per_image'] = (
                stats['posters_found'] / stats['total_detections']
            )
            stats['avg_processing_time'] = (
                stats['total_processing_time'] / stats['total_detections']
            )
            stats['success_rate'] = (
                (stats['total_detections'] - stats['api_failures']) /
                stats['total_detections']
            )
        else:
            stats['avg_posters_per_image'] = 0.0
            stats['avg_processing_time'] = 0.0
            stats['success_rate'] = 0.0
        
        return stats

