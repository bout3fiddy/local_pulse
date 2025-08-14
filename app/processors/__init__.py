"""
Processing modules for the Event Poster Pipeline.

This package contains specialized processors for each step of the pipeline:
- PosterDetector: YOLO-based poster detection and segmentation
- ImageProcessor: Perspective correction and image enhancement
- OCRProcessor: Text recognition from poster images
- EventDataExtractor: Language identification and structured data extraction
"""

from .poster_detector import PosterDetector
from .image_processor import ImageProcessor
from .ocr_processor import OCRProcessor
from .event_data_extractor import EventDataExtractor
from .multimodal_processor import MultiModalProcessor
from .validation_processor import ValidationProcessor

__all__ = [
    "PosterDetector",
    "ImageProcessor", 
    "OCRProcessor",
    "EventDataExtractor",
    "MultiModalProcessor",
    "ValidationProcessor"
]
