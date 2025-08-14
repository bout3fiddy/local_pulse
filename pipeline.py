"""
Main Pipeline Entry Point

This module provides backward compatibility by exposing the refactored pipeline
from the src package. This allows existing code to continue working while
benefiting from the new modular structure.
"""

# Import the new modular pipeline
from src.pipeline import EventPosterPipeline

# Import processors for direct access if needed
from src.processors import (
    PosterDetector,
    ImageProcessor, 
    OCRProcessor,
    EventDataExtractor
)

# Re-export for backward compatibility
__all__ = [
    "EventPosterPipeline",
    "PosterDetector",
    "ImageProcessor", 
    "OCRProcessor",
    "EventDataExtractor"
]
