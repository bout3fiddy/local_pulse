"""
Classification Contracts - Query Classification Interface

Purpose:
    Define the contract for query classification services that route
    queries to the appropriate processing pipeline.

Critical Components:
    - QueryClassifier: Abstract interface for classification
    - ClassificationResult: Data structure for classification output
    - QueryComplexity: Enumeration of query complexity levels

Navigation Guide:
    1. Start with QueryComplexity enum to understand types
    2. Review ClassificationResult for output structure
    3. Examine QueryClassifier interface for implementation contract

Design Decisions:
    - Pattern-first approach for cost optimization (no LLM for simple queries)
    - Cache key generation built into classification for consistency
    - Explicit cost estimation for transparency

Dependencies:
    - Used by: API layer, response generation
    - Depends on: None (pure contract)

Example Usage:
    classifier = PatternClassifier()
    result = classifier.classify("tonight in Utrecht")
    if result.complexity == QueryComplexity.SIMPLE_STRUCTURED:
        # Route to fast path
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import Enum
from typing import Any, Dict


class QueryComplexity(Enum):
    """Query complexity levels for routing decisions."""
    GREETING = "greeting"                    # No DB needed
    SIMPLE_STRUCTURED = "simple_structured"  # Pattern + Firestore only
    COMPLEX_SEMANTIC = "complex_semantic"    # Needs AI + Pinecone


@dataclass
class ClassificationResult:
    """
    Classification result with all routing metadata.

    This is the contract between classification and downstream processing.
    """
    complexity: QueryComplexity
    extracted_params: dict[str, Any]  # Pre-extracted parameters
    confidence: float                   # 0.0 to 1.0
    cache_key: str                     # Deterministic cache key
    requires_pinecone: bool            # Vector search needed?
    requires_firestore: bool           # Structured search needed?
    estimated_cost_usd: float          # Predicted processing cost


class QueryClassifier(ABC):
    """Abstract interface for query classification."""

    @abstractmethod
    def classify(self, query: str, correlation_id: str = "") -> ClassificationResult:
        """
        Classify a query and extract parameters.

        Args:
            query: User's input query
            correlation_id: Request tracking ID

        Returns:
            ClassificationResult with routing metadata

        Note: This method should NEVER raise exceptions.
              Always return a valid classification result.
        """
        pass
