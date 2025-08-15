"""
Image Validation Components

This package contains image pre-processing and validation components:
- ImageValidator: CPU-based multi-stage validation pipeline for full images
- SegmentedPosterValidator: Specialized validation for individual poster segments
- Quality checks for blur, contrast, aspect ratio
- Duplicate detection using SHA-256 and perceptual hashing
- EXIF metadata analysis
- Content heuristics for poster-like features
- Segmented poster hash database with analytics
"""

from .image_validator import ImageValidator
from .hash_database import HashDatabase, InMemoryHashDatabase
from .segmented_poster_validator import (
    SegmentedPosterValidator, 
    ValidationConfig, 
    ValidationResult
)
from .segmented_hash_database import (
    SegmentedHashDatabase,
    InMemorySegmentedHashDatabase,
    PosterHashRecord,
    SimilarPosterMatch
)

__all__ = [
    "ImageValidator",
    "HashDatabase", 
    "InMemoryHashDatabase",
    "SegmentedPosterValidator",
    "ValidationConfig",
    "ValidationResult", 
    "SegmentedHashDatabase",
    "InMemorySegmentedHashDatabase",
    "PosterHashRecord",
    "SimilarPosterMatch"
]
