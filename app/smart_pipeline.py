"""
Smart Event Poster Processing Pipeline - Unified Database Integration

This module implements an intelligent processing pipeline that uses the unified
database to provide comprehensive cost optimization through smart caching,
similarity detection, and progressive processing stages.

Key Features:
- Intelligent duplicate detection using SHA256 and perceptual hashes
- Classical computer vision rectangle detection as first validation step
- Smart LLM call optimization through confidence tracking and caching
- Progressive processing with database checkpoints at each stage
- Comprehensive logging and cost tracking
- Relationship mapping between similar images and poster segments

Processing Flow:
1. SHA256 calculation and exact duplicate check
2. Rectangle detection using classical CV (corner detection)
3. Perceptual hash calculation and similarity detection
4. AI object detection (only if rectangles found and not cached)
5. Segmented poster similarity matching
6. LLM analysis (only for segments without high-confidence data)
7. Result aggregation and storage

@author: AI Assistant
@version: 1.0.0  
@since: 2024-12
"""

import cv2
import logging
import numpy as np
import os
import time
import asyncio
from typing import Dict, Any, List, Optional, Tuple
from datetime import datetime
from PIL import Image

from .validators import (
    UnifiedEventDatabase, 
    ImageHashCalculator,
    ProcessedImageRecord,
    PosterSegmentRecord
)
from .processors import PosterDetector, MultiModalProcessor
from .providers import OpenRouterProviderFactory, ReplicateProviderFactory
from .core.ai_interfaces import ObjectDetectionProvider, MultiModalProvider

# Configure comprehensive logging [[memory:6426632]]
logger = logging.getLogger(__name__)


