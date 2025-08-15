"""
AI Provider Implementations

This package contains concrete implementations of AI provider interfaces
using various services through unified abstractions.

Dual Provider Architecture:
- Hugging Face: Object detection (YOLO models - fast, cheap, accurate)
- Portkey: Multimodal analysis (LLM flexibility with fallbacks)
"""

from .portkey_provider import PortkeyProviderFactory, PortkeyObjectDetector, PortkeyMultiModalAnalyzer
from .huggingface_provider import HuggingFaceProviderFactory, HuggingFaceObjectDetector

__all__ = [
    "PortkeyProviderFactory",
    "PortkeyObjectDetector", 
    "PortkeyMultiModalAnalyzer",
    "HuggingFaceProviderFactory",
    "HuggingFaceObjectDetector"
]