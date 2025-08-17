"""
Database and Validation Components

This package contains the unified database system for smart event processing:
- UnifiedEventDatabase: Comprehensive smart processing pipeline database with cost optimization
- Supporting record classes for images, segments, events, and similarity tracking
"""

from .unified_database import (
    UnifiedEventDatabase,
    ImageHashCalculator,
    ProcessedImageRecord,
    PosterSegmentRecord,
    ExtractedEventRecord,
    ImageSimilarityRecord
)

__all__ = [
    # Unified database system
    "UnifiedEventDatabase",
    "ImageHashCalculator",
    "ProcessedImageRecord",
    "PosterSegmentRecord", 
    "ExtractedEventRecord",
    "ImageSimilarityRecord"
]
