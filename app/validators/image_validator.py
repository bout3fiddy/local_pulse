"""
Image Pre-processing & Validation Pipeline

This module implements a sequential, multi-stage validation "gate" that runs on CPU
to efficiently reject low-quality or irrelevant images before they reach expensive
GPU-based AI models.

The pipeline follows fail-fast logic and comprehensive logging principles.
"""

import os
import cv2
import numpy as np
import hashlib
import imagehash
from PIL import Image, ExifTags
from typing import Dict, Any, Optional, Tuple, List
import logging

logger = logging.getLogger(__name__)


class ImageValidator:
    """
    CPU-based image validation pipeline with fail-fast logic.
    
    This validator implements a 6-step validation process:
    0. Initial setup and normalization
    1. Duplicate check (SHA-256 + perceptual hash)
    2. EXIF data analysis
    3. Aspect ratio check
    4. Blur detection
    5. Contrast check
    6. Content heuristics (text-like features)
    
    All validation steps are configurable and follow fail-fast principles.
    """
    
    # Configuration dictionary - all thresholds defined here
    DEFAULT_CONFIG = {
        # Step 0: Normalization
        "MAX_DIMENSION": 1920,  # Maximum image dimension before resizing
        
        # Step 1: Duplicate detection
        "PHASH_TOLERANCE": 5,  # Hamming distance threshold for perceptual hash
        
        # Step 2: EXIF analysis
        "EDITING_SOFTWARE_DENYLIST": [
            'Adobe Photoshop', 'Instagram', 'Canva', 'GIMP', 'Lightroom',
            'Snapseed', 'VSCO', 'Facetune', 'PicsArt', 'PhotoDirector'
        ],
        
        # Step 3: Aspect ratio
        "MIN_ASPECT_RATIO": 0.4,  # Minimum width/height ratio
        "MAX_ASPECT_RATIO": 2.5,  # Maximum width/height ratio
        
        # Step 4: Blur detection
        "BLUR_THRESHOLD": 100.0,  # Minimum Laplacian variance
        
        # Step 5: Contrast check
        "CONTRAST_THRESHOLD": 50,  # Minimum pixel intensity range
        
        # Step 6: Content heuristics
        "MIN_CONTOUR_COUNT": 50,  # Minimum contours for text-like content
        
        # Additional settings
        "ENABLE_DUPLICATE_CHECK": True,  # Can disable for testing
        "LOG_DETAILED_METRICS": True,   # Log detailed measurements
    }
    
    def __init__(self, config: Optional[Dict[str, Any]] = None, hash_database: Optional[Any] = None):
        """
        Initialize the image validator.
        
        Args:
            config: Configuration dictionary (uses DEFAULT_CONFIG if None)
            hash_database: Database interface for duplicate checking (optional)
        """
        self.config = {**self.DEFAULT_CONFIG, **(config or {})}
        self.hash_database = hash_database
        
        # Initialize statistics
        self.validation_stats = {
            "total_processed": 0,
            "passed": 0,
            "failed": 0,
            "failure_reasons": {}
        }
        
        logger.info("ImageValidator initialized with configuration")
        if self.config["LOG_DETAILED_METRICS"]:
            logger.debug(f"Configuration: {self.config}")
    
    def validate_image(self, image_path: str) -> Dict[str, Any]:
        """
        Main validation entry point. Executes all checks in sequence with fail-fast logic.
        
        Args:
            image_path: Path to the image file to validate
            
        Returns:
            Dictionary with validation result:
            {
                "is_valid": bool,
                "reason": str,
                "step_failed": str,
                "metrics": dict,
                "normalized_image_path": str (if valid)
            }
        """
        self.validation_stats["total_processed"] += 1
        
        try:
            logger.info(f"Starting validation for image: {os.path.basename(image_path)}")
            
            # Step 0: Initial setup and normalization
            logger.info("Step 0: Performing initial setup and normalization...")
            setup_result = self._initial_setup_and_normalization(image_path)
            
            if not setup_result["success"]:
                return self._create_failure_result("setup", setup_result["reason"], {})
            
            pil_image = setup_result["pil_image"]
            cv_image = setup_result["cv_image"]
            gray_image = setup_result["gray_image"]
            exif_data = setup_result["exif_data"]
            metrics = setup_result["metrics"]
            
            # Step 1: Duplicate check
            if self.config["ENABLE_DUPLICATE_CHECK"]:
                logger.info("Step 1: Checking for duplicates...")
                if not self._check_duplicates(image_path, gray_image, metrics):
                    return self._create_failure_result("duplicate", "Image is a duplicate", metrics)
            
            # Step 2: EXIF data analysis
            logger.info("Step 2: Analyzing EXIF data...")
            if not self._check_exif_data(exif_data, metrics):
                return self._create_failure_result("exif", "Image processed with editing software", metrics)
            
            # Step 3: Aspect ratio check
            logger.info("Step 3: Checking aspect ratio...")
            if not self._check_aspect_ratio(cv_image, metrics):
                return self._create_failure_result("aspect_ratio", "Invalid aspect ratio", metrics)
            
            # Step 4: Blur detection
            logger.info("Step 4: Detecting blur...")
            if not self._check_blur(gray_image, metrics):
                return self._create_failure_result("blur", "Image too blurry", metrics)
            
            # Step 5: Contrast check
            logger.info("Step 5: Checking contrast...")
            if not self._check_contrast(gray_image, metrics):
                return self._create_failure_result("contrast", "Insufficient contrast", metrics)
            
            # Step 6: Content heuristics
            logger.info("Step 6: Analyzing content heuristics...")
            if not self._check_content_heuristics(gray_image, metrics):
                return self._create_failure_result("content", "Insufficient text-like features", metrics)
            
            # All checks passed
            self.validation_stats["passed"] += 1
            logger.info(f"✅ Image validation PASSED: {os.path.basename(image_path)}")
            
            return {
                "is_valid": True,
                "reason": "All validation checks passed",
                "step_failed": None,
                "metrics": metrics,
                "pil_image": pil_image,
                "cv_image": cv_image,
                "gray_image": gray_image
            }
            
        except Exception as e:
            logger.error(f"Validation error for {image_path}: {e}")
            return self._create_failure_result("error", f"Validation error: {str(e)}", {})
    
    def _initial_setup_and_normalization(self, image_path: str) -> Dict[str, Any]:
        """
        Step 0: Initial setup and normalization.
        Loads image, extracts EXIF, resizes if needed, creates grayscale version.
        
        Args:
            image_path: Path to image file
            
        Returns:
            Dictionary with setup results
        """
        try:
            # Load image with Pillow for EXIF extraction
            pil_image = Image.open(image_path)
            
            # Extract EXIF data immediately
            exif_data = {}
            if hasattr(pil_image, '_getexif') and pil_image._getexif():
                exif_dict = pil_image._getexif()
                for tag_id, value in exif_dict.items():
                    tag = ExifTags.TAGS.get(tag_id, tag_id)
                    exif_data[tag] = value
            
            # Convert to OpenCV format (RGB to BGR)
            cv_image = cv2.cvtColor(np.array(pil_image), cv2.COLOR_RGB2BGR)
            original_height, original_width = cv_image.shape[:2]
            
            # Resize if needed
            max_dim = max(original_width, original_height)
            if max_dim > self.config["MAX_DIMENSION"]:
                scale = self.config["MAX_DIMENSION"] / max_dim
                new_width = int(original_width * scale)
                new_height = int(original_height * scale)
                cv_image = cv2.resize(cv_image, (new_width, new_height), interpolation=cv2.INTER_AREA)
                logger.info(f"Resized image from {original_width}x{original_height} to {new_width}x{new_height}")
            
            # Create grayscale version
            gray_image = cv2.cvtColor(cv_image, cv2.COLOR_BGR2GRAY)
            
            # Initialize metrics
            metrics = {
                "original_dimensions": (original_width, original_height),
                "processed_dimensions": cv_image.shape[:2][::-1],  # (width, height)
                "file_size_bytes": os.path.getsize(image_path),
                "has_exif": len(exif_data) > 0
            }
            
            logger.info(f"Setup completed - Original: {original_width}x{original_height}, "
                       f"Processed: {cv_image.shape[1]}x{cv_image.shape[0]}, "
                       f"EXIF tags: {len(exif_data)}")
            
            return {
                "success": True,
                "pil_image": pil_image,
                "cv_image": cv_image,
                "gray_image": gray_image,
                "exif_data": exif_data,
                "metrics": metrics
            }
            
        except Exception as e:
            logger.error(f"Setup failed: {e}")
            return {"success": False, "reason": f"Setup failed: {str(e)}"}
    
    def _check_duplicates(self, image_path: str, gray_image: np.ndarray, metrics: Dict[str, Any]) -> bool:
        """
        Step 1: Check for duplicate images using SHA-256 and perceptual hashing.
        
        Args:
            image_path: Original image file path
            gray_image: Grayscale version of normalized image
            metrics: Metrics dictionary to update
            
        Returns:
            True if image is not a duplicate, False if duplicate found
        """
        try:
            # Calculate SHA-256 hash of original file
            with open(image_path, 'rb') as f:
                file_content = f.read()
                sha256_hash = hashlib.sha256(file_content).hexdigest()
            
            # Calculate perceptual hash of normalized grayscale image
            pil_gray = Image.fromarray(gray_image)
            phash = str(imagehash.phash(pil_gray))
            
            metrics["sha256_hash"] = sha256_hash
            metrics["perceptual_hash"] = phash
            
            if self.config["LOG_DETAILED_METRICS"]:
                logger.debug(f"SHA-256: {sha256_hash[:16]}..., pHash: {phash}")
            
            # Check against database if available
            if self.hash_database:
                # Check SHA-256
                if self.hash_database.check_sha256_exists(sha256_hash):
                    logger.warning(f"❌ Duplicate check FAILED: Identical SHA-256 hash found")
                    return False
                
                # Check perceptual hash
                similar_hashes = self.hash_database.find_similar_phash(phash, self.config["PHASH_TOLERANCE"])
                if similar_hashes:
                    min_distance = min(similar_hashes, key=lambda x: x['distance'])['distance']
                    logger.warning(f"❌ Duplicate check FAILED: Similar pHash found (distance: {min_distance})")
                    return False
                
                # Don't store hashes yet - only store if events are generated
                # Hash data will be available in metrics for pipeline to decide
            
            logger.info(f"✅ Duplicate check PASSED: No duplicates found")
            return True
            
        except Exception as e:
            logger.error(f"Duplicate check error: {e}")
            # On error, assume not duplicate to avoid false positives
            return True
    
    def _check_exif_data(self, exif_data: Dict[str, Any], metrics: Dict[str, Any]) -> bool:
        """
        Step 2: Analyze EXIF data to reject edited images.
        
        Args:
            exif_data: Extracted EXIF data
            metrics: Metrics dictionary to update
            
        Returns:
            True if image passes EXIF check, False if edited software detected
        """
        try:
            software_tag = exif_data.get('Software', '')
            metrics["exif_software"] = software_tag
            
            if software_tag:
                # Check against deny-list (case-insensitive)
                software_lower = software_tag.lower()
                for denied_software in self.config["EDITING_SOFTWARE_DENYLIST"]:
                    if denied_software.lower() in software_lower:
                        logger.warning(f"❌ EXIF check FAILED: Editing software '{denied_software}' detected in '{software_tag}'")
                        return False
                
                logger.info(f"✅ EXIF check PASSED: Software '{software_tag}' not in deny-list")
            else:
                logger.info(f"✅ EXIF check PASSED: No software tag found")
            
            return True
            
        except Exception as e:
            logger.error(f"EXIF check error: {e}")
            # On error, assume valid to avoid false positives
            return True
    
    def _check_aspect_ratio(self, cv_image: np.ndarray, metrics: Dict[str, Any]) -> bool:
        """
        Step 3: Check aspect ratio to reject extreme dimensions.
        
        Args:
            cv_image: OpenCV image array
            metrics: Metrics dictionary to update
            
        Returns:
            True if aspect ratio is acceptable, False if too extreme
        """
        try:
            height, width = cv_image.shape[:2]
            aspect_ratio = width / height
            
            metrics["aspect_ratio"] = aspect_ratio
            metrics["dimensions"] = (width, height)
            
            min_ratio = self.config["MIN_ASPECT_RATIO"]
            max_ratio = self.config["MAX_ASPECT_RATIO"]
            
            if aspect_ratio < min_ratio or aspect_ratio > max_ratio:
                logger.warning(f"❌ Aspect ratio check FAILED: {aspect_ratio:.3f} outside range [{min_ratio}, {max_ratio}]")
                return False
            
            logger.info(f"✅ Aspect ratio check PASSED: {aspect_ratio:.3f} within valid range")
            return True
            
        except Exception as e:
            logger.error(f"Aspect ratio check error: {e}")
            return False
    
    def _check_blur(self, gray_image: np.ndarray, metrics: Dict[str, Any]) -> bool:
        """
        Step 4: Detect blur using Laplacian variance.
        
        Args:
            gray_image: Grayscale image array
            metrics: Metrics dictionary to update
            
        Returns:
            True if image is sharp enough, False if too blurry
        """
        try:
            # Calculate Laplacian variance
            laplacian = cv2.Laplacian(gray_image, cv2.CV_64F)
            blur_variance = laplacian.var()
            
            metrics["blur_variance"] = blur_variance
            
            threshold = self.config["BLUR_THRESHOLD"]
            
            if blur_variance < threshold:
                logger.warning(f"❌ Blur check FAILED: Variance {blur_variance:.2f} below threshold {threshold}")
                return False
            
            logger.info(f"✅ Blur check PASSED: Variance {blur_variance:.2f} above threshold {threshold}")
            return True
            
        except Exception as e:
            logger.error(f"Blur check error: {e}")
            return False
    
    def _check_contrast(self, gray_image: np.ndarray, metrics: Dict[str, Any]) -> bool:
        """
        Step 5: Check image contrast.
        
        Args:
            gray_image: Grayscale image array
            metrics: Metrics dictionary to update
            
        Returns:
            True if contrast is sufficient, False if too low
        """
        try:
            # Calculate contrast as pixel intensity range
            contrast = int(gray_image.max()) - int(gray_image.min())
            
            metrics["contrast"] = contrast
            metrics["min_intensity"] = int(gray_image.min())
            metrics["max_intensity"] = int(gray_image.max())
            
            threshold = self.config["CONTRAST_THRESHOLD"]
            
            if contrast < threshold:
                logger.warning(f"❌ Contrast check FAILED: {contrast} below threshold {threshold}")
                return False
            
            logger.info(f"✅ Contrast check PASSED: {contrast} above threshold {threshold}")
            return True
            
        except Exception as e:
            logger.error(f"Contrast check error: {e}")
            return False
    
    def _check_content_heuristics(self, gray_image: np.ndarray, metrics: Dict[str, Any]) -> bool:
        """
        Step 6: Check for text-like content using contour analysis.
        
        Args:
            gray_image: Grayscale image array
            metrics: Metrics dictionary to update
            
        Returns:
            True if sufficient text-like features found, False otherwise
        """
        try:
            # Apply adaptive threshold to create binary image
            binary = cv2.adaptiveThreshold(
                gray_image, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, 
                cv2.THRESH_BINARY_INV, 11, 2
            )
            
            # Find contours
            contours, _ = cv2.findContours(binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            contour_count = len(contours)
            
            # Additional analysis
            if contours:
                contour_areas = [cv2.contourArea(c) for c in contours]
                avg_contour_area = np.mean(contour_areas)
                max_contour_area = max(contour_areas)
            else:
                avg_contour_area = 0
                max_contour_area = 0
            
            metrics["contour_count"] = contour_count
            metrics["avg_contour_area"] = avg_contour_area
            metrics["max_contour_area"] = max_contour_area
            
            threshold = self.config["MIN_CONTOUR_COUNT"]
            
            if contour_count < threshold:
                logger.warning(f"❌ Content check FAILED: {contour_count} contours below threshold {threshold}")
                return False
            
            logger.info(f"✅ Content check PASSED: {contour_count} contours above threshold {threshold}")
            return True
            
        except Exception as e:
            logger.error(f"Content check error: {e}")
            return False
    
    def _create_failure_result(self, step: str, reason: str, metrics: Dict[str, Any]) -> Dict[str, Any]:
        """
        Create a standardized failure result.
        
        Args:
            step: The step that failed
            reason: Reason for failure
            metrics: Current metrics
            
        Returns:
            Failure result dictionary
        """
        self.validation_stats["failed"] += 1
        
        # Track failure reasons
        if reason not in self.validation_stats["failure_reasons"]:
            self.validation_stats["failure_reasons"][reason] = 0
        self.validation_stats["failure_reasons"][reason] += 1
        
        logger.warning(f"❌ Image validation FAILED at step '{step}': {reason}")
        
        return {
            "is_valid": False,
            "reason": reason,
            "step_failed": step,
            "metrics": metrics,
            "pil_image": None,
            "cv_image": None,
            "gray_image": None
        }
    
    def get_validation_stats(self) -> Dict[str, Any]:
        """
        Get validation statistics.
        
        Returns:
            Dictionary with validation statistics
        """
        total = self.validation_stats["total_processed"]
        return {
            **self.validation_stats,
            "success_rate": self.validation_stats["passed"] / total if total > 0 else 0.0,
            "failure_rate": self.validation_stats["failed"] / total if total > 0 else 0.0
        }
    
    def get_config(self) -> Dict[str, Any]:
        """
        Get current configuration.
        
        Returns:
            Configuration dictionary
        """
        return self.config.copy()
    
    def update_config(self, new_config: Dict[str, Any]) -> None:
        """
        Update configuration parameters.
        
        Args:
            new_config: Dictionary with new configuration values
        """
        self.config.update(new_config)
        logger.info(f"Configuration updated: {new_config}")
    
    def reset_stats(self) -> None:
        """Reset validation statistics."""
        self.validation_stats = {
            "total_processed": 0,
            "passed": 0,
            "failed": 0,
            "failure_reasons": {}
        }
        logger.info("Validation statistics reset")
