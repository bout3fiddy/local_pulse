"""
Response Generation Contracts - Response Generator Interface

Purpose:
    Define the contract for response generators that create
    user-facing responses from search results and context.

Critical Components:
    - ResponseGenerator: Abstract interface for response generation
    - ResponseContext: Input context for generation
    - GeneratedResponse: Output response with metadata
    - ResponseMode: How the response was generated

Navigation Guide:
    1. Start with ResponseMode to understand generation strategies
    2. Review ResponseContext for input requirements
    3. Examine GeneratedResponse for output structure
    4. Study ResponseGenerator interface for implementation contract

Design Decisions:
    - Multiple response modes for cost/performance optimization
    - Fallback support built into contract
    - Source citation tracking for transparency
    - Cost tracking at response level

Dependencies:
    - Used by: API layer
    - Depends on: Classification contracts, Search contracts

Example Usage:
    generator = TemplateResponseGenerator()
    context = ResponseContext(
        original_query="tonight in Utrecht",
        search_results=results,
        classification=classification_result
    )
    response = await generator.generate(context)
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import Enum
from typing import List

from .classification import ClassificationResult
from .search import SearchResult


class ResponseMode(Enum):
    """How the response was generated."""
    TEMPLATE = "template"      # Pure template, no LLM
    HYBRID = "hybrid"          # Template + light LLM
    FULL_LLM = "full_llm"      # Full LLM generation
    FALLBACK = "fallback"      # Error fallback


@dataclass
class ResponseContext:
    """Context for response generation."""
    original_query: str
    search_results: list[SearchResult]
    classification: ClassificationResult
    correlation_id: str


@dataclass
class GeneratedResponse:
    """Generated response with metadata."""
    text: str
    mode: ResponseMode
    sources_count: int         # Number of sources cited
    confidence: float          # 0.0 to 1.0
    generation_time_ms: float
    cost_usd: float
    fallback_used: bool


class ResponseGenerator(ABC):
    """Abstract interface for response generation."""

    @abstractmethod
    async def generate(self, context: ResponseContext) -> GeneratedResponse:
        """
        Generate response from context.

        Args:
            context: Full context for generation

        Returns:
            GeneratedResponse with text and metadata

        Note: This method should NEVER raise exceptions.
              Always return a response, even if degraded.
        """
        pass
