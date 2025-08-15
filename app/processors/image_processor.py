"""
Image Processing Module

This module handles image preprocessing and perspective correction using OpenCV.
It provides functionality to correct skewed poster images and enhance them for better OCR results.
"""

import cv2
import numpy as np
from typing import Optional, Tuple, List
import logging

logger = logging.getLogger(__name__)


class ImageProcessor:
    """
    Handles image preprocessing and perspective correction.
    
    This class provides functionality to:
    1. Correct perspective distortion in poster images
    2. Enhance images for better OCR performance
    3. Apply various image processing techniques
    4. Handle edge cases and fallbacks
    """
    
    def __init__(self, 
                 blur_kernel_size: int = 5,
                 canny_low_threshold: int = 50,
                 canny_high_threshold: int = 150,
                 contour_epsilon_factor: float = 0.02):
        """
        Initialize the image processor.
        
        Args:
            blur_kernel_size: Size of Gaussian blur kernel
            canny_low_threshold: Lower threshold for Canny edge detection
            canny_high_threshold: Upper threshold for Canny edge detection
            contour_epsilon_factor: Factor for contour approximation
        """
        self.blur_kernel_size = blur_kernel_size
        self.canny_low_threshold = canny_low_threshold
        self.canny_high_threshold = canny_high_threshold
        self.contour_epsilon_factor = contour_epsilon_factor
        
    def correct_perspective(self, image: np.ndarray) -> np.ndarray:
        """
        Correct perspective distortion in a poster image.
        
        Args:
            image: Input poster image as numpy array
            
        Returns:
            Perspective-corrected image
        """
        try:
            # Find document corners
            corners = self._find_document_corners(image)
            
            if corners is not None and len(corners) == 4:
                # Apply perspective correction
                corrected = self._apply_perspective_transform(image, corners)
                if corrected is not None:
                    logger.info("Successfully applied perspective correction")
                    return corrected
            
            logger.info("No perspective correction applied, returning original image")
            return image
            
        except Exception as e:
            logger.error(f"Error in perspective correction: {e}")
            return image
    
    def enhance_for_ocr(self, image: np.ndarray) -> np.ndarray:
        """
        Enhance image for better OCR performance.
        
        Args:
            image: Input image as numpy array
            
        Returns:
            Enhanced image optimized for OCR
        """
        try:
            # Convert to grayscale if needed
            if len(image.shape) == 3:
                gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
            else:
                gray = image.copy()
            
            # Apply Gaussian blur to reduce noise
            blurred = cv2.GaussianBlur(gray, (3, 3), 0)
            
            # Apply adaptive thresholding for better text contrast
            enhanced = cv2.adaptiveThreshold(
                blurred, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 11, 2
            )
            
            # Apply morphological operations to clean up text
            kernel = np.ones((1, 1), np.uint8)
            cleaned = cv2.morphologyEx(enhanced, cv2.MORPH_CLOSE, kernel)
            
            logger.info("Successfully enhanced image for OCR")
            return cleaned
            
        except Exception as e:
            logger.error(f"Error in OCR enhancement: {e}")
            return image
    
    def _find_document_corners(self, image: np.ndarray) -> Optional[np.ndarray]:
        """
        Find the corners of a document/poster using Shi-Tomasi corner detection.
        Following hybrid pipeline specification: use cv2.goodFeaturesToTrack to find
        strong corners, then select the four points that form the largest quadrilateral.
        
        Args:
            image: Input image
            
        Returns:
            Array of 4 corner points or None if not found
        """
        try:
            # Convert to grayscale
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
            
            # Apply Gaussian blur to reduce noise
            blurred = cv2.GaussianBlur(gray, (self.blur_kernel_size, self.blur_kernel_size), 0)
            
            # Use Shi-Tomasi corner detector to find strong corners
            corners = cv2.goodFeaturesToTrack(
                blurred,
                maxCorners=50,  # Find up to 50 corners
                qualityLevel=0.01,
                minDistance=30,
                useHarrisDetector=False,
                k=0.04
            )
            
            if corners is None or len(corners) < 4:
                logger.debug("Not enough corners found, falling back to contour method")
                return self._find_corners_by_contour(image)
            
            # Convert corners to the right format
            corners = corners.reshape(-1, 2)
            
            # Find the four corners that form the largest quadrilateral
            quad_corners = self._select_quadrilateral_corners(corners)
            
            if quad_corners is not None:
                logger.debug(f"Found quadrilateral corners using Shi-Tomasi detector")
                return quad_corners
            
            # Fallback to contour method
            logger.debug("Could not form quadrilateral from corners, falling back to contour method")
            return self._find_corners_by_contour(image)
            
        except Exception as e:
            logger.error(f"Error finding document corners: {e}")
            return None
    
    def _find_corners_by_contour(self, image: np.ndarray) -> Optional[np.ndarray]:
        """
        Fallback method to find corners using contour detection.
        
        Args:
            image: Input image
            
        Returns:
            Array of 4 corner points or None if not found
        """
        try:
            # Convert to grayscale
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
            
            # Apply Gaussian blur
            blurred = cv2.GaussianBlur(gray, (self.blur_kernel_size, self.blur_kernel_size), 0)
            
            # Edge detection
            edges = cv2.Canny(blurred, self.canny_low_threshold, self.canny_high_threshold, apertureSize=3)
            
            # Find contours
            contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            
            if not contours:
                return None
            
            # Find the largest contour (assumed to be the document)
            largest_contour = max(contours, key=cv2.contourArea)
            
            # Approximate the contour to a polygon
            epsilon = self.contour_epsilon_factor * cv2.arcLength(largest_contour, True)
            approx = cv2.approxPolyDP(largest_contour, epsilon, True)
            
            # If we have 4 points, we found a quadrilateral
            if len(approx) == 4:
                return approx.reshape(4, 2).astype(np.float32)
            
            return None
            
        except Exception as e:
            logger.error(f"Error in contour-based corner detection: {e}")
            return None
    
    def _select_quadrilateral_corners(self, corners: np.ndarray) -> Optional[np.ndarray]:
        """
        Select 4 corners from detected corners that form the largest quadrilateral.
        
        Args:
            corners: Array of detected corner points
            
        Returns:
            Array of 4 corner points forming the largest quadrilateral or None
        """
        try:
            if len(corners) < 4:
                return None
            
            # Find the convex hull of all corners
            hull_indices = cv2.convexHull(corners, returnPoints=False)
            hull_points = corners[hull_indices.flatten()]
            
            if len(hull_points) >= 4:
                # If we have exactly 4 points in the hull, use them
                if len(hull_points) == 4:
                    return hull_points.astype(np.float32)
                
                # If we have more than 4 points, approximate to a quadrilateral
                epsilon = 0.02 * cv2.arcLength(hull_points, True)
                approx = cv2.approxPolyDP(hull_points, epsilon, True)
                
                if len(approx) == 4:
                    return approx.reshape(4, 2).astype(np.float32)
                
                # If approximation doesn't give 4 points, select the 4 corner-most points
                return self._select_extreme_corners(hull_points)
            
            return None
            
        except Exception as e:
            logger.error(f"Error selecting quadrilateral corners: {e}")
            return None
    
    def _select_extreme_corners(self, points: np.ndarray) -> np.ndarray:
        """
        Select the 4 most extreme corners from a set of points.
        
        Args:
            points: Array of corner points
            
        Returns:
            Array of 4 extreme corner points
        """
        try:
            # Find extreme points
            top_left = points[np.argmin(points.sum(axis=1))]  # min(x + y)
            bottom_right = points[np.argmax(points.sum(axis=1))]  # max(x + y)
            top_right = points[np.argmin(points[:, 1] - points[:, 0])]  # min(y - x)
            bottom_left = points[np.argmax(points[:, 1] - points[:, 0])]  # max(y - x)
            
            return np.array([top_left, top_right, bottom_right, bottom_left], dtype=np.float32)
            
        except Exception as e:
            logger.error(f"Error selecting extreme corners: {e}")
            # Fallback: return first 4 points
            return points[:4].astype(np.float32)
    
    def _apply_perspective_transform(self, image: np.ndarray, corners: np.ndarray) -> Optional[np.ndarray]:
        """
        Apply perspective transformation to correct image distortion.
        
        Args:
            image: Original image
            corners: Array of 4 corner points
            
        Returns:
            Perspective-corrected image or None if failed
        """
        try:
            # Sort corners to get consistent order
            rect = self._order_corners(corners)
            
            # Calculate dimensions of the corrected image
            width, height = self._calculate_output_dimensions(rect)
            
            # Define destination points for a standard rectangular output (800x1200 as per spec)
            target_width, target_height = 800, 1200
            dst = np.array([
                [0, 0],
                [target_width - 1, 0],
                [target_width - 1, target_height - 1],
                [0, target_height - 1]
            ], dtype=np.float32)
            
            # Calculate perspective transform matrix
            transform_matrix = cv2.getPerspectiveTransform(rect, dst)
            
            # Apply perspective transform with standard dimensions
            warped = cv2.warpPerspective(image, transform_matrix, (target_width, target_height))
            
            return warped
            
        except Exception as e:
            logger.error(f"Error applying perspective transform: {e}")
            return None
    
    def _order_corners(self, corners: np.ndarray) -> np.ndarray:
        """
        Order corner points in a consistent manner: top-left, top-right, bottom-right, bottom-left.
        
        Args:
            corners: Array of 4 corner points
            
        Returns:
            Ordered corner points
        """
        rect = np.zeros((4, 2), dtype=np.float32)
        
        # Calculate sums and differences
        s = corners.sum(axis=1)
        diff = np.diff(corners, axis=1)
        
        # Top-left point has smallest sum
        rect[0] = corners[np.argmin(s)]
        
        # Bottom-right point has largest sum
        rect[2] = corners[np.argmax(s)]
        
        # Top-right point has smallest difference
        rect[1] = corners[np.argmin(diff)]
        
        # Bottom-left point has largest difference
        rect[3] = corners[np.argmax(diff)]
        
        return rect
    
    def _calculate_output_dimensions(self, corners: np.ndarray) -> Tuple[int, int]:
        """
        Calculate the output dimensions for the corrected image.
        
        Args:
            corners: Ordered corner points
            
        Returns:
            Tuple of (width, height) for output image
        """
        # Calculate width based on top and bottom edges
        width_top = np.sqrt(((corners[1][0] - corners[0][0]) ** 2) + ((corners[1][1] - corners[0][1]) ** 2))
        width_bottom = np.sqrt(((corners[2][0] - corners[3][0]) ** 2) + ((corners[2][1] - corners[3][1]) ** 2))
        max_width = max(int(width_top), int(width_bottom))
        
        # Calculate height based on left and right edges
        height_left = np.sqrt(((corners[3][0] - corners[0][0]) ** 2) + ((corners[3][1] - corners[0][1]) ** 2))
        height_right = np.sqrt(((corners[2][0] - corners[1][0]) ** 2) + ((corners[2][1] - corners[1][1]) ** 2))
        max_height = max(int(height_left), int(height_right))
        
        return max_width, max_height
    
    def resize_image(self, image: np.ndarray, max_dimension: int = 2048) -> np.ndarray:
        """
        Resize image if it exceeds maximum dimensions while maintaining aspect ratio.
        
        Args:
            image: Input image
            max_dimension: Maximum allowed dimension
            
        Returns:
            Resized image
        """
        try:
            height, width = image.shape[:2]
            
            if max(height, width) <= max_dimension:
                return image
            
            # Calculate new dimensions
            if height > width:
                new_height = max_dimension
                new_width = int(width * max_dimension / height)
            else:
                new_width = max_dimension
                new_height = int(height * max_dimension / width)
            
            # Resize image
            resized = cv2.resize(image, (new_width, new_height), interpolation=cv2.INTER_AREA)
            logger.info(f"Resized image from {width}x{height} to {new_width}x{new_height}")
            
            return resized
            
        except Exception as e:
            logger.error(f"Error resizing image: {e}")
            return image
    
    def enhance_for_poster_analysis(self, image: np.ndarray) -> np.ndarray:
        """
        Enhanced processing specifically for poster content before LLM analysis.
        
        Applies poster-optimized enhancements:
        - Adaptive histogram equalization for better contrast
        - Noise reduction preserving text clarity  
        - Sharpening for OCR improvement
        - Size normalization for consistent processing
        
        Args:
            image: Input poster image as numpy array
            
        Returns:
            Enhanced poster image optimized for text analysis
        """
        try:
            enhanced = image.copy()
            
            # Convert to grayscale if needed for processing
            if len(enhanced.shape) == 3:
                gray = cv2.cvtColor(enhanced, cv2.COLOR_BGR2GRAY)
            else:
                gray = enhanced.copy()
            
            # Apply adaptive histogram equalization for better contrast
            # Using smaller tile size for poster content with fine details
            clahe = cv2.createCLAHE(clipLimit=2.5, tileGridSize=(6, 6))
            enhanced_gray = clahe.apply(gray)
            
            # Bilateral filtering for noise reduction while preserving text edges
            # Parameters optimized for text preservation
            denoised = cv2.bilateralFilter(enhanced_gray, 7, 50, 50)
            
            # Unsharp masking for text clarity enhancement
            gaussian_blur = cv2.GaussianBlur(denoised, (0, 0), 1.0)
            unsharp_mask = cv2.addWeighted(denoised, 1.5, gaussian_blur, -0.5, 0)
            
            # Additional sharpening kernel for text
            kernel_sharpening = np.array([[-1,-1,-1], 
                                        [-1, 9,-1],
                                        [-1,-1,-1]]) * 0.6  # Reduced intensity
            sharpened = cv2.filter2D(unsharp_mask, -1, kernel_sharpening)
            
            # Convert back to original format if needed
            if len(image.shape) == 3:
                enhanced = cv2.cvtColor(sharpened, cv2.COLOR_GRAY2BGR)
            else:
                enhanced = sharpened
            
            logger.debug("Applied poster enhancement pipeline for LLM analysis")
            return enhanced
            
        except Exception as e:
            logger.error(f"Error in poster enhancement: {e}")
            return image
    
    def calculate_text_density_score(self, image: np.ndarray) -> float:
        """
        Calculate a score indicating text density in the poster.
        
        This method estimates how much text-like content is present in the poster
        using edge detection, contour analysis, and geometric features typical
        of text regions.
        
        Args:
            image: Input poster image as numpy array
            
        Returns:
            Text density score between 0.0 (no text) and 1.0 (very text-heavy)
        """
        try:
            # Convert to grayscale if needed
            if len(image.shape) == 3:
                gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
            else:
                gray = image.copy()
            
            # Apply Gaussian blur to reduce noise
            blurred = cv2.GaussianBlur(gray, (3, 3), 0)
            
            # Edge detection to find text boundaries
            edges = cv2.Canny(blurred, 50, 150, apertureSize=3)
            
            # Morphological operations to connect text components
            kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
            dilated = cv2.dilate(edges, kernel, iterations=1)
            eroded = cv2.erode(dilated, kernel, iterations=1)
            
            # Find contours representing potential text regions
            contours, _ = cv2.findContours(eroded, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            
            if not contours:
                return 0.0
            
            image_area = gray.shape[0] * gray.shape[1]
            text_like_contours = []
            total_text_area = 0
            
            for contour in contours:
                area = cv2.contourArea(contour)
                
                # Filter by area - focus on text-sized elements
                if 25 < area < image_area * 0.05:  # Between 25 pixels and 5% of image
                    # Get bounding rectangle for aspect ratio analysis
                    x, y, w, h = cv2.boundingRect(contour)
                    aspect_ratio = w / h if h > 0 else 0
                    
                    # Text typically has certain aspect ratio ranges
                    # Words: usually wider than tall (AR > 1)
                    # Lines of text: much wider than tall (AR > 2)
                    # Individual characters: close to square or taller (AR 0.3-2)
                    if 0.2 < aspect_ratio < 8.0:  # Reasonable text aspect ratios
                        # Additional check: perimeter to area ratio (text has high P/A)
                        perimeter = cv2.arcLength(contour, True)
                        if perimeter > 0:
                            pa_ratio = perimeter * perimeter / (4 * np.pi * area)
                            # Text regions typically have higher perimeter-to-area ratios
                            if pa_ratio > 1.2:  # Indicates complex, text-like shape
                                text_like_contours.append(contour)
                                total_text_area += area
            
            # Calculate multiple density metrics
            contour_density = len(text_like_contours) / 200.0  # Normalize by expected max
            area_coverage = total_text_area / image_area
            
            # Edge density as additional indicator
            edge_pixels = np.sum(edges > 0)
            edge_density = edge_pixels / image_area
            
            # Combine metrics with weights optimized for poster content
            text_density_score = min(1.0, 
                0.4 * contour_density +      # Number of text-like regions
                0.4 * area_coverage * 10 +   # Coverage of text areas (amplified)
                0.2 * edge_density * 5       # Edge density (moderate weight)
            )
            
            logger.debug(f"Text density analysis: score={text_density_score:.3f}, "
                        f"contours={len(text_like_contours)}, coverage={area_coverage:.3f}")
            
            return text_density_score
            
        except Exception as e:
            logger.error(f"Error calculating text density: {e}")
            return 0.0
    
    def normalize_poster_size(self, image: np.ndarray, target_size: int = 1024) -> np.ndarray:
        """
        Normalize poster size for consistent processing while maintaining aspect ratio.
        
        Args:
            image: Input poster image
            target_size: Target maximum dimension in pixels
            
        Returns:
            Resized poster image
        """
        try:
            height, width = image.shape[:2]
            max_dim = max(height, width)
            
            if max_dim <= target_size:
                return image
            
            # Calculate new dimensions maintaining aspect ratio
            scale = target_size / max_dim
            new_width = int(width * scale)
            new_height = int(height * scale)
            
            # Use INTER_AREA for downsizing (better quality for text)
            resized = cv2.resize(image, (new_width, new_height), interpolation=cv2.INTER_AREA)
            
            logger.debug(f"Normalized poster size from {width}x{height} to {new_width}x{new_height}")
            return resized
            
        except Exception as e:
            logger.error(f"Error normalizing poster size: {e}")
            return image
    
    def assess_poster_quality_score(self, image: np.ndarray) -> float:
        """
        Calculate overall quality score for poster image.
        
        Combines multiple quality metrics into a single score for validation
        and comparison purposes.
        
        Args:
            image: Input poster image
            
        Returns:
            Quality score between 0.0 (poor) and 1.0 (excellent)
        """
        try:
            if len(image.shape) == 3:
                gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
            else:
                gray = image.copy()
            
            # Sharpness (blur detection)
            laplacian_var = cv2.Laplacian(gray, cv2.CV_64F).var()
            sharpness_score = min(1.0, laplacian_var / 200.0)  # Normalize to 0-1
            
            # Contrast
            contrast = gray.std()
            contrast_score = min(1.0, contrast / 80.0)  # Normalize to 0-1
            
            # Brightness distribution (avoid over/under exposure)
            mean_brightness = gray.mean()
            brightness_score = 1.0 - abs(mean_brightness - 127.5) / 127.5
            
            # Dynamic range
            dynamic_range = gray.max() - gray.min()
            range_score = min(1.0, dynamic_range / 255.0)
            
            # Text density (higher density generally better for posters)
            text_density = self.calculate_text_density_score(image)
            
            # Combined quality score with weights
            quality_score = (
                0.25 * sharpness_score +    # Sharpness (very important)
                0.20 * contrast_score +     # Contrast (important)
                0.15 * brightness_score +   # Brightness (moderate)
                0.15 * range_score +        # Dynamic range (moderate)
                0.25 * text_density         # Text content (very important for posters)
            )
            
            logger.debug(f"Poster quality assessment: {quality_score:.3f} "
                        f"(sharp:{sharpness_score:.2f}, contrast:{contrast_score:.2f}, "
                        f"brightness:{brightness_score:.2f}, text:{text_density:.2f})")
            
            return quality_score
            
        except Exception as e:
            logger.error(f"Error assessing poster quality: {e}")
            return 0.0
    
    def get_processor_stats(self) -> dict:
        """
        Get statistics about the processor configuration.
        
        Returns:
            Dictionary with processor statistics
        """
        return {
            "blur_kernel_size": self.blur_kernel_size,
            "canny_low_threshold": self.canny_low_threshold,
            "canny_high_threshold": self.canny_high_threshold,
            "contour_epsilon_factor": self.contour_epsilon_factor,
            "enhanced_methods": [
                "enhance_for_poster_analysis",
                "calculate_text_density_score", 
                "normalize_poster_size",
                "assess_poster_quality_score"
            ]
        }
