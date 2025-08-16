"""
AI Provider Implementations

This package contains concrete implementations of AI provider interfaces
using various services through unified abstractions.

Dual Provider Architecture:
- Hugging Face: Object detection (YOLO models - fast, cheap, accurate)
- OpenRouter: Multimodal analysis (single API key, multiple models, built-in observability)
"""

from .openrouter_provider import OpenRouterProviderFactory, OpenRouterMultiModalAnalyzer
from .huggingface_provider import HuggingFaceProviderFactory, HuggingFaceObjectDetector

__all__ = [
    "OpenRouterProviderFactory",
    "OpenRouterMultiModalAnalyzer",
    "HuggingFaceProviderFactory",
    "HuggingFaceObjectDetector"
]