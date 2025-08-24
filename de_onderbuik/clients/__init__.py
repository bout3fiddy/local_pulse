"""
API client classes for external services.

This module provides dedicated client classes for interacting with external APIs
like Replicate and OpenRouter, following the Single Responsibility Principle.
"""

from .image import ReplicateClient, ParserFactory, BaseParser, GroundingDinoParser
from .llm import OpenRouterClient
from .schemas import (
    PosterAnalysisResult,
    PosterAnalysisInput,
    ImageProcessingConfig,
    RetryConfig,
    APIErrorResponse
)

__all__ = [
    'ReplicateClient',
    'OpenRouterClient',
    'ParserFactory',
    'BaseParser',
    'GroundingDinoParser',
    'PosterAnalysisResult',
    'PosterAnalysisInput',
    'ImageProcessingConfig',
    'RetryConfig',
    'APIErrorResponse'
]
