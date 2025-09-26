"""
CPU-based OCR Extractor for Local Pulse

This module provides fast CPU-based OCR extraction using Tesseract OCR with OpenCV preprocessing.
Designed for preliminary text extraction and deduplication checks before expensive vision OCR calls.

Critical Components:
- CPUOCRExtractor: Main class for CPU-based text extraction
- Image preprocessing pipeline using OpenCV
- Multiple OCR strategies (fast, balanced, thorough)
- Text normalization and hashing for deduplication
- Confidence scoring and quality metrics

Navigation:
- extract_text(): Main extraction method with preprocessing
- _preprocess_image(): OpenCV image enhancement pipeline
- _extract_with_strategy(): Strategy-based OCR extraction
- create_text_hash(): Normalized text hashing for deduplication
- get_extraction_stats(): Performance and quality metrics

Design Choices:
- Uses Tesseract for speed and lightweight footprint
- Multiple preprocessing strategies for different poster types
- Normalized text hashing for effective deduplication
- Rich logging for debugging and performance monitoring
- Configurable OCR parameters for different use cases
"""

import cv2
import numpy as np
import pytesseract
import hashlib
import time
from typing import Dict, Any, Optional, Tuple, List
from dataclasses import dataclass
from enum import Enum
import logging
from pathlib import Path

logger = logging.getLogger(__name__)


class OCRStrategy(Enum):
    """OCR extraction strategies with different speed/accuracy tradeoffs."""
    FAST = "fast"           # Quick extraction for deduplication
    BALANCED = "balanced"   # Balance of speed and accuracy
    THOROUGH = "thorough"   # Maximum accuracy, slower


@dataclass
class OCRResult:
    """Result container for CPU-based OCR extraction."""
    text: str
    confidence: float
    processing_time: float
    strategy: OCRStrategy
    text_hash: str
    word_count: int
    char_count: int
    preprocessing_applied: List[str]