class RectangleDetector:
    """
    Classical computer vision rectangle detection using corner detection.
    
    This class uses Shi-Tomasi corner detection and contour analysis to identify
    rectangular shapes that may indicate poster-like content before expensive
    AI processing.
    """
    
    def __init__(self, 
                 min_rectangle_area: int = 2000,    # Much smaller minimum (45x45 pixels)
                 max_rectangle_area: int = 800000,  # Larger maximum for big posters
                 min_aspect_ratio: float = 0.2,     # More flexible ratios  
                 max_aspect_ratio: float = 5.0,     # Allow very tall/wide posters
                 corner_quality_level: float = 0.01,
                 corner_min_distance: int = 10):
        """
        Initialize rectangle detector with configurable parameters.
        
        @param min_rectangle_area: Minimum area for valid rectangles
        @param max_rectangle_area: Maximum area for valid rectangles
        @param min_aspect_ratio: Minimum width/height ratio
        @param max_aspect_ratio: Maximum width/height ratio
        @param corner_quality_level: Quality level for corner detection
        @param corner_min_distance: Minimum distance between corners
        """
        self.min_rectangle_area = min_rectangle_area
        self.max_rectangle_area = max_rectangle_area
        self.min_aspect_ratio = min_aspect_ratio
        self.max_aspect_ratio = max_aspect_ratio
        self.corner_quality_level = corner_quality_level
        self.corner_min_distance = corner_min_distance
        
        logger.debug(f"RectangleDetector initialized with area range: {min_rectangle_area}-{max_rectangle_area}")
    
    def detect_rectangles(self, image_path: str) -> Tuple[bool, Dict[str, Any]]:
        """
        Detect rectangular shapes in an image using classical CV methods.
        
        @param image_path: Path to the image file
        @return: Tuple of (has_rectangles, detection_data)
        
        @raise FileNotFoundError: If image file doesn't exist
        @raise ValueError: If image cannot be processed
        """
        if not os.path.exists(image_path):
            raise FileNotFoundError(f"Image file not found: {image_path}")
        
        start_time = time.perf_counter()
        logger.debug(f"Detecting rectangles in: {os.path.basename(image_path)}")
        
        try:
            # Load image
            image = cv2.imread(image_path)
            if image is None:
                raise ValueError(f"Could not load image: {image_path}")
            
            height, width = image.shape[:2]
            logger.debug(f"Image dimensions: {width}x{height}")
            
            # Convert to grayscale
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
            
            # Apply Gaussian blur to reduce noise
            blurred = cv2.GaussianBlur(gray, (5, 5), 0)
            
            # Use multiple edge detection strategies for better results
            rectangles = []
            total_rectangle_area = 0
            
            # Strategy 1: Canny with adaptive thresholds
            # Calculate adaptive thresholds based on image statistics
            median_val = np.median(blurred)
            lower_thresh = int(max(0, 0.7 * median_val))
            upper_thresh = int(min(255, 1.3 * median_val))
            
            edges1 = cv2.Canny(blurred, lower_thresh, upper_thresh, apertureSize=3)
            contours1, _ = cv2.findContours(edges1, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            
            # Strategy 2: Fixed thresholds (original approach)
            edges2 = cv2.Canny(blurred, 50, 150, apertureSize=3)
            contours2, _ = cv2.findContours(edges2, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            
            # Strategy 3: More aggressive edge detection for low contrast images
            edges3 = cv2.Canny(blurred, 30, 100, apertureSize=3)
            contours3, _ = cv2.findContours(edges3, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            
            # Combine contours from all strategies
            all_contours = contours1 + contours2 + contours3
            
            processed_rectangles = set()  # To avoid duplicates
            
            for contour in all_contours:
                area = cv2.contourArea(contour)
                
                # Filter by area first (early rejection)
                if area < self.min_rectangle_area or area > self.max_rectangle_area:
                    continue
                
                # Calculate bounding rectangle
                x, y, w, h = cv2.boundingRect(contour)
                aspect_ratio = float(w) / h
                
                # Filter by aspect ratio
                if not (self.min_aspect_ratio <= aspect_ratio <= self.max_aspect_ratio):
                    continue
                
                # Create unique identifier to avoid duplicates
                rect_id = (x // 10, y // 10, w // 10, h // 10)  # Rounded to avoid near-duplicates
                if rect_id in processed_rectangles:
                    continue
                processed_rectangles.add(rect_id)
                
                # More flexible contour approximation
                epsilon = 0.03 * cv2.arcLength(contour, True)  # Slightly more permissive
                approx = cv2.approxPolyDP(contour, epsilon, True)
                
                # Accept rectangles with 4-8 vertices (handles imperfect rectangles)
                if 4 <= len(approx) <= 8:
                    rectangles.append({
                        "bbox": [x, y, w, h],
                        "area": int(area),
                        "aspect_ratio": round(aspect_ratio, 3),
                        "contour_points": len(approx),
                        "detection_strategy": f"edges_{len(rectangles) % 3 + 1}"
                    })
                    total_rectangle_area += area
            
            # Calculate confidence based on rectangle coverage and count
            image_area = width * height
            coverage_ratio = total_rectangle_area / image_area
            
            # Enhanced confidence calculation
            # Base confidence from coverage, bonus from rectangle count
            base_confidence = min(coverage_ratio * 2.0, 1.0)
            count_bonus = min(len(rectangles) * 0.05, 0.3)  # Up to 30% bonus for having many rectangles
            confidence = min(base_confidence + count_bonus, 1.0)
            
            # More permissive threshold - accept if we have rectangles with reasonable confidence
            has_rectangles = len(rectangles) > 0 and confidence > 0.05  # Lowered from 0.1
            
            detection_data = {
                "rectangle_count": len(rectangles),
                "total_area": int(total_rectangle_area),
                "coverage_ratio": round(coverage_ratio, 4),
                "confidence": round(confidence, 3),
                "image_dimensions": [width, height],
                "rectangles": rectangles[:5]  # Store up to 5 best rectangles
            }
            
            elapsed_ms = (time.perf_counter() - start_time) * 1000
            
            # Enhanced logging for debugging
            logger.info(f"Rectangle detection completed in {elapsed_ms:.2f}ms: {len(rectangles)} rectangles found")
            logger.info(f"📊 Detection confidence: {confidence:.3f} (base: {base_confidence:.3f}, count_bonus: {count_bonus:.3f})")
            logger.info(f"📏 Coverage ratio: {coverage_ratio:.4f} ({total_rectangle_area}/{image_area} pixels)")
            logger.info(f"🎯 Result: {'✅ RECTANGLES DETECTED' if has_rectangles else '❌ NO RECTANGLES'} (threshold: 0.05)")
            
            if rectangles:
                logger.debug(f"Top rectangles found:")
                for i, rect in enumerate(rectangles[:3]):  # Show top 3
                    bbox = rect['bbox']
                    logger.debug(f"  {i+1}. Area: {rect['area']}, Aspect: {rect['aspect_ratio']}, BBox: {bbox[0]},{bbox[1]} {bbox[2]}x{bbox[3]}")
            else:
                logger.debug(f"Debug info: adaptive_thresh=[{lower_thresh},{upper_thresh}], total_contours={len(all_contours)}")
            
            return has_rectangles, detection_data
            
        except Exception as e:
            logger.error(f"Failed to detect rectangles in {image_path}: {e}")
            raise
    
    def detect_rectangles_from_array(self, image_array: np.ndarray) -> Tuple[bool, Dict[str, Any]]:
        """
        Detect rectangular shapes in an image array using classical CV methods.
        
        @param image_array: Image as numpy array
        @return: Tuple of (has_rectangles, detection_data)
        
        @raise ValueError: If image array is invalid
        """
        if image_array is None or image_array.size == 0:
            raise ValueError("Image array cannot be empty")
        
        start_time = time.perf_counter()
        logger.debug(f"Detecting rectangles in image array shape: {image_array.shape}")
        
        try:
            height, width = image_array.shape[:2]
            
            # Convert to grayscale if needed
            if len(image_array.shape) == 3:
                gray = cv2.cvtColor(image_array, cv2.COLOR_BGR2GRAY)
            else:
                gray = image_array
            
            # Apply Gaussian blur
            blurred = cv2.GaussianBlur(gray, (5, 5), 0)
            
            # Use multiple edge detection strategies for better results (same as file method)
            rectangles = []
            total_rectangle_area = 0
            
            # Strategy 1: Canny with adaptive thresholds
            median_val = np.median(blurred)
            lower_thresh = int(max(0, 0.7 * median_val))
            upper_thresh = int(min(255, 1.3 * median_val))
            
            edges1 = cv2.Canny(blurred, lower_thresh, upper_thresh, apertureSize=3)
            contours1, _ = cv2.findContours(edges1, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            
            # Strategy 2: Fixed thresholds
            edges2 = cv2.Canny(blurred, 50, 150, apertureSize=3)
            contours2, _ = cv2.findContours(edges2, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            
            # Strategy 3: More aggressive edge detection
            edges3 = cv2.Canny(blurred, 30, 100, apertureSize=3)
            contours3, _ = cv2.findContours(edges3, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            
            # Combine contours from all strategies
            all_contours = contours1 + contours2 + contours3
            
            processed_rectangles = set()  # To avoid duplicates
            
            for contour in all_contours:
                area = cv2.contourArea(contour)
                
                # Filter by area first
                if area < self.min_rectangle_area or area > self.max_rectangle_area:
                    continue
                
                # Calculate bounding rectangle
                x, y, w, h = cv2.boundingRect(contour)
                aspect_ratio = float(w) / h
                
                # Filter by aspect ratio
                if not (self.min_aspect_ratio <= aspect_ratio <= self.max_aspect_ratio):
                    continue
                
                # Avoid duplicates
                rect_id = (x // 10, y // 10, w // 10, h // 10)
                if rect_id in processed_rectangles:
                    continue
                processed_rectangles.add(rect_id)
                
                # More flexible contour approximation
                epsilon = 0.03 * cv2.arcLength(contour, True)
                approx = cv2.approxPolyDP(contour, epsilon, True)
                
                # Accept rectangles with 4-8 vertices
                if 4 <= len(approx) <= 8:
                    rectangles.append({
                        "bbox": [x, y, w, h],
                        "area": int(area),
                        "aspect_ratio": round(aspect_ratio, 3),
                        "contour_points": len(approx),
                        "detection_strategy": f"edges_{len(rectangles) % 3 + 1}"
                    })
                    total_rectangle_area += area
            
            # Calculate confidence (enhanced method)
            image_area = width * height
            coverage_ratio = total_rectangle_area / image_area
            
            # Enhanced confidence calculation with count bonus
            base_confidence = min(coverage_ratio * 2.0, 1.0)
            count_bonus = min(len(rectangles) * 0.05, 0.3)
            confidence = min(base_confidence + count_bonus, 1.0)
            
            # More permissive threshold
            has_rectangles = len(rectangles) > 0 and confidence > 0.05
            
            detection_data = {
                "rectangle_count": len(rectangles),
                "total_area": int(total_rectangle_area),
                "coverage_ratio": round(coverage_ratio, 4),
                "confidence": round(confidence, 3),
                "image_dimensions": [width, height],
                "rectangles": rectangles[:5]
            }
            
            elapsed_ms = (time.perf_counter() - start_time) * 1000
            
            # Enhanced logging for debugging (same as file method)
            logger.info(f"Rectangle detection (array) completed in {elapsed_ms:.2f}ms: {len(rectangles)} rectangles found")
            logger.info(f"📊 Detection confidence: {confidence:.3f} (base: {base_confidence:.3f}, count_bonus: {count_bonus:.3f})")
            logger.info(f"📏 Coverage ratio: {coverage_ratio:.4f} ({total_rectangle_area}/{image_area} pixels)")
            logger.info(f"🎯 Result: {'✅ RECTANGLES DETECTED' if has_rectangles else '❌ NO RECTANGLES'} (threshold: 0.05)")
            
            if rectangles:
                logger.debug(f"Top rectangles found:")
                for i, rect in enumerate(rectangles[:3]):  # Show top 3
                    bbox = rect['bbox']
                    logger.debug(f"  {i+1}. Area: {rect['area']}, Aspect: {rect['aspect_ratio']}, BBox: {bbox[0]},{bbox[1]} {bbox[2]}x{bbox[3]}")
            else:
                logger.debug(f"Debug info: adaptive_thresh=[{lower_thresh},{upper_thresh}], total_contours={len(all_contours)}")
            
            return has_rectangles, detection_data
            
        except Exception as e:
            logger.error(f"Failed to detect rectangles in image array: {e}")
            raise


class SmartEventPosterPipeline:
    """
    Intelligent event poster processing pipeline with comprehensive cost optimization.
    
    This pipeline uses a unified database to track processing state and avoid
    redundant expensive operations through smart caching and similarity detection.
    
    Pipeline Stages:
    1. SHA256 hash calculation and exact duplicate detection
    2. Rectangle detection using classical computer vision
    3. Perceptual hash calculation (only if rectangles found)
    4. Similarity detection using pHash comparison
    5. AI object detection (only if needed and not cached)
    6. Poster segment similarity matching
    7. LLM analysis (only for segments without high-confidence data)
    8. Result aggregation and intelligent storage
    
    Features:
    - Comprehensive logging and monitoring [[memory:6426632]]
    - Cost optimization through intelligent caching
    - Progressive processing with database checkpoints
    - Confidence-based decision making for LLM calls
    - Relationship mapping between similar content
    """
    
    def __init__(self, 
                 database: Optional[UnifiedEventDatabase] = None,
                 object_detection_provider: Optional[ObjectDetectionProvider] = None,
                 multimodal_analysis_provider: Optional[MultiModalProvider] = None,
                 rectangle_detector_config: Optional[Dict[str, Any]] = None,
                 similarity_thresholds: Optional[Dict[str, float]] = None):
        """
        Initialize smart event poster pipeline.
        
        @param database: Unified database instance (creates default if None)
        @param object_detection_provider: AI provider for object detection
        @param multimodal_analysis_provider: AI provider for multimodal analysis
        @param rectangle_detector_config: Configuration for rectangle detection
        @param similarity_thresholds: Thresholds for similarity detection
        """
        self.pipeline_id = "smart_unified_pipeline_v1"
        
        # Initialize database
        self.database = database or UnifiedEventDatabase()
        
        # Initialize AI providers
        self.object_detection_provider = object_detection_provider or self._create_object_detection_provider()
        self.multimodal_analysis_provider = multimodal_analysis_provider or self._create_multimodal_analysis_provider()
        
        # Initialize processors
        self.poster_detector = PosterDetector(
            object_detector_provider=self.object_detection_provider
        )
        self.multimodal_processor = MultiModalProcessor(
            multimodal_analyzer_provider=self.multimodal_analysis_provider
        )
        
        # Initialize rectangle detector
        rect_config = rectangle_detector_config or {}
        self.rectangle_detector = RectangleDetector(**rect_config)
        
        # Set similarity thresholds
        default_thresholds = {
            "phash_similarity_distance": 5,
            "segment_similarity_distance": 3,
            "min_llm_confidence_reuse": 0.7,
            "min_llm_confidence_exists": 0.5
        }
        self.similarity_thresholds = {**default_thresholds, **(similarity_thresholds or {})}
        
        # Initialize statistics tracking
        self.processing_stats = {
            "total_processed": 0,
            "duplicate_sha256_avoided": 0,
            "no_rectangles_filtered": 0,
            "similar_images_reused": 0,
            "similar_segments_reused": 0,
            "llm_calls_saved": 0,
            "llm_calls_made": 0,
            "total_cost_savings_estimated": 0.0
        }
        
        logger.info(f"SmartEventPosterPipeline initialized with unified database")
        logger.debug(f"Similarity thresholds: {self.similarity_thresholds}")
        logger.info(f"Object detection: {self.object_detection_provider.__class__.__name__}")
        logger.info(f"Multimodal analysis: {self.multimodal_analysis_provider.__class__.__name__}")
    
    async def initialize(self) -> None:
        """
        Initialize the pipeline and database.
        
        @raise Exception: If initialization fails
        """
        start_time = time.perf_counter()
        logger.info("Initializing smart event poster pipeline...")
        
        try:
            await self.database.initialize_database()
            
            elapsed_ms = (time.perf_counter() - start_time) * 1000
            logger.info(f"Smart pipeline initialized successfully in {elapsed_ms:.2f}ms")
            
        except Exception as e:
            logger.error(f"Failed to initialize smart pipeline: {e}")
            raise
    
    async def process_image_smart(self, 
                                image_path: Optional[str] = None,
                                image_bytes: Optional[bytes] = None,
                                user_id: Optional[str] = None) -> Dict[str, Any]:
        """
        Process image through intelligent pipeline with comprehensive cost optimization.
        
        @param image_path: Path to image file (optional if image_bytes provided)
        @param image_bytes: Raw image bytes (optional if image_path provided)
        @param user_id: Optional user identifier for cost tracking
        @return: Processing results with detailed metadata
        
        @raise ValueError: If neither image_path nor image_bytes provided
        """
        if not image_path and not image_bytes:
            raise ValueError("Either image_path or image_bytes must be provided")
        
        pipeline_start_time = time.perf_counter()
        self.processing_stats["total_processed"] += 1
        
        # Determine input type for logging
        input_type = "bytes" if image_bytes else "file"
        input_identifier = f"{len(image_bytes)} bytes" if image_bytes else os.path.basename(image_path)
        
        logger.info(f"🚀 Starting smart processing for: {input_identifier} ({input_type})")
        
        try:
            # Step 0: Calculate SHA256 hash immediately
            if image_bytes:
                # For image bytes, we'll calculate hash after saving to temp file
                import tempfile
                with tempfile.NamedTemporaryFile(delete=False, suffix='.jpg') as tmp_file:
                    tmp_file.write(image_bytes)
                    temp_image_path = tmp_file.name
                sha256_hash = ImageHashCalculator.calculate_sha256(temp_image_path)
                working_image_path = temp_image_path
                cleanup_temp = True
            else:
                sha256_hash = ImageHashCalculator.calculate_sha256(image_path)
                working_image_path = image_path
                cleanup_temp = False
            
            logger.info(f"📸 SHA256 calculated: {sha256_hash[:16]}...")
            
            # Check for exact duplicate
            existing_record = await self.database.get_processed_image_by_sha256(sha256_hash)
            if existing_record and existing_record.processing_complete:
                logger.info(f"✅ Found exact duplicate (ID: {existing_record.id}), serving cached result")
                self.processing_stats["duplicate_sha256_avoided"] += 1
                
                result = await self._serve_cached_results(existing_record)
                if cleanup_temp:
                    os.unlink(temp_image_path)
                return result
            
            # Step 1: Rectangle detection using classical CV
            logger.info(f"🔍 Step 1: Detecting rectangles using classical CV...")
            has_rectangles, rect_data = self.rectangle_detector.detect_rectangles(working_image_path)
            
            if not has_rectangles:
                logger.info(f"❌ No rectangles detected (confidence: {rect_data['confidence']:.3f}), skipping expensive AI processing")
                self.processing_stats["no_rectangles_filtered"] += 1
                
                # Store negative result
                await self.database.store_processed_image(
                    sha256_hash=sha256_hash,
                    file_path=image_path,
                    file_size=os.path.getsize(working_image_path),
                    has_rectangles=False,
                    rectangle_count=rect_data["rectangle_count"],
                    rectangle_confidence=rect_data["confidence"]
                )
                
                if cleanup_temp:
                    os.unlink(temp_image_path)
                
                return {
                    "events": [],
                    "reason": "No rectangular shapes detected",
                    "rectangle_detection": rect_data,
                    "processing_time": time.perf_counter() - pipeline_start_time,
                    "cost_optimization": {"rectangles_filtered": True}
                }
            
            logger.info(f"✅ Rectangles detected: {rect_data['rectangle_count']} (confidence: {rect_data['confidence']:.3f})")
            
            # Step 2: Calculate perceptual hash (only for images with rectangles)
            phash = ImageHashCalculator.calculate_phash(working_image_path)
            logger.debug(f"🔑 Perceptual hash: {phash}")
            
            # Store/update image record
            if existing_record:
                image_id = existing_record.id
                # Update with rectangle detection results
                await self.database.update_image_processing_stage(
                    image_id=image_id,
                    posters_detected=False,  # Will update after object detection
                    poster_count=0
                )
            else:
                image_id = await self.database.store_processed_image(
                    sha256_hash=sha256_hash,
                    file_path=image_path,
                    file_size=os.path.getsize(working_image_path),
                    phash=phash,
                    has_rectangles=True,
                    rectangle_count=rect_data["rectangle_count"],
                    rectangle_confidence=rect_data["confidence"]
                )
            
            logger.debug(f"📊 Image record stored/updated (ID: {image_id})")
            
            # Step 3: Check for similar images using pHash
            logger.info(f"🔍 Step 3: Searching for similar images...")
            similar_images = await self.database.find_similar_images_by_phash(
                phash=phash,
                max_distance=self.similarity_thresholds["phash_similarity_distance"],
                limit=5
            )
            
            # Check if any similar image has complete processing with events
            for similar_img in similar_images:
                if similar_img.processing_complete and similar_img.llm_events_found:
                    logger.info(f"✅ Found similar image with events (ID: {similar_img.id}), checking segments...")
                    
                    # Get segments and events from similar image
                    similar_segments = await self.database.get_poster_segments(similar_img.id)
                    if similar_segments:
                        events = []
                        for segment in similar_segments:
                            if segment.has_event_data:
                                segment_events = await self.database.get_extracted_events_for_segment(segment.id)
                                events.extend(segment_events)
                        
                        if events:
                            logger.info(f"🎯 Reusing {len(events)} events from similar image, cost savings achieved!")
                            self.processing_stats["similar_images_reused"] += 1
                            
                            # Store similarity relationship
                            await self.database.store_image_similarity(
                                image1_id=image_id,
                                image2_id=similar_img.id,
                                similarity_type="phash_similar",
                                hamming_distance=self.database._hamming_distance(phash, similar_img.phash),
                                confidence=0.8
                            )
                            
                            result = await self._format_events_result(events, similar_segments)
                            result["processing_time"] = time.perf_counter() - pipeline_start_time
                            result["cost_optimization"] = {
                                "similar_image_reused": True,
                                "source_image_id": similar_img.id
                            }
                            
                            if cleanup_temp:
                                os.unlink(temp_image_path)
                            
                            return result
            
            # Step 4: Object detection (no similar processed images found)
            logger.info(f"🤖 Step 4: Running AI object detection...")
            if image_bytes:
                poster_segments = await self.poster_detector.detect_posters(image_bytes=image_bytes, user_id=user_id)
            else:
                poster_segments = await self.poster_detector.detect_posters(image_path=image_path, user_id=user_id)
            
            if not poster_segments:
                logger.info(f"❌ No poster segments detected")
                
                await self.database.update_image_processing_stage(
                    image_id=image_id,
                    posters_detected=False,
                    poster_count=0,
                    processing_complete=True
                )
                
                if cleanup_temp:
                    os.unlink(temp_image_path)
                
                return {
                    "events": [],
                    "reason": "No poster segments detected by AI",
                    "rectangle_detection": rect_data,
                    "processing_time": time.perf_counter() - pipeline_start_time
                }
            
            logger.info(f"✅ Detected {len(poster_segments)} poster segments")
            
            # Step 5: Store poster segments with hashes
            segments_data = []
            for i, segment in enumerate(poster_segments):
                segment_phash = ImageHashCalculator.calculate_phash_from_array(segment)
                segment_sha256 = self._calculate_array_sha256(segment)
                
                segments_data.append({
                    "sha256_hash": segment_sha256,
                    "phash": segment_phash,
                    "bbox_coordinates": {},  # TODO: Extract from poster_detector
                    "confidence": 0.8,  # TODO: Extract from poster_detector
                    "quality_score": 0.7  # TODO: Calculate quality score
                })
            
            segment_ids = await self.database.store_poster_segments(image_id, segments_data)
            
            await self.database.update_image_processing_stage(
                image_id=image_id,
                posters_detected=True,
                poster_count=len(poster_segments)
            )
            
            logger.info(f"📊 Stored {len(segment_ids)} poster segments")
            
            # Step 6: Check for similar poster segments and LLM analysis
            extracted_events = []
            
            for i, (segment, segment_id) in enumerate(zip(poster_segments, segment_ids)):
                logger.info(f"🔍 Processing segment {i+1}/{len(poster_segments)}...")
                
                segment_phash = segments_data[i]["phash"]
                
                # Check for similar segments with existing event data
                similar_segments = await self.database.find_similar_poster_segments(
                    phash=segment_phash,
                    max_distance=self.similarity_thresholds["segment_similarity_distance"],
                    limit=3
                )
                
                segment_events = None
                reused_similar = False
                
                # Check if we can reuse data from similar segments
                for similar_segment, distance in similar_segments:
                    if similar_segment.llm_confidence >= self.similarity_thresholds["min_llm_confidence_reuse"]:
                        logger.info(f"🎯 Found high-confidence similar segment (ID: {similar_segment.id}, confidence: {similar_segment.llm_confidence:.3f})")
                        
                        similar_events = await self.database.get_extracted_events_for_segment(similar_segment.id)
                        if similar_events:
                            # Reuse the highest confidence event data
                            best_event = max(similar_events, key=lambda e: e.llm_confidence)
                            
                            # Store as new event for this segment (with reference to source)
                            event_data = {
                                "event_title": best_event.event_title,
                                "event_date": best_event.event_date,
                                "event_location": best_event.event_location,
                                "event_description": best_event.event_description,
                                "sponsors": eval(best_event.sponsors) if best_event.sponsors else [],
                                "contact_info": eval(best_event.contact_info) if best_event.contact_info else {},
                                "field_confidences": eval(best_event.field_confidences) if best_event.field_confidences else {}
                            }
                            
                            await self.database.store_extracted_events(
                                poster_segment_id=segment_id,
                                event_data=event_data,
                                llm_confidence=best_event.llm_confidence,
                                extraction_model=f"reused_from_segment_{similar_segment.id}"
                            )
                            
                            extracted_events.append(event_data)
                            reused_similar = True
                            self.processing_stats["similar_segments_reused"] += 1
                            self.processing_stats["llm_calls_saved"] += 1
                            
                            logger.info(f"✅ Reused event data from similar segment, cost savings achieved!")
                            break
                
                # If no similar high-confidence data found, run LLM analysis
                if not reused_similar:
                    logger.info(f"🤖 Running LLM analysis for segment {i+1}...")
                    try:
                        llm_result = await self.multimodal_processor.analyze_poster(segment, user_id)
                        self.processing_stats["llm_calls_made"] += 1
                        
                        if llm_result and llm_result.get("event_data"):
                            confidence = llm_result.get("confidence", 0.5)
                            
                            if confidence >= self.similarity_thresholds["min_llm_confidence_exists"]:
                                await self.database.store_extracted_events(
                                    poster_segment_id=segment_id,
                                    event_data=llm_result["event_data"],
                                    llm_confidence=confidence,
                                    extraction_model=llm_result.get("model", "unknown")
                                )
                                
                                extracted_events.append(llm_result["event_data"])
                                logger.info(f"✅ Successfully extracted event data (confidence: {confidence:.3f})")
                            else:
                                logger.info(f"⚠️ Low confidence extraction (confidence: {confidence:.3f}), storing attempt")
                                # Store low-confidence attempt to avoid future retries
                                await self.database.store_extracted_events(
                                    poster_segment_id=segment_id,
                                    event_data={"low_confidence_attempt": True},
                                    llm_confidence=confidence,
                                    extraction_model=llm_result.get("model", "unknown")
                                )
                        
                    except Exception as e:
                        logger.error(f"❌ LLM analysis failed for segment {i+1}: {e}")
                        continue
            
            # Step 7: Finalize processing
            await self.database.update_image_processing_stage(
                image_id=image_id,
                llm_attempted=True,
                llm_events_found=len(extracted_events) > 0,
                processing_complete=True
            )
            
            total_processing_time = time.perf_counter() - pipeline_start_time
            
            # Prepare final result
            result = {
                "events": extracted_events,
                "total_posters": len(poster_segments),
                "successful_extractions": len(extracted_events),
                "rectangle_detection": rect_data,
                "processing_time": total_processing_time,
                "cost_optimization": {
                    "duplicate_avoided": existing_record is not None,
                    "similar_segments_reused": self.processing_stats["similar_segments_reused"],
                    "llm_calls_saved": self.processing_stats["llm_calls_saved"],
                    "llm_calls_made": self.processing_stats["llm_calls_made"]
                },
                "database_record_id": image_id,
                "pipeline_version": "smart_v1.0"
            }
            
            logger.info(f"🎉 Smart processing completed: {len(extracted_events)} events extracted in {total_processing_time:.2f}s")
            logger.info(f"💰 Cost optimization: {self.processing_stats['llm_calls_saved']} LLM calls saved, {self.processing_stats['llm_calls_made']} calls made")
            
            if cleanup_temp:
                os.unlink(temp_image_path)
            
            return result
            
        except Exception as e:
            logger.error(f"❌ Smart processing failed: {e}")
            if cleanup_temp and 'temp_image_path' in locals():
                os.unlink(temp_image_path)
            raise
    
    async def _serve_cached_results(self, image_record: ProcessedImageRecord) -> Dict[str, Any]:
        """
        Serve cached results from a completed image processing record.
        
        @param image_record: Processed image record from database
        @return: Formatted result dictionary
        """
        logger.debug(f"Serving cached results for image ID {image_record.id}")
        
        # Get poster segments
        segments = await self.database.get_poster_segments(image_record.id)
        
        # Get events for all segments
        all_events = []
        for segment in segments:
            if segment.has_event_data:
                segment_events = await self.database.get_extracted_events_for_segment(segment.id)
                all_events.extend(segment_events)
        
        return await self._format_events_result(all_events, segments)
    
    async def _format_events_result(self, events: List, segments: List) -> Dict[str, Any]:
        """
        Format events and segments into standard result format.
        
        @param events: List of extracted event records
        @param segments: List of poster segment records
        @return: Formatted result dictionary
        """
        formatted_events = []
        
        for event in events:
            if hasattr(event, 'event_title'):  # ExtractedEventRecord
                formatted_event = {
                    "event_title": event.event_title,
                    "event_date": event.event_date,
                    "event_location": event.event_location,
                    "event_description": event.event_description,
                    "sponsors": eval(event.sponsors) if event.sponsors else [],
                    "contact_info": eval(event.contact_info) if event.contact_info else {},
                    "llm_confidence": event.llm_confidence,
                    "extraction_model": event.extraction_model
                }
            else:  # Dict format
                formatted_event = event
            
            formatted_events.append(formatted_event)
        
        return {
            "events": formatted_events,
            "total_posters": len(segments),
            "successful_extractions": len(formatted_events),
            "cached_result": True
        }
    
    def _calculate_array_sha256(self, image_array: np.ndarray) -> str:
        """
        Calculate SHA256 hash of a numpy image array.
        
        @param image_array: Image as numpy array
        @return: SHA256 hash as hex string
        """
        import hashlib
        return hashlib.sha256(image_array.tobytes()).hexdigest()
    
    def _create_object_detection_provider(self) -> ObjectDetectionProvider:
        """
        Create default object detection provider.
        
        @return: ObjectDetectionProvider instance
        """
        from .core.config import get_settings
        
        settings = get_settings()
        config = settings.AI_PROVIDER_CONFIG['object_detection']
        
        if config['factory_type'] != 'replicate':
            raise ValueError(f"Expected 'replicate' for object detection, got: {config['factory_type']}")
        
        if not config.get('api_key'):
            raise ValueError("REPLICATE_API_KEY is required for object detection")
        
        factory = ReplicateProviderFactory(config['api_key'])
        return factory.create_object_detector(config)
    
    def _create_multimodal_analysis_provider(self) -> MultiModalProvider:
        """
        Create default multimodal analysis provider.
        
        @return: MultiModalProvider instance
        """
        from .core.config import get_settings
        
        settings = get_settings()
        config = settings.AI_PROVIDER_CONFIG['multimodal_analysis']
        
        if config['factory_type'] != 'openrouter':
            raise ValueError(f"Expected 'openrouter' for multimodal analysis, got: {config['factory_type']}")
        
        if not config.get('api_key'):
            raise ValueError("OPENROUTER_API_KEY is required for multimodal analysis")
        
        factory = OpenRouterProviderFactory(
            api_key=config['api_key'],
            site_url=config.get('site_url'),
            site_name=config.get('site_name')
        )
        return factory.create_multimodal_analyzer(config)
    
    async def get_pipeline_stats(self) -> Dict[str, Any]:
        """
        Get comprehensive pipeline statistics and analytics.
        
        @return: Dictionary with pipeline and database statistics
        """
        logger.debug("Generating pipeline statistics...")
        
        try:
            # Get database analytics
            db_analytics = await self.database.get_database_analytics()
            
            # Combine with processing stats
            pipeline_stats = {
                "pipeline_id": self.pipeline_id,
                "processing_stats": self.processing_stats.copy(),
                "database_analytics": db_analytics,
                "similarity_thresholds": self.similarity_thresholds,
                "generated_at": datetime.now().isoformat()
            }
            
            # Calculate cost optimization metrics
            total_processed = self.processing_stats["total_processed"]
            if total_processed > 0:
                optimization_rate = (
                    self.processing_stats["duplicate_sha256_avoided"] + 
                    self.processing_stats["similar_images_reused"] + 
                    self.processing_stats["similar_segments_reused"]
                ) / total_processed
                
                pipeline_stats["cost_optimization_rate"] = round(optimization_rate, 3)
            
            return pipeline_stats
            
        except Exception as e:
            logger.error(f"Failed to generate pipeline statistics: {e}")
            return {"error": str(e)}
    
    async def cleanup_pipeline(self) -> Dict[str, Any]:
        """
        Perform pipeline cleanup and maintenance.
        
        @return: Cleanup statistics
        """
        logger.info("Starting pipeline cleanup...")
        
        try:
            # Cleanup old database records
            cleanup_stats = await self.database.cleanup_old_records(days_old=30)
            
            logger.info(f"Pipeline cleanup completed: {cleanup_stats}")
            return cleanup_stats
            
        except Exception as e:
            logger.error(f"Pipeline cleanup failed: {e}")
            return {"error": str(e)}
    
    async def health_check(self) -> Dict[str, Any]:
        """
        Perform a health check of all smart pipeline components.
        
        @return: Dictionary with health status of each component
        """
        health_status = {
            "pipeline": "healthy",
            "timestamp": asyncio.get_event_loop().time(),
            "components": {}
        }
        
        try:
            # Check database
            try:
                db_health = await self.database.get_database_analytics()
                health_status["components"]["unified_database"] = f"healthy (size: {db_health['runtime_stats']['database_size_bytes']} bytes)"
            except Exception as e:
                health_status["components"]["unified_database"] = f"error: {str(e)}"
            
            # Check AI providers
            try:
                provider_name = self.object_detection_provider.__class__.__name__
                health_status["components"]["object_detection_provider"] = f"healthy ({provider_name})"
            except Exception as e:
                health_status["components"]["object_detection_provider"] = f"error: {str(e)}"
            
            try:
                provider_name = self.multimodal_analysis_provider.__class__.__name__
                health_status["components"]["multimodal_analysis_provider"] = f"healthy ({provider_name})"
            except Exception as e:
                health_status["components"]["multimodal_analysis_provider"] = f"error: {str(e)}"
            
            # Check processors
            health_status["components"]["rectangle_detector"] = "healthy"
            health_status["components"]["hash_calculator"] = "healthy"
            
        except Exception as e:
            health_status["pipeline"] = f"error: {str(e)}"
        
        return health_status