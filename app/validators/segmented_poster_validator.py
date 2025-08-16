"""
Segmented Poster Validation Module

This module implements CPU-based validation for individual segmented poster images,
providing quality validation, perceptual hashing, duplicate detection, and image
enhancement optimized for poster content before expensive LLM analysis.

@author: AI Assistant
@version: 1.0.0
@since: 2024-12
"""

import cv2
import numpy as np
import hashlib
import imagehash
from PIL import Image
from typing import Dict, Any, Optional, Tuple, Callable
import logging
import asyncio
import time
from functools import wraps
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ValidationConfig:
    """
    Immutable configuration for segmented poster validation.
    
    @ivar MIN_POSTER_SIZE: Minimum width/height in pixels
    @ivar MAX_POSTER_SIZE: Maximum dimension in pixels  
    @ivar MIN_ASPECT_RATIO: Minimum width/height ratio
    @ivar MAX_ASPECT_RATIO: Maximum width/height ratio
    @ivar BLUR_THRESHOLD: Minimum Laplacian variance for sharpness
    @ivar CONTRAST_THRESHOLD: Minimum pixel intensity range
    @ivar MIN_TEXT_DENSITY_SCORE: Minimum text density for poster validation
    @ivar POSTER_PHASH_TOLERANCE: Hamming distance tolerance for duplicates
    @ivar HASH_SIZE: Perceptual hash matrix size (NxN)
    @ivar ENABLE_ENHANCEMENT: Whether to apply image enhancement
    @ivar TARGET_POSTER_SIZE: Normalize posters to this max dimension
    @ivar VALIDATION_TIMEOUT: Maximum validation time in seconds
    @ivar LOG_DETAILED_METRICS: Enable detailed metric logging
    """
    MIN_POSTER_SIZE: int = 200
    MAX_POSTER_SIZE: int = 4000
    MIN_ASPECT_RATIO: float = 0.3
    MAX_ASPECT_RATIO: float = 3.0
    BLUR_THRESHOLD: float = 80.0
    CONTRAST_THRESHOLD: int = 40
    MIN_TEXT_DENSITY_SCORE: float = 0.2
    POSTER_PHASH_TOLERANCE: int = 3
    HASH_SIZE: int = 8
    ENABLE_ENHANCEMENT: bool = True
    TARGET_POSTER_SIZE: int = 1024
    VALIDATION_TIMEOUT: float = 30.0
    LOG_DETAILED_METRICS: bool = False


@dataclass(frozen=True)
class ValidationResult:
    """
    Immutable validation result for a segmented poster.
    
    @ivar is_valid: Whether poster passed all validation checks
    @ivar enhanced_image: Enhanced image array or None if not enhanced
    @ivar perceptual_hash: Calculated perceptual hash string
    @ivar is_duplicate: Whether poster is a duplicate of existing one
    @ivar quality_metrics: Dictionary of calculated quality metrics
    @ivar validation_step_failed: Name of step that failed, or None
    @ivar processing_metadata: Additional processing information
    @ivar validation_time_ms: Time taken for validation in milliseconds
    """
    is_valid: bool
    enhanced_image: Optional[np.ndarray]
    perceptual_hash: str
    is_duplicate: bool
    quality_metrics: Dict[str, Any]
    validation_step_failed: Optional[str]
    processing_metadata: Dict[str, Any]
    validation_time_ms: float


def measure_time(func: Callable) -> Callable:
    """
    Decorator to measure function execution time.
    
    @param func: Function to measure
    @return: Decorated function with timing
    """
    @wraps(func)
    async def async_wrapper(*args, **kwargs):
        start_time = time.perf_counter()
        result = await func(*args, **kwargs)
        end_time = time.perf_counter()
        execution_time_ms = (end_time - start_time) * 1000
        logger.debug(f"{func.__name__} executed in {execution_time_ms:.2f}ms")
        return result
    
    @wraps(func)
    def sync_wrapper(*args, **kwargs):
        start_time = time.perf_counter()
        result = func(*args, **kwargs)
        end_time = time.perf_counter()
        execution_time_ms = (end_time - start_time) * 1000
        logger.debug(f"{func.__name__} executed in {execution_time_ms:.2f}ms")
        return result
    
    return async_wrapper if asyncio.iscoroutinefunction(func) else sync_wrapper


