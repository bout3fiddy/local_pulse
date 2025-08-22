"""
Poster Detection Service - Replicate Grounding DINO Integration

Service module responsible for detecting and segmenting poster regions within complex images.
Uses DINO model parameters for optimal detection accuracy.

Features:
- Language-based poster detection using Grounding DINO via Replicate
- Configurable DINO model parameters (box_threshold, text_threshold, prompt)
- Robust error handling and fallback mechanisms
- Comprehensive logging and performance monitoring

@author: Local Pulse Team
@version: 3.0.0
"""

import asyncio
import json
import time
from typing import Dict, Any, List, Optional
import aiohttp
import cv2
import numpy as np
import replicate

from ...utils.logger import get_logger, log_api_call, log_step, timing_context
from ...config import get_config



class PosterDetectionError(Exception):
    """Exception for poster detection errors."""
    pass


async def detect_posters_replicate(image_base64: str, config: Dict[str, Any]) -> List[Dict[str, Any]]:
    """
    Detect posters using Replicate Grounding DINO API with official SDK.
    
    @param image_base64: Base64 encoded image
    @param config: Configuration dictionary
    @return: List of detection results
    @raise PosterDetectionError: If detection fails
    """
    logger = get_logger()
    
    with timing_context("Poster Detection API Call"):
        logger.info("🤖 Starting poster detection with Replicate Grounding DINO SDK")
        
        api_key = config.get('replicate_api_key')
        if not api_key:
            raise PosterDetectionError(
                "Replicate API key is required. Set REPLICATE_API_KEY environment variable "
                "or pass replicate_api_key parameter."
            )
        
        # Create Replicate client with API key
        client = replicate.Client(api_token=api_key)
        
        # Prepare input data using DINO-specific configuration
        input_data = {
            "image": f"data:image/png;base64,{image_base64}",
            "query": config.get('prompt', 'page'),
            "box_threshold": config.get('box_threshold', 0.4),
            "text_threshold": config.get('text_threshold', 0.2),
            "show_visualisation": config.get('show_visualisation', False)
        }
        
        request_size = len(json.dumps(input_data))
        logger.debug(f"📤 Replicate request payload size: {request_size} bytes")
        
        try:
            start_time = time.perf_counter()
            
            # Run the model using the SDK
            model_version = config.get('replicate_model', 'adirik/grounding-dino:efd10a8ddc57ea28773327e881ce95e20cc1d734c589f7dd01d2036921ed78aa')
            logger.debug(f"🔄 Running model: {model_version}")
            
            output = client.run(model_version, input=input_data)
            
            elapsed_time = time.perf_counter() - start_time
            
            # Extract detections from output
            if isinstance(output, dict):
                detections = output.get('detections', [])
            elif isinstance(output, list):
                detections = output
            else:
                logger.warning(f"⚠️ Unexpected output format: {type(output)}")
                detections = []
            
            response_size = len(json.dumps(output)) if output else 0
            
            log_api_call("Replicate", "grounding-dino", request_size, response_size, elapsed_time)
            logger.info(f"✅ Poster detection completed: {len(detections)} detections found")
            
            return detections
            
        except Exception as e:
            logger.error(f"❌ Replicate API error: {e}")
            raise PosterDetectionError(f"Replicate API error: {e}")


