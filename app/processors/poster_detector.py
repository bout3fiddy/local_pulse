"""
Poster Detection Module - Hugging Face YOLO Integration

This module handles the detection and segmentation of individual posters within images
using specialized YOLO models via Hugging Face Inference API for optimal performance:

- 100x cheaper than GPT-4V for object detection tasks
- 10x faster inference times compared to general-purpose LLMs
- Specialized architecture designed specifically for object detection
- Direct API integration with Hugging Face's optimized inference endpoints

Key Features:
- YOLO-based poster detection with configurable confidence thresholds
- Automatic bounding box extraction and validation
- Fallback mechanisms for robust processing

"""

import cv2
import numpy as np
import json
from typing import List, Optional, Dict, Any
import logging
import os
from datetime import datetime
from pathlib import Path

from ..core.ai_interfaces import ObjectDetectionProvider, encode_image_to_base64
from ..core.config import get_settings
import base64

logger = logging.getLogger(__name__)


class PosterDetector:
    """
    Handles poster detection and segmentation using AI-powered object detection.
    
    This class provides functionality to:
    1. Detect individual posters within complex images using AI providers
    2. Extract bounding boxes for each detected poster
    3. Crop and return individual poster images
    4. Handle fallback scenarios when no posters are detected
    """
    
    def __init__(self, object_detector_provider: ObjectDetectionProvider, confidence_threshold: float = 0.5, min_poster_size: int = 50):
        """
        Initialize the poster detector with a specific object detection provider.
        
        This detector uses YOLO models via Hugging Face for optimal performance:
        - 100x cheaper than GPT-4V for object detection
        - 10x faster inference times
        - Specialized for poster/object detection tasks
        
        Args:
            object_detector_provider: Pre-configured object detection provider (e.g., HuggingFaceObjectDetector)
            confidence_threshold: Minimum confidence score for detections (default: 0.5)
            min_poster_size: Minimum poster size in pixels (width or height)
        """
        self.detector = object_detector_provider
        self.confidence_threshold = confidence_threshold
        self.min_poster_size = min_poster_size
        self.debug_poster_paths = []  # Store debug poster paths
        
        logger.info(f"PosterDetector initialized with {object_detector_provider.__class__.__name__}")
        logger.info(f"Detection parameters: confidence_threshold={confidence_threshold}, min_size={min_poster_size}")
        
    async def detect_posters(self, image_path: Optional[str] = None, image_bytes: Optional[bytes] = None, user_id: Optional[str] = None) -> List[np.ndarray]:
        """
        Detect and segment individual posters from an image.
        
        Args:
            image_path: Path to the input image file (optional if image_bytes provided)
            image_bytes: Raw image bytes (optional if image_path provided)
            user_id: Optional user identifier for cost tracking
            
        Returns:
            List of cropped poster images as numpy arrays
            
        Raises:
            ValueError: If image cannot be read or neither input is provided
            Exception: If YOLO prediction fails
        """
        try:
            # Validate input parameters
            if not image_path and not image_bytes:
                raise ValueError("Either image_path or image_bytes must be provided")
            
            # Read and validate image
            if image_bytes:
                image = self._load_image_from_bytes(image_bytes)
            else:
                image = self._load_image(image_path)
            
            # Convert image to base64 for AI API
            image_base64 = self._image_to_base64(image)
            
            # Perform AI-powered object detection
            detections = await self._perform_ai_detection(image_base64, user_id)
            
            # Determine source filename for debug output
            source_filename = Path(image_path).stem if image_path else "upload"
            
            # Extract poster crops from detections
            poster_images = self._extract_poster_crops(image, detections, source_filename)
            
            if not poster_images:
                logger.warning("No posters detected, using full image as fallback")
                return [image]
            
            logger.info(f"Successfully detected {len(poster_images)} poster(s)")
            return poster_images
            
        except Exception as e:
            logger.error(f"Error in poster detection: {e}")
            # Fallback: return the entire image as a single poster
            try:
                if image_bytes:
                    fallback_image = self._load_image_from_bytes(image_bytes)
                else:
                    fallback_image = self._load_image(image_path)
                return [fallback_image] if fallback_image is not None else []
            except:
                return []
    
    def _load_image(self, image_path: str) -> np.ndarray:
        """
        Load and validate an image file.
        
        Args:
            image_path: Path to the image file
            
        Returns:
            Loaded image as numpy array
            
        Raises:
            ValueError: If image cannot be read
        """
        image = cv2.imread(image_path)
        if image is None:
            raise ValueError(f"Could not read image file: {image_path}")
        return image
    
    def _load_image_from_bytes(self, image_bytes: bytes) -> np.ndarray:
        """
        Load and validate an image from bytes.
        
        Args:
            image_bytes: Raw image bytes
            
        Returns:
            Loaded image as numpy array
            
        Raises:
            ValueError: If image cannot be decoded
        """
        try:
            # Convert bytes to numpy array
            nparr = np.frombuffer(image_bytes, np.uint8)
            # Decode image
            image = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
            if image is None:
                raise ValueError("Could not decode image from bytes")
            return image
        except Exception as e:
            raise ValueError(f"Could not load image from bytes: {e}")
    
    def _image_to_base64(self, image: np.ndarray) -> str:
        """
        Convert numpy array image to base64 string.
        
        Args:
            image: Input image as numpy array
            
        Returns:
            Base64 encoded image string
        """
        _, buffer = cv2.imencode('.jpg', image)
        return base64.b64encode(buffer).decode('utf-8')
    
    async def _perform_ai_detection(self, image_base64: str, user_id: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        Perform AI-powered object detection using abstracted provider.
        
        Args:
            image_base64: Base64 encoded image
            user_id: Optional user identifier for cost tracking
            
        Returns:
            List of detection results in standardized format
            
        Raises:
            Exception: If AI detection fails
        """
        # Call AI provider for object detection
        response = await self.detector.detect_objects(
            image_data=image_base64,
            confidence_threshold=self.confidence_threshold,
            max_detections=10
        )
        
        if not response.success:
            raise Exception(f"AI object detection failed: {response.error_message}")
        
        # Parse JSON response
        try:
            detection_data = json.loads(response.content)
            return detection_data.get('detections', [])
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse detection response: {e}")
            return []
    
    def _extract_poster_crops(self, image: np.ndarray, detections: List[Dict[str, Any]], source_filename: str) -> List[np.ndarray]:
        """
        Extract cropped poster images from detection results.
        
        Args:
            image: Original image as numpy array
            detections: List of YOLO detection results
            source_filename: Source filename for debug output
            
        Returns:
            List of cropped poster images
        """
        poster_images = []
        self.debug_poster_paths = []  # Reset debug paths
        
        poster_index = 1
        for detection in detections:
            if self._is_valid_detection(detection):
                crop = self._extract_single_crop(image, detection)
                if crop is not None:
                    poster_images.append(crop)
                    
                    # Save debug poster if enabled
                    debug_path = self._save_debug_poster(crop, poster_index, source_filename)
                    if debug_path:
                        self.debug_poster_paths.append(debug_path)
                    
                    poster_index += 1
        
        return poster_images
    
    def _is_valid_detection(self, detection: Dict[str, Any]) -> bool:
        """
        Check if a detection is valid based on confidence and class.
        Accept COCO classes that commonly represent posters: book, sign, tv.
        DETR models detect posters as "book" objects, so we accept relevant COCO classes.
        
        Args:
            detection: Single detection result
            
        Returns:
            True if detection is valid, False otherwise
        """
        # Get class name and confidence (Grounding DINO uses 'label' field)
        class_name = detection.get('label', detection.get('class', detection.get('class_name', ''))).lower()
        confidence = detection.get('confidence', 0.0)
        
        # Accept classes that could represent posters/pages (Grounding DINO uses 'page')
        VALID_POSTER_CLASSES = ['page', 'poster', 'book', 'sign', 'tv']
        if class_name not in VALID_POSTER_CLASSES:
            logger.debug(f"Filtering out non-poster detection: {class_name}")
            return False
        
        # Must meet confidence threshold
        if confidence < self.confidence_threshold:
            logger.debug(f"Filtering out low-confidence detection: {confidence}")
            return False
        
        logger.debug(f"Valid poster detection: class={class_name}, confidence={confidence}")
        return True
    
    def _extract_single_crop(self, image: np.ndarray, detection: Dict[str, Any]) -> Optional[np.ndarray]:
        """
        Extract a single poster crop from detection result.
        
        Args:
            image: Original image
            detection: Single detection result
            
        Returns:
            Cropped poster image or None if invalid
        """
        try:
            # Handle different bbox formats from YOLO APIs
            bbox = detection.get('bbox', detection.get('bounding_box', []))
            if len(bbox) != 4:
                logger.warning(f"Invalid bounding box format: {bbox}")
                return None
            
            # Extract coordinates - handle both [x1, y1, x2, y2] and [x_min, y_min, x_max, y_max] formats
            x1, y1, x2, y2 = map(int, bbox)
            
            # Ensure coordinates are within image bounds
            h, w = image.shape[:2]
            x1 = max(0, min(x1, w))
            y1 = max(0, min(y1, h))
            x2 = max(0, min(x2, w))
            y2 = max(0, min(y2, h))
            
            # Check minimum size requirements
            if (x2 - x1) < self.min_poster_size or (y2 - y1) < self.min_poster_size:
                return None
            
            # Extract crop
            if x2 > x1 and y2 > y1:
                return image[y1:y2, x1:x2]
            
        except Exception as e:
            logger.error(f"Error extracting crop: {e}")
        
        return None
    
    def _save_debug_poster(self, poster_image: np.ndarray, index: int, source_filename: str) -> str:
        """
        Save poster for debugging purposes.
        
        Args:
            poster_image: Segmented poster image as numpy array
            index: Index of the poster (1-based)
            source_filename: Original source filename (without extension)
            
        Returns:
            Path to saved debug image or empty string if disabled
        """
        try:
            settings = get_settings()
            
            if not settings.SEGMENTED_POSTER_VALIDATION_CONFIG.get('ENABLE_POSTER_DEBUG_OUTPUT', True):
                return ""
            
            debug_dir = settings.SEGMENTED_POSTER_VALIDATION_CONFIG.get('DEBUG_POSTER_OUTPUT_DIR', 'debug/segmented_posters')
            os.makedirs(debug_dir, exist_ok=True)
            
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"{source_filename}_poster_{index:02d}_{timestamp}.jpg"
            filepath = os.path.join(debug_dir, filename)
            
            # Save the image
            success = cv2.imwrite(filepath, poster_image)
            
            if success:
                logger.debug(f"Saved debug poster: {filepath}")
                return filepath
            else:
                logger.warning(f"Failed to save debug poster: {filepath}")
                return ""
                
        except Exception as e:
            logger.error(f"Error saving debug poster: {e}")
            return ""
    
    def get_debug_poster_paths(self) -> List[str]:
        """
        Get list of debug poster paths from the last detection.
        
        Returns:
            List of file paths to saved debug poster images
        """
        return self.debug_poster_paths.copy()
    
    def get_detection_stats(self) -> Dict[str, Any]:
        """
        Get statistics about the detector configuration.
        
        Returns:
            Dictionary with detector statistics
        """
        return {
            "confidence_threshold": self.confidence_threshold,
            "min_poster_size": self.min_poster_size,
            "model_provider": getattr(self.detector, 'provider', 'unknown'),
            "model_name": getattr(self.detector, 'model_name', 'unknown'),
            "model_type": "yolo"
        }
