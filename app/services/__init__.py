"""
External API Services

This package contains client modules for external AI services:
- Replicate API client for YOLO models
- Google Gemini API client for multi-modal analysis

All clients include integrated cost monitoring and usage tracking.
"""

from .replicate_client import ReplicateClient, initialize_replicate_client, get_replicate_client
from .gemini_client import GeminiClient, initialize_gemini_client, get_gemini_client

__all__ = [
    "ReplicateClient",
    "initialize_replicate_client", 
    "get_replicate_client",
    "GeminiClient",
    "initialize_gemini_client",
    "get_gemini_client"
]
