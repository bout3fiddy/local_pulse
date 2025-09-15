"""
PURPOSE: Contract defining the embedding generation interface
CRITICAL COMPONENTS: EmbeddingService abstract class, EmbeddingResult dataclass
NAVIGATION: This defines the interface all embedding services must implement
DESIGN DECISIONS: Abstract interface allows swapping embedding providers (OpenAI, Cohere, etc.)
DEPENDENCIES: None (pure contract)
EXAMPLE USAGE:
    service: EmbeddingService = OpenAIEmbeddingService(...)
    result = await service.generate("cozy jazz night")
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import Enum
from typing import Any, Dict, List, Optional


class EmbeddingProvider(Enum):
    """Supported embedding providers."""
    OPENAI = "openai"
    COHERE = "cohere"
    SENTENCE_TRANSFORMERS = "sentence_transformers"

@dataclass
class EmbeddingResult:
    """Result from embedding generation."""
    embeddings: list[float]
    model: str
    dimensions: int
    provider: EmbeddingProvider
    tokens_used: int
    cost_usd: float
    latency_ms: float

class EmbeddingService(ABC):
    """
    Abstract interface for embedding generation services.

    CONTRACT:
    - Must generate embeddings for English text
    - Must handle text truncation if needed
    - Must track costs and performance
    - Must fail gracefully with None return
    """

    @abstractmethod
    async def generate(
        self,
        text: str,
        correlation_id: str = ""
    ) -> Optional[EmbeddingResult]:
        """
        Generate embeddings for text.
        Returns None if generation fails.
        """
        pass

    @abstractmethod
    async def generate_batch(
        self,
        texts: list[str],
        correlation_id: str = ""
    ) -> list[Optional[EmbeddingResult]]:
        """
        Generate embeddings for multiple texts.
        Returns list with None for failed items.
        """
        pass

    @abstractmethod
    async def health_check(self) -> dict[str, Any]:
        """Check service health."""
        pass
