"""
Embedding services for De Onderbuik v3.

This module provides embedding generation services using both
OpenRouter API and direct OpenAI API for cost optimization.

@module: embeddings
@author: De Onderbuik v3 Team
"""

from .openrouter_service import OpenRouterEmbeddingService
from .openai_direct_service import OpenAIDirectEmbeddingService

__all__ = ['OpenRouterEmbeddingService', 'OpenAIDirectEmbeddingService']
