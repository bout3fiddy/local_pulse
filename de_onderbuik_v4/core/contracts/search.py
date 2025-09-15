"""
Search Contracts - Search Engine Interface

Purpose:
    Define the contract for search engines that retrieve events
    from various data sources (Firestore, Pinecone, etc).

Critical Components:
    - SearchEngine: Abstract interface for search implementations
    - SearchQuery: Input structure for searches
    - SearchResult: Individual search result
    - SearchResponse: Complete search response with metadata

Navigation Guide:
    1. Start with SearchQuery to understand inputs
    2. Review SearchResult for individual result structure
    3. Examine SearchResponse for complete response format
    4. Study SearchEngine interface for implementation contract

Design Decisions:
    - Graceful degradation built into SearchStatus enum
    - Parallel search support through sources_used/sources_failed
    - Timeout enforcement at contract level
    - Score normalization (0.0 to 1.0) for result fusion

Dependencies:
    - Used by: Response generation, API layer
    - Depends on: None (pure contract)

Example Usage:
    engine = FirestoreSearchEngine()
    query = SearchQuery(filters={'city': 'Utrecht'}, top_k=10)
    response = await engine.search(query)
    if response.status != SearchStatus.TOTAL_FAILURE:
        # Process results
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import Enum
from typing import Any, Dict, List, Optional


class SearchStatus(Enum):
    """Search operation status for resilience."""
    SUCCESS = "success"            # All sources succeeded
    PARTIAL = "partial"            # Some sources failed
    TIMEOUT = "timeout"            # Operation timed out
    TOTAL_FAILURE = "total_failure"  # All sources failed


@dataclass
class SearchQuery:
    """Search query with all parameters."""
    filters: dict[str, Any]      # Structured filters
    embedding: Optional[list[float]] = None  # For semantic search
    top_k: int = 10
    timeout_seconds: float = 5.0
    correlation_id: str = ""


@dataclass
class SearchResult:
    """Individual search result."""
    id: str
    content: str
    score: float                  # Normalized 0.0 to 1.0
    metadata: dict[str, Any]
    source: str                   # Which database it came from


@dataclass
class SearchResponse:
    """Complete search response with metadata."""
    results: list[SearchResult]
    status: SearchStatus
    sources_used: list[str]       # Successfully queried sources
    sources_failed: list[str]     # Failed sources
    total_latency_ms: float
    correlation_id: str


class SearchEngine(ABC):
    """Abstract interface for search engines."""

    @abstractmethod
    async def search(self, query: SearchQuery) -> SearchResponse:
        """
        Execute search with graceful degradation.

        Args:
            query: Search parameters and filters

        Returns:
            SearchResponse with results and status

        Note: This method should NEVER raise exceptions.
              Always return a SearchResponse, even on failure.
        """
        pass

    @abstractmethod
    async def health_check(self) -> dict[str, str]:
        """Check search engine health."""
        pass
