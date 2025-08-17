"""
AI Provider Implementations

This package contains concrete implementations of AI provider interfaces
using various services through unified abstractions.

Dual Provider Architecture:
- Replicate: Object detection (Grounding DINO models - high performance, language-based detection)
- OpenRouter: Multimodal analysis (single API key, multiple models, built-in observability)
"""

from .openrouter_provider import OpenRouterProviderFactory, OpenRouterMultiModalAnalyzer
from .replicate_provider import ReplicateProviderFactory, ReplicateObjectDetector

__all__ = [
    "OpenRouterProviderFactory",
    "OpenRouterMultiModalAnalyzer",
    "ReplicateProviderFactory",
    "ReplicateObjectDetector"
]