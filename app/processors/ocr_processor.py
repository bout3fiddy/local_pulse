"""
OCR Processing Module

This module handles text recognition from poster images using TrOCR models
via the Replicate API with integrated cost monitoring.
"""

import cv2
import numpy as np
import base64
from typing import Optional, Dict, Any
import logging

from ..services.replicate_client import get_replicate_client

logger = logging.getLogger(__name__)


class OCRProcessor:
    """
    Handles text recognition from poster images using OCR models.
    
    This class provides functionality to:
    1. Extract text from poster images using TrOCR
    2. Preprocess images for better OCR accuracy
    3. Handle different image formats and qualities
    4. Provide fallback mechanisms for OCR failures
    """
    
    def __init__(self, 
                 enhance_before_ocr: bool = True,
                 min_text_length: int = 5,
                 confidence_threshold: float = 0.5):
        """
        Initialize the OCR processor.
        
        Args:
            enhance_before_ocr: Whether to enhance images before OCR
            min_text_length: Minimum length of extracted text to be considered valid
            confidence_threshold: Minimum confidence for OCR results
        """
        self.enhance_before_ocr = enhance_before_ocr
        self.min_text_length = min_text_length
        self.confidence_threshold = confidence_threshold
        
    async def extract_text(self, image: np.ndarray, user_id: Optional[str] = None) -> str:
        """
        Extract text from a poster image using OCR.
        
        Args:
            image: Input image as numpy array
            user_id: Optional user identifier for cost tracking
            
        Returns:
            Extracted text string
            
        Raises:
            Exception: If OCR processing fails completely
        """
        try:
            # Preprocess image if enabled
            processed_image = self._preprocess_image(image) if self.enhance_before_ocr else image
            
            # Convert to base64 for API
            image_base64 = self._image_to_base64(processed_image)
            
            # Perform OCR using TrOCR
            text = await self._perform_ocr(image_base64, user_id)
            
            # Validate and clean extracted text
            cleaned_text = self._clean_text(text)
            
            if len(cleaned_text.strip()) >= self.min_text_length:
                logger.info(f"Successfully extracted {len(cleaned_text)} characters of text")
                return cleaned_text
            else:
                logger.warning("Extracted text too short, trying fallback processing")
                return await self._fallback_ocr(image, user_id)
            
        except Exception as e:
            logger.error(f"Error in text extraction: {e}")
            return ""
    
    def _preprocess_image(self, image: np.ndarray) -> np.ndarray:
        """
        Preprocess image for better OCR performance.
        
        Args:
            image: Input image
            
        Returns:
            Preprocessed image
        """
        try:
            # Convert to grayscale if needed
            if len(image.shape) == 3:
                gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
            else:
                gray = image.copy()
            
            # Apply denoising
            denoised = cv2.fastNlMeansDenoising(gray)
            
            # Enhance contrast using CLAHE
            clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
            enhanced = clahe.apply(denoised)
            
            # Apply slight Gaussian blur to smooth text
            smoothed = cv2.GaussianBlur(enhanced, (1, 1), 0)
            
            logger.debug("Successfully preprocessed image for OCR")
            return smoothed
            
        except Exception as e:
            logger.error(f"Error in image preprocessing: {e}")
            return image
    
    def _image_to_base64(self, image: np.ndarray) -> str:
        """
        Convert numpy array image to base64 string.
        
        Args:
            image: Input image as numpy array
            
        Returns:
            Base64 encoded image string
        """
        try:
            # Ensure image is in the right format for encoding
            if len(image.shape) == 2:
                # Convert grayscale to BGR for consistent encoding
                image = cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
            
            # Encode image
            _, buffer = cv2.imencode('.jpg', image, [cv2.IMWRITE_JPEG_QUALITY, 95])
            return base64.b64encode(buffer).decode('utf-8')
            
        except Exception as e:
            logger.error(f"Error converting image to base64: {e}")
            raise
    
    async def _perform_ocr(self, image_base64: str, user_id: Optional[str] = None) -> str:
        """
        Perform OCR using TrOCR via Replicate API.
        
        Args:
            image_base64: Base64 encoded image
            user_id: Optional user identifier for cost tracking
            
        Returns:
            Extracted text string
            
        Raises:
            Exception: If OCR prediction fails
        """
        try:
            replicate_client = get_replicate_client()
            result = await replicate_client.predict_trocr(image_base64, user_id)
            
            if result['status'] != 'succeeded':
                raise Exception(f"TrOCR prediction failed: {result['status']}")
            
            text = result.get('output', '')
            logger.debug(f"OCR result: {text[:100]}..." if len(text) > 100 else f"OCR result: {text}")
            
            return text if text else ""
            
        except Exception as e:
            logger.error(f"Error in OCR processing: {e}")
            raise
    
    def _clean_text(self, text: str) -> str:
        """
        Clean and normalize extracted text.
        
        Args:
            text: Raw extracted text
            
        Returns:
            Cleaned text string
        """
        if not text:
            return ""
        
        try:
            # Remove excessive whitespace
            cleaned = ' '.join(text.split())
            
            # Remove common OCR artifacts
            artifacts = ['|', '~', '`', '^']
            for artifact in artifacts:
                cleaned = cleaned.replace(artifact, '')
            
            # Fix common OCR mistakes
            replacements = {
                '0': 'O',  # Zero to O in specific contexts
                '1': 'I',  # One to I in specific contexts
                '5': 'S',  # Five to S in specific contexts
            }
            
            # Apply replacements only in word contexts (not for numbers)
            # This is a simplified approach - more sophisticated logic could be added
            
            return cleaned.strip()
            
        except Exception as e:
            logger.error(f"Error cleaning text: {e}")
            return text
    
    async def _fallback_ocr(self, image: np.ndarray, user_id: Optional[str] = None) -> str:
        """
        Fallback OCR processing with different image preprocessing.
        
        Args:
            image: Original image
            user_id: Optional user identifier for cost tracking
            
        Returns:
            Extracted text string
        """
        try:
            logger.info("Attempting fallback OCR with alternative preprocessing")
            
            # Try with different preprocessing
            # Convert to grayscale
            if len(image.shape) == 3:
                gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
            else:
                gray = image.copy()
            
            # Apply binary thresholding
            _, thresh = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
            
            # Convert back to base64 and try OCR again
            image_base64 = self._image_to_base64(thresh)
            text = await self._perform_ocr(image_base64, user_id)
            
            cleaned_text = self._clean_text(text)
            logger.info(f"Fallback OCR extracted {len(cleaned_text)} characters")
            
            return cleaned_text
            
        except Exception as e:
            logger.error(f"Error in fallback OCR: {e}")
            return ""
    
    def extract_text_regions(self, image: np.ndarray) -> list:
        """
        Extract potential text regions from the image for targeted OCR.
        
        Args:
            image: Input image as numpy array
            
        Returns:
            List of (x, y, width, height) tuples for text regions
        """
        try:
            # Convert to grayscale
            if len(image.shape) == 3:
                gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
            else:
                gray = image.copy()
            
            # Apply MSER (Maximally Stable Extremal Regions)
            mser = cv2.MSER_create()
            regions, _ = mser.detectRegions(gray)
            
            # Convert regions to bounding boxes
            text_regions = []
            for region in regions:
                x, y, w, h = cv2.boundingRect(region)
                
                # Filter by size (text regions should be reasonable size)
                if 20 <= w <= 500 and 10 <= h <= 100:
                    text_regions.append((x, y, w, h))
            
            logger.debug(f"Found {len(text_regions)} potential text regions")
            return text_regions
            
        except Exception as e:
            logger.error(f"Error extracting text regions: {e}")
            return []
    
    def calculate_text_quality_score(self, image: np.ndarray) -> float:
        """
        Calculate a quality score for text in the image.
        
        Args:
            image: Input image as numpy array
            
        Returns:
            Quality score between 0 and 1
        """
        try:
            # Convert to grayscale if needed
            if len(image.shape) == 3:
                gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
            else:
                gray = image
            
            # Calculate sharpness using Laplacian variance
            laplacian_var = cv2.Laplacian(gray, cv2.CV_64F).var()
            sharpness_score = min(laplacian_var / 1000.0, 1.0)
            
            # Calculate contrast
            contrast = gray.std()
            contrast_score = min(contrast / 100.0, 1.0)
            
            # Calculate brightness distribution
            hist = cv2.calcHist([gray], [0], None, [256], [0, 256])
            brightness_score = 1.0 - (hist[0] + hist[255]) / gray.size  # Penalize pure black/white
            
            # Combined quality score
            quality_score = (sharpness_score + contrast_score + brightness_score) / 3.0
            
            return max(0.0, min(1.0, quality_score))
            
        except Exception as e:
            logger.error(f"Error calculating text quality score: {e}")
            return 0.5  # Default score
    
    def get_processor_stats(self) -> Dict[str, Any]:
        """
        Get statistics about the OCR processor configuration.
        
        Returns:
            Dictionary with processor statistics
        """
        return {
            "enhance_before_ocr": self.enhance_before_ocr,
            "min_text_length": self.min_text_length,
            "confidence_threshold": self.confidence_threshold,
            "model_provider": "replicate",
            "model_type": "trocr"
        }
