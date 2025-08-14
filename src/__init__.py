"""
Event Poster Processing Pipeline

A comprehensive AI system for automatically identifying, reading, and understanding 
event posters from user-submitted photographs with integrated cost monitoring.
"""

__version__ = "2.0.0"
__author__ = "Event Poster Processing Team"

from .pipeline import EventPosterPipeline
from .processors import PosterDetector, ImageProcessor, OCRProcessor, EventDataExtractor, MultiModalProcessor, ValidationProcessor
from .validators import ImageValidator, HashDatabase, InMemoryHashDatabase

__all__ = [
    "EventPosterPipeline",
    "PosterDetector", 
    "ImageProcessor",
    "OCRProcessor",
    "EventDataExtractor",
    "MultiModalProcessor",
    "ValidationProcessor",
    "ImageValidator",
    "HashDatabase",
    "InMemoryHashDatabase"
]
