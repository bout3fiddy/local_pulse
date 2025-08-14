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
            "contour_epsilon_factor": self.contour_epsilon_factor
        }
