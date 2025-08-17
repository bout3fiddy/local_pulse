"""
Services Module for Local Pulse

Contains service-layer components for poster detection and analysis.

@author: Local Pulse Team
@version: 3.0.0
"""

# Service exports
from .poster_detection import (
    PosterDetectionError,
    detect_posters_replicate,
    extract_poster_crops,
    validate_detection_result,
    detect_and_extract_posters
)

from .llm_interpret_poster_and_create_json import (
    MultimodalInferenceError,
    OpenRouterMultiModalAnalyzer,
    analyze_poster_complete,
    calculate_confidence_score
)

__all__ = [
    'PosterDetectionError',
    'detect_posters_replicate', 
    'extract_poster_crops',
    'validate_detection_result',
    'detect_and_extract_posters',
    'MultimodalInferenceError',
    'OpenRouterMultiModalAnalyzer',
    'analyze_poster_complete',
    'calculate_confidence_score'
]
