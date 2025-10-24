"""
Core Package - OpenRouter LLM Client

Purpose:
    Contains core OpenRouter client for LLM text generation.
    Used by enrichment modules for query generation, consolidation, and synthesis.

Components:
    - OpenRouterClient: LLM API client and text generation service

Design Principles:
    - Simple, focused API client
    - Comprehensive error handling
    - Cost tracking integration

Usage:
    from apps.de_onderbuik.core.openrouter import OpenRouterClient
"""

from .openrouter import OpenRouterClient

__all__ = [
    'OpenRouterClient'
]
