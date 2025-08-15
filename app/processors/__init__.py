"""
Processing modules for the Event Poster Pipeline.

This package contains specialized processors for each step of the pipeline:
- PosterDetector: YOLO-based poster detection and segmentation
- ImageProcessor: Perspective correction and image enhancement
- MultiModalProcessor: Multi-modal analysis using Gemini (OCR + data extraction)
- ValidationProcessor: Data validation and aggregation
"""

from .poster_detector import PosterDetector
from .image_processor import ImageProcessor
from .multimodal_processor import MultiModalProcessor
from .validation_processor import ValidationProcessor

__all__ = [
    "PosterDetector",
    "ImageProcessor", 
    "MultiModalProcessor",
    "ValidationProcessor"
]
