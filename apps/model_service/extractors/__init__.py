"""
Model Service Extractors

Embedding extraction modules for visual similarity.
"""

from apps.model_service.extractors.mobilenet_extractor import (
    EmbeddingResult,
    MobileNetExtractor,
)

__all__ = ["MobileNetExtractor", "EmbeddingResult"]