class CPUOCRExtractor:
    """
    Fast CPU-based OCR extractor using Tesseract with OpenCV preprocessing.
    
    Optimized for preliminary text extraction and poster deduplication checks.
    Provides multiple extraction strategies balancing speed vs accuracy.
    """
    
    def __init__(self, default_strategy: OCRStrategy = OCRStrategy.FAST):
        """
        Initialize CPU OCR extractor.
        
        Args:
            default_strategy: Default OCR strategy to use
        """
        self.default_strategy = default_strategy
        self.stats = {
            'total_extractions': 0,
            'total_processing_time': 0.0,
            'strategy_usage': {strategy.value: 0 for strategy in OCRStrategy}
        }
        
        # OCR configuration for different strategies
        self.strategy_configs = {
            OCRStrategy.FAST: {
                'psm': 6,  # Uniform block of text
                'oem': 3,  # Default OCR Engine Mode
                'config': '--psm 6 -c tessedit_char_whitelist=ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789 '
            },
            OCRStrategy.BALANCED: {
                'psm': 3,  # Fully automatic page segmentation
                'oem': 3,
                'config': '--psm 3'
            },
            OCRStrategy.THOROUGH: {
                'psm': 1,  # Automatic page segmentation with OSD
                'oem': 1,  # Neural nets LSTM engine
                'config': '--psm 1 --oem 1'
            }
        }

    def extract_text(
        self, 
        image_source: str, 
        strategy: Optional[OCRStrategy] = None,
        apply_preprocessing: bool = True
    ) -> OCRResult:
        """
        Extract text from image using CPU-based OCR.
        
        Args:
            image_source: Path to image file
            strategy: OCR strategy to use (defaults to instance default)
            apply_preprocessing: Whether to apply OpenCV preprocessing
            
        Returns:
            OCRResult with extracted text and metadata
        """
        start_time = time.time()
        strategy = strategy or self.default_strategy
        
        logger.info(f"🔍 Starting CPU OCR extraction with {strategy.value} strategy")
        
        try:
            # Load and preprocess image
            image = cv2.imread(image_source)
            if image is None:
                raise ValueError(f"Could not load image: {image_source}")
            
            preprocessing_steps = []
            if apply_preprocessing:
                image, preprocessing_steps = self._preprocess_image(image, strategy)
            
            # Extract text using selected strategy
            text, confidence = self._extract_with_strategy(image, strategy)
            
            # Calculate metrics
            processing_time = time.time() - start_time
            text_hash = self.create_text_hash(text)
            word_count = len(text.split()) if text else 0
            char_count = len(text) if text else 0
            
            # Update stats
            self._update_stats(strategy, processing_time)
            
            result = OCRResult(
                text=text,
                confidence=confidence,
                processing_time=processing_time,
                strategy=strategy,
                text_hash=text_hash,
                word_count=word_count,
                char_count=char_count,
                preprocessing_applied=preprocessing_steps
            )
            
            logger.info(f"✅ CPU OCR completed: {word_count} words, {char_count} chars, "
                       f"{processing_time:.2f}s, confidence: {confidence:.1f}%")
            
            return result
            
        except Exception as e:
            logger.error(f"❌ CPU OCR extraction failed: {str(e)}")
            raise

    def _preprocess_image(self, image: np.ndarray, strategy: OCRStrategy) -> Tuple[np.ndarray, List[str]]:
        """
        Apply OpenCV preprocessing to enhance OCR accuracy.
        
        Args:
            image: Input image array
            strategy: OCR strategy (affects preprocessing intensity)
            
        Returns:
            Tuple of (processed_image, applied_steps)
        """
        steps = []
        processed = image.copy()
        
        # Convert to grayscale
        if len(processed.shape) == 3:
            processed = cv2.cvtColor(processed, cv2.COLOR_BGR2GRAY)
            steps.append("grayscale")
        
        # Strategy-specific preprocessing
        if strategy == OCRStrategy.FAST:
            # Minimal preprocessing for speed
            processed = cv2.threshold(processed, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)[1]
            steps.append("otsu_threshold")
            
        elif strategy == OCRStrategy.BALANCED:
            # Moderate preprocessing
            # Noise reduction
            processed = cv2.medianBlur(processed, 3)
            steps.append("median_blur")
            
            # Adaptive thresholding
            processed = cv2.adaptiveThreshold(
                processed, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 11, 2
            )
            steps.append("adaptive_threshold")
            
        elif strategy == OCRStrategy.THOROUGH:
            # Comprehensive preprocessing
            # Noise reduction
            processed = cv2.bilateralFilter(processed, 9, 75, 75)
            steps.append("bilateral_filter")
            
            # Morphological operations
            kernel = np.ones((2, 2), np.uint8)
            processed = cv2.morphologyEx(processed, cv2.MORPH_CLOSE, kernel)
            steps.append("morphological_close")
            
            # Adaptive thresholding
            processed = cv2.adaptiveThreshold(
                processed, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 11, 2
            )
            steps.append("adaptive_threshold")
            
            # Dilation to connect text components
            kernel = np.ones((1, 1), np.uint8)
            processed = cv2.dilate(processed, kernel, iterations=1)
            steps.append("dilation")
        
        return processed, steps

    def _extract_with_strategy(self, image: np.ndarray, strategy: OCRStrategy) -> Tuple[str, float]:
        """
        Extract text using specific OCR strategy configuration.
        
        Args:
            image: Preprocessed image array
            strategy: OCR strategy to apply
            
        Returns:
            Tuple of (extracted_text, confidence_score)
        """
        config = self.strategy_configs[strategy]
        
        try:
            # Extract text
            text = pytesseract.image_to_string(image, config=config['config'])
            
            # Get confidence data if available
            try:
                data = pytesseract.image_to_data(image, config=config['config'], output_type=pytesseract.Output.DICT)
                confidences = [int(conf) for conf in data['conf'] if int(conf) > 0]
                avg_confidence = sum(confidences) / len(confidences) if confidences else 0.0
            except:
                avg_confidence = 50.0  # Default confidence if data extraction fails
            
            return text.strip(), avg_confidence
            
        except Exception as e:
            logger.warning(f"OCR extraction failed with {strategy.value}: {str(e)}")
            return "", 0.0

    def create_text_hash(self, text: str) -> str:
        """
        Create normalized hash of extracted text for deduplication.
        
        Args:
            text: Raw extracted text
            
        Returns:
            MD5 hash of normalized text
        """
        if not text:
            return ""
        
        # Normalize text for consistent hashing
        normalized = ''.join(sorted(text.lower().split()))
        # Remove common OCR artifacts and noise
        normalized = ''.join(char for char in normalized if char.isalnum())
        
        return hashlib.md5(normalized.encode()).hexdigest()

    def _update_stats(self, strategy: OCRStrategy, processing_time: float) -> None:
        """Update internal statistics."""
        self.stats['total_extractions'] += 1
        self.stats['total_processing_time'] += processing_time
        self.stats['strategy_usage'][strategy.value] += 1

    def get_extraction_stats(self) -> Dict[str, Any]:
        """
        Get performance and usage statistics.
        
        Returns:
            Dictionary with extraction statistics
        """
        total_extractions = self.stats['total_extractions']
        if total_extractions == 0:
            return {"message": "No extractions performed yet"}
        
        avg_time = self.stats['total_processing_time'] / total_extractions
        
        return {
            'total_extractions': total_extractions,
            'total_processing_time': round(self.stats['total_processing_time'], 2),
            'average_processing_time': round(avg_time, 2),
            'strategy_usage': self.stats['strategy_usage'].copy()
        }

    def compare_strategies(self, image_source: str) -> Dict[str, OCRResult]:
        """
        Compare all OCR strategies on the same image.
        
        Args:
            image_source: Path to image file
            
        Returns:
            Dictionary mapping strategy names to OCR results
        """
        results = {}
        
        for strategy in OCRStrategy:
            try:
                result = self.extract_text(image_source, strategy=strategy)
                results[strategy.value] = result
                logger.info(f"Strategy {strategy.value}: {result.word_count} words, "
                           f"{result.processing_time:.2f}s, confidence: {result.confidence:.1f}%")
            except Exception as e:
                logger.error(f"Strategy {strategy.value} failed: {str(e)}")
        
        return results
