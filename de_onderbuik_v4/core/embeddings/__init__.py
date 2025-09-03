"""
Embedding services for vector generation.

Exports:
    - OpenAIEmbeddingService: Generate embeddings using OpenAI API
"""

from .openai_embeddings import OpenAIEmbeddingService

__all__ = ['OpenAIEmbeddingService']
