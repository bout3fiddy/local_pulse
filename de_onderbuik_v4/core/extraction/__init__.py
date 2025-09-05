"""
Extraction module - Single source of truth for event data extraction.

This module provides the unified extraction pipeline for all content types.
"""

from .unified import UnifiedExtractor, PatternExtractor, ExtractionError

__all__ = ["UnifiedExtractor", "PatternExtractor", "ExtractionError"]