class SegmentedPosterValidator:
    """
    CPU-based validation pipeline for individual segmented poster images.
    
    This validator implements comprehensive quality validation, perceptual hashing,
    duplicate detection, and image enhancement specifically optimized for poster
    content before expensive LLM analysis.
    
    Validation Pipeline:
    1. Basic quality validation (size, aspect ratio, blur, contrast)
    2. Perceptual hash calculation and duplicate detection
    3. Image enhancement for OCR optimization  
    4. Text density validation
    5. Metadata collection and storage
    
    @ivar config: Immutable validation configuration
    @ivar hash_database: Database for storing and querying poster hashes
    @ivar _validation_stats: Runtime validation statistics
    """
    
    def __init__(self, 
                 hash_database: 'SegmentedHashDatabase',
                 config: Optional[ValidationConfig] = None):
        """
        Initialize segmented poster validator.
        
        @param hash_database: Database for poster hash storage and queries
        @param config: Validation configuration (uses defaults if None)
        """
        self.config = config or ValidationConfig()
        self.hash_database = hash_database
        self._validation_stats = {
            "total_validated": 0,
            "passed_validation": 0,
            "failed_validation": 0,
            "duplicates_found": 0,
            "enhanced_images": 0
        }
        
        logger.info("SegmentedPosterValidator initialized with configuration")
        if self.config.LOG_DETAILED_METRICS:
            logger.debug(f"Validation config: {self.config}")
    
    @measure_time
    async def validate_segmented_poster(self, 
                                      poster_image: np.ndarray,
                                      source_metadata: Dict[str, Any]) -> ValidationResult:
        """
        Validate a single segmented poster image with comprehensive checks.
        
        @param poster_image: Segmented poster as numpy array (H, W, C)
        @param source_metadata: Metadata about source image and detection
        @return: Immutable validation result with all metrics
        
        @raise ValueError: If poster_image is invalid or empty
        @raise asyncio.TimeoutError: If validation exceeds timeout
        """
        start_time = time.perf_counter()
        
        try:
            # Input validation
            if poster_image is None:
                raise ValueError("poster_image cannot be None")
            
            if not hasattr(poster_image, 'shape') or len(poster_image.shape) == 0:
                raise ValueError("poster_image must be a valid numpy array")
            
            if poster_image.shape[0] == 0 or poster_image.shape[1] == 0:
                raise ValueError("poster_image cannot have zero dimensions")
            
            if len(poster_image.shape) not in [2, 3]:
                raise ValueError(f"Invalid image dimensions: {poster_image.shape}")
            
            # Apply validation timeout
            return await asyncio.wait_for(
                self._validate_poster_internal(poster_image, source_metadata, start_time),
                timeout=self.config.VALIDATION_TIMEOUT
            )
            
        except asyncio.TimeoutError:
            logger.error(f"Poster validation timed out after {self.config.VALIDATION_TIMEOUT}s")
            self._update_stats("failed_validation")
            return self._create_timeout_result(start_time)
        
        except Exception as e:
            logger.error(f"Unexpected error in poster validation: {e}")
            self._update_stats("failed_validation")
            return self._create_error_result(str(e), start_time)
    
    async def _validate_poster_internal(self, 
                                      poster_image: np.ndarray,
                                      source_metadata: Dict[str, Any],
                                      start_time: float) -> ValidationResult:
        """
        Internal validation pipeline implementation.
        
        @param poster_image: Poster image array
        @param source_metadata: Source metadata
        @param start_time: Validation start timestamp
        @return: Complete validation result
        """
        logger.debug(f"Starting validation for poster shape: {poster_image.shape}")
        
        quality_metrics = {}
        enhanced_image = None
        validation_step_failed = None
        
        # Step 1: Basic quality validation
        quality_result = self._validate_poster_quality(poster_image)
        quality_metrics.update(quality_result["metrics"])
        
        if not quality_result["is_valid"]:
            validation_step_failed = f"quality_check_{quality_result['failed_check']}"
            logger.debug(f"Poster failed quality validation: {quality_result['reason']}")
            return self._create_failed_result(
                validation_step_failed, quality_metrics, start_time
            )
        
        # Step 2: Calculate perceptual hash
        try:
            perceptual_hash = self._calculate_poster_phash(poster_image)
            quality_metrics["perceptual_hash"] = perceptual_hash
        except Exception as e:
            logger.error(f"Failed to calculate perceptual hash: {e}")
            validation_step_failed = "hash_calculation"
            return self._create_failed_result(
                validation_step_failed, quality_metrics, start_time
            )
        
        # Step 3: Check for duplicates
        is_duplicate = await self._check_duplicate_poster(
            perceptual_hash, source_metadata
        )
        
        if is_duplicate:
            logger.info(f"Duplicate poster detected: {perceptual_hash[:12]}...")
            self._update_stats("duplicates_found")
            # Note: duplicates are still considered valid but flagged
        
        # Step 4: Image enhancement (if enabled and not duplicate)
        if self.config.ENABLE_ENHANCEMENT and not is_duplicate:
            try:
                enhanced_image = self._enhance_poster_image(poster_image)
                self._update_stats("enhanced_images")
                logger.debug("Applied poster enhancement")
            except Exception as e:
                logger.warning(f"Image enhancement failed, using original: {e}")
                enhanced_image = poster_image
        else:
            enhanced_image = poster_image
        
        # Step 5: Text density validation
        text_density_score = self._calculate_text_density(enhanced_image or poster_image)
        quality_metrics["text_density_score"] = text_density_score
        
        if text_density_score < self.config.MIN_TEXT_DENSITY_SCORE:
            validation_step_failed = "text_density"
            logger.debug(f"Poster failed text density check: {text_density_score}")
            return self._create_failed_result(
                validation_step_failed, quality_metrics, start_time
            )
        
        # Step 6: Store hash in database (if valid and not duplicate)
        if not is_duplicate:
            await self._store_poster_hash(perceptual_hash, source_metadata, quality_metrics)
        
        # Success - create final result
        self._update_stats("passed_validation")
        
        processing_metadata = {
            "source_image_hash": source_metadata.get("source_image_hash"),
            "detection_confidence": source_metadata.get("detection_confidence"),
            "poster_index": source_metadata.get("poster_index"),
            "enhancement_applied": enhanced_image is not None,
            "validation_timestamp": time.time()
        }
        
        validation_time_ms = (time.perf_counter() - start_time) * 1000
        
        logger.info(f"Poster validation passed in {validation_time_ms:.2f}ms")
        
        return ValidationResult(
            is_valid=True,
            enhanced_image=enhanced_image,
            perceptual_hash=perceptual_hash,
            is_duplicate=is_duplicate,
            quality_metrics=quality_metrics,
            validation_step_failed=None,
            processing_metadata=processing_metadata,
            validation_time_ms=validation_time_ms
        )
    
    @measure_time
    def _validate_poster_quality(self, image: np.ndarray) -> Dict[str, Any]:
        """
        Validate poster image quality with multiple checks.
        
        @param image: Input poster image
        @return: Dictionary with validation results and metrics
        """
        metrics = {}
        
        # Size validation
        height, width = image.shape[:2]
        metrics["width"] = width
        metrics["height"] = height
        
        if min(width, height) < self.config.MIN_POSTER_SIZE:
            return {
                "is_valid": False,
                "reason": f"Poster too small: {width}x{height}",
                "failed_check": "size",
                "metrics": metrics
            }
        
        if max(width, height) > self.config.MAX_POSTER_SIZE:
            return {
                "is_valid": False,
                "reason": f"Poster too large: {width}x{height}",
                "failed_check": "size", 
                "metrics": metrics
            }
        
        # Aspect ratio validation
        aspect_ratio = width / height
        metrics["aspect_ratio"] = aspect_ratio
        
        if aspect_ratio < self.config.MIN_ASPECT_RATIO or aspect_ratio > self.config.MAX_ASPECT_RATIO:
            return {
                "is_valid": False,
                "reason": f"Invalid aspect ratio: {aspect_ratio:.2f}",
                "failed_check": "aspect_ratio",
                "metrics": metrics
            }
        
        # Convert to grayscale for blur/contrast checks
        if len(image.shape) == 3:
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        else:
            gray = image
        
        # Blur detection using Laplacian variance
        blur_score = cv2.Laplacian(gray, cv2.CV_64F).var()
        metrics["blur_score"] = blur_score
        
        if blur_score < self.config.BLUR_THRESHOLD:
            return {
                "is_valid": False,
                "reason": f"Image too blurry: {blur_score:.2f}",
                "failed_check": "blur",
                "metrics": metrics
            }
        
        # Contrast validation
        contrast = np.max(gray) - np.min(gray)  # Use np.max/min to get scalar values
        metrics["contrast"] = int(contrast)
        
        if contrast < self.config.CONTRAST_THRESHOLD:
            return {
                "is_valid": False,
                "reason": f"Insufficient contrast: {contrast}",
                "failed_check": "contrast",
                "metrics": metrics
            }
        
        return {
            "is_valid": True,
            "reason": "Passed all quality checks",
            "failed_check": None,
            "metrics": metrics
        }
    
    @measure_time
    def _calculate_poster_phash(self, image: np.ndarray) -> str:
        """
        Calculate perceptual hash optimized for poster content.
        
        @param image: Input poster image
        @return: Perceptual hash as hexadecimal string
        
        @raise ValueError: If image cannot be processed for hashing
        """
        try:
            # Normalize image size for consistent hashing
            height, width = image.shape[:2]
            max_dim = max(height, width)
            
            if max_dim > self.config.TARGET_POSTER_SIZE:
                scale = self.config.TARGET_POSTER_SIZE / max_dim
                new_width = int(width * scale)
                new_height = int(height * scale)
                image = cv2.resize(image, (new_width, new_height), interpolation=cv2.INTER_AREA)
            
            # Convert to PIL Image for imagehash
            if len(image.shape) == 3:
                # Convert BGR to RGB for PIL
                pil_image = Image.fromarray(cv2.cvtColor(image, cv2.COLOR_BGR2RGB))
            else:
                pil_image = Image.fromarray(image)
            
            # Calculate perceptual hash with specified size
            phash = imagehash.phash(pil_image, hash_size=self.config.HASH_SIZE)
            
            if self.config.LOG_DETAILED_METRICS:
                logger.debug(f"Calculated pHash: {phash} for image shape: {image.shape}")
            
            return str(phash)
            
        except Exception as e:
            logger.error(f"Error calculating perceptual hash: {e}")
            raise ValueError(f"Failed to calculate perceptual hash: {e}")
    
    @measure_time
    async def _check_duplicate_poster(self, 
                                    poster_hash: str,
                                    source_metadata: Dict[str, Any]) -> bool:
        """
        Check if poster is a duplicate using hash database.
        
        @param poster_hash: Perceptual hash to check
        @param source_metadata: Source image metadata
        @return: True if duplicate found, False otherwise
        """
        try:
            similar_posters = await self.hash_database.find_similar_poster_segments(
                poster_hash, self.config.POSTER_PHASH_TOLERANCE
            )
            
            if similar_posters:
                min_distance = min(p['distance'] for p in similar_posters)
                logger.debug(f"Similar poster found with distance: {min_distance}")
                return True
            
            return False
            
        except Exception as e:
            logger.error(f"Error checking duplicate poster: {e}")
            # On error, assume not duplicate to avoid false positives
            return False
    
    @measure_time
    def _enhance_poster_image(self, image: np.ndarray) -> np.ndarray:
        """
        Apply poster-specific image enhancements for better OCR performance.
        
        @param image: Original poster image
        @return: Enhanced poster image
        """
        try:
            enhanced = image.copy()
            
            # Convert to grayscale if needed for processing
            if len(enhanced.shape) == 3:
                gray = cv2.cvtColor(enhanced, cv2.COLOR_BGR2GRAY)
            else:
                gray = enhanced
            
            # Apply adaptive histogram equalization for better contrast
            clahe = cv2.createCLAHE(clipLimit=3.0, tileGridSize=(8, 8))
            enhanced_gray = clahe.apply(gray)
            
            # Noise reduction while preserving text edges
            denoised = cv2.bilateralFilter(enhanced_gray, 9, 75, 75)
            
            # Sharpening for text clarity
            kernel_sharpening = np.array([[-1,-1,-1], 
                                        [-1, 9,-1],
                                        [-1,-1,-1]])
            sharpened = cv2.filter2D(denoised, -1, kernel_sharpening)
            
            # Convert back to original format if needed
            if len(image.shape) == 3:
                enhanced = cv2.cvtColor(sharpened, cv2.COLOR_GRAY2BGR)
            else:
                enhanced = sharpened
            
            logger.debug("Applied poster enhancement pipeline")
            return enhanced
            
        except Exception as e:
            logger.error(f"Error in poster enhancement: {e}")
            return image
    
    @measure_time  
    def _calculate_text_density(self, image: np.ndarray) -> float:
        """
        Calculate text density score for poster content validation.
        
        @param image: Input poster image
        @return: Text density score between 0.0 and 1.0
        """
        try:
            # Convert to grayscale if needed
            if len(image.shape) == 3:
                gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
            else:
                gray = image
            
            # Apply adaptive thresholding to highlight text
            binary = cv2.adaptiveThreshold(
                gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 11, 2
            )
            
            # Find contours as proxy for text elements
            contours, _ = cv2.findContours(binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            
            # Filter contours by size to focus on text-like elements
            text_contours = []
            image_area = gray.shape[0] * gray.shape[1]
            
            for contour in contours:
                area = cv2.contourArea(contour)
                # Ensure area is scalar, not array - fix numpy array comparison error
                area = float(np.asarray(area).item()) if hasattr(area, 'item') else float(area)
                # Filter out very small noise and very large background elements
                if 10 < area < image_area * 0.1:
                    text_contours.append(contour)
            
            # Calculate text density based on contour count and coverage
            # Fix numpy array error: ensure contour areas are scalars
            total_contour_area = sum(float(np.asarray(cv2.contourArea(c)).item()) for c in text_contours)
            text_coverage = float(total_contour_area / image_area)  # Ensure scalar
            contour_density = float(len(text_contours) / 1000.0)  # Normalize to reasonable scale
            
            # Combine coverage and density for final score - ensure all operations are scalar
            combined_score = float(text_coverage * 2 + contour_density)
            text_density_score = min(1.0, combined_score)
            
            if self.config.LOG_DETAILED_METRICS:
                logger.debug(f"Text density: {text_density_score:.3f} "
                           f"(contours: {len(text_contours)}, coverage: {text_coverage:.3f})")
            
            return text_density_score
            
        except Exception as e:
            logger.error(f"Error calculating text density: {e}")
            return 0.0
    
    async def _store_poster_hash(self, 
                               poster_hash: str,
                               source_metadata: Dict[str, Any], 
                               quality_metrics: Dict[str, Any]) -> None:
        """
        Store poster hash in database with metadata.
        
        @param poster_hash: Perceptual hash to store
        @param source_metadata: Source image metadata
        @param quality_metrics: Quality validation metrics
        """
        try:
            await self.hash_database.store_segmented_poster_hash(
                poster_hash=poster_hash,
                source_image_hash=source_metadata.get("source_image_hash"),
                detection_metadata={
                    **source_metadata,
                    **quality_metrics,
                    "validation_timestamp": time.time()
                }
            )
            
            logger.debug(f"Stored poster hash: {poster_hash[:12]}...")
            
        except Exception as e:
            logger.error(f"Failed to store poster hash: {e}")
            # Don't fail validation if storage fails
    
    def _update_stats(self, stat_name: str) -> None:
        """
        Update internal validation statistics.
        
        @param stat_name: Name of statistic to increment
        """
        if stat_name in self._validation_stats:
            self._validation_stats[stat_name] += 1
            self._validation_stats["total_validated"] += 1
    
    def _create_failed_result(self, 
                            step_failed: str,
                            metrics: Dict[str, Any],
                            start_time: float) -> ValidationResult:
        """
        Create validation result for failed validation.
        
        @param step_failed: Name of validation step that failed
        @param metrics: Collected quality metrics
        @param start_time: Validation start time
        @return: Failed validation result
        """
        self._update_stats("failed_validation")
        
        return ValidationResult(
            is_valid=False,
            enhanced_image=None,
            perceptual_hash="",
            is_duplicate=False,
            quality_metrics=metrics,
            validation_step_failed=step_failed,
            processing_metadata={},
            validation_time_ms=(time.perf_counter() - start_time) * 1000
        )
    
    def _create_timeout_result(self, start_time: float) -> ValidationResult:
        """
        Create validation result for timeout.
        
        @param start_time: Validation start time
        @return: Timeout validation result
        """
        return ValidationResult(
            is_valid=False,
            enhanced_image=None,
            perceptual_hash="",
            is_duplicate=False,
            quality_metrics={"error": "validation_timeout"},
            validation_step_failed="timeout",
            processing_metadata={},
            validation_time_ms=(time.perf_counter() - start_time) * 1000
        )
    
    def _create_error_result(self, error_message: str, start_time: float) -> ValidationResult:
        """
        Create validation result for unexpected error.
        
        @param error_message: Error description
        @param start_time: Validation start time
        @return: Error validation result
        """
        return ValidationResult(
            is_valid=False,
            enhanced_image=None,
            perceptual_hash="",
            is_duplicate=False,
            quality_metrics={"error": error_message},
            validation_step_failed="unexpected_error",
            processing_metadata={},
            validation_time_ms=(time.perf_counter() - start_time) * 1000
        )
    
    def get_validation_stats(self) -> Dict[str, Any]:
        """
        Get current validation statistics.
        
        @return: Dictionary with validation statistics
        """
        stats = self._validation_stats.copy()
        
        if stats["total_validated"] > 0:
            stats["success_rate"] = stats["passed_validation"] / stats["total_validated"]
            stats["duplicate_rate"] = stats["duplicates_found"] / stats["total_validated"]
            stats["enhancement_rate"] = stats["enhanced_images"] / stats["total_validated"]
        else:
            stats["success_rate"] = 0.0
            stats["duplicate_rate"] = 0.0
            stats["enhancement_rate"] = 0.0
        
        return stats
    
    def get_processor_config(self) -> ValidationConfig:
        """
        Get current validation configuration.
        
        @return: Immutable validation configuration
        """
        return self.config
