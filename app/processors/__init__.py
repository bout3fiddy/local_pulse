"""
Processing modules for the Event Poster Pipeline.

This package contains specialized processors for the smart pipeline:
- PosterDetector: AI-based poster detection and segmentation using Replicate Grounding DINO
- MultiModalProcessor: Multi-modal analysis using OpenRouter for OCR and data extraction
"""

from .poster_detector import PosterDetector
from .multimodal_processor import MultiModalProcessor

__all__ = [
    "PosterDetector",
    "MultiModalProcessor"
]