def extract_poster_crops(image: np.ndarray, detections: List[Dict[str, Any]], 
                        config: Dict[str, Any]) -> List[np.ndarray]:
    """
    Extract cropped poster images from detection results using DINO bounding boxes directly.
    
    @param image: Original image as numpy array
    @param detections: List of detection results from Grounding DINO
    @param config: Configuration dictionary
    @return: List of cropped poster images
    """
    logger = get_logger()
    
    with timing_context("Poster Crop Extraction"):
        logger.info(f"✂️ Extracting poster crops from {len(detections)} detections")
        
        poster_images = []
        min_size = config.get('min_poster_size', 50)
        box_threshold = config.get('box_threshold', 0.4)
        
        logger.info(f"⚙️ Configuration: box_threshold={box_threshold}, min_size={min_size}")
        
        for i, detection in enumerate(detections):
            logger.info(f"🔍 Processing detection {i+1}: {detection}")
            
            # Grounding DINO returns bbox as [x_min, y_min, x_max, y_max] in pixel coordinates
            bbox = detection.get('bbox', [])
            confidence = detection.get('confidence', 0.0)
            
            logger.info(f"🔢 Detection {i+1} details: bbox={bbox}, confidence={confidence:.3f}, threshold={box_threshold}")
            
            if len(bbox) != 4:
                logger.warning(f"❌ Invalid bbox format in detection {i+1}: {bbox}")
                continue
                
            if confidence < box_threshold:
                logger.warning(f"❌ Detection {i+1} REJECTED - confidence {confidence:.3f} below threshold {box_threshold}")
                continue
            
            # Grounding DINO API returns pixel coordinates directly (not normalized)
            h, w = image.shape[:2]
            x1 = int(bbox[0])
            y1 = int(bbox[1])
            x2 = int(bbox[2])
            y2 = int(bbox[3])
            
            logger.info(f"📐 Detection {i+1} coords: pixels=({x1},{y1},{x2},{y2}), image_size=({w},{h})")
            
            # Ensure coordinates are within image bounds
            orig_coords = (x1, y1, x2, y2)
            x1 = max(0, min(x1, w))
            y1 = max(0, min(y1, h))
            x2 = max(0, min(x2, w))
            y2 = max(0, min(y2, h))
            
            if (x1, y1, x2, y2) != orig_coords:
                logger.info(f"🔧 Detection {i+1} coords adjusted to image bounds: ({x1},{y1},{x2},{y2})")
            
            # Additional coordinate validation
            if x2 <= x1 or y2 <= y1:
                logger.warning(f"❌ Detection {i+1} REJECTED - invalid coordinates: x2({x2}) <= x1({x1}) or y2({y2}) <= y1({y1})")
                continue
            
            # Check minimum size requirements
            crop_width = x2 - x1
            crop_height = y2 - y1
            
            logger.info(f"📏 Detection {i+1} size: {crop_width}x{crop_height} (min required: {min_size}x{min_size})")
            
            if crop_width < min_size or crop_height < min_size:
                logger.warning(f"❌ Detection {i+1} REJECTED - too small: {crop_width}x{crop_height}, min required: {min_size}x{min_size}")
                continue
            
            # Extract crop using DINO's bounding box directly
            crop = image[y1:y2, x1:x2]
            poster_images.append(crop)
            
            logger.info(f"✅ ACCEPTED Detection {i+1} -> Poster {len(poster_images)}: {crop_width}x{crop_height} "
                       f"at ({x1},{y1}) confidence={confidence:.3f}")
        
        log_step("Poster Extraction", f"{len(poster_images)} valid posters extracted")
        
        # If no posters detected, use full image as fallback
        if not poster_images and config.get('graceful_fallback', True):
            logger.warning("⚠️ No valid posters detected, using full image as fallback")
            poster_images = [image]
        
        return poster_images


def validate_detection_result(detection: Dict[str, Any]) -> bool:
    """
    Validate a single detection result.
    
    @param detection: Detection dictionary from API
    @return: True if valid, False otherwise
    """
    required_fields = ['bbox', 'confidence']
    
    for field in required_fields:
        if field not in detection:
            return False
    
    bbox = detection.get('bbox', [])
    if not isinstance(bbox, list) or len(bbox) != 4:
        return False
    
    confidence = detection.get('confidence', 0)
    if not isinstance(confidence, (int, float)) or confidence < 0 or confidence > 1:
        return False
    
    return True


async def detect_and_extract_posters(image: np.ndarray, config: Dict[str, Any]) -> List[np.ndarray]:
    """
    Complete poster detection and extraction pipeline using DINO parameters.
    
    @param image: Input image as numpy array
    @param config: Configuration dictionary
    @return: List of poster crop images
    @raise PosterDetectionError: If detection pipeline fails
    """
    logger = get_logger()
    start_time = time.perf_counter()
    
    try:
        # Convert image to base64
        with timing_context("Image to Base64 Conversion"):
            _, buffer = cv2.imencode('.png', image, [cv2.IMWRITE_PNG_COMPRESSION, 1])
            image_base64 = buffer.tobytes().hex() if hasattr(buffer.tobytes(), 'hex') else buffer.tobytes().decode('latin1')
            # Correct base64 encoding
            import base64
            image_base64 = base64.b64encode(buffer).decode('utf-8')
            
            logger.debug(f"🔄 Image encoded to base64: {len(image_base64)} characters")
        
        # Detect posters
        detections = await detect_posters_replicate(image_base64, config)
        
        # Validate detections
        valid_detections = [d for d in detections if validate_detection_result(d)]
        if len(valid_detections) != len(detections):
            logger.warning(f"⚠️ {len(detections) - len(valid_detections)} invalid detections filtered out")
        
        # Extract crops using DINO bounding boxes
        poster_crops = extract_poster_crops(image, valid_detections, config)
        
        elapsed = time.perf_counter() - start_time
        logger.info(f"🎯 Poster detection pipeline completed: {len(poster_crops)} posters in {elapsed:.3f}s")
        
        return poster_crops
        
    except Exception as e:
        elapsed = time.perf_counter() - start_time
        logger.error(f"❌ Poster detection pipeline failed after {elapsed:.3f}s: {e}")
        
        if config.get('graceful_fallback', True):
            logger.info("🔄 Falling back to full image analysis")
            return [image]
        else:
            raise PosterDetectionError(f"Poster detection failed: {e}")
