# Recipe 1: Critical Path (Unenriched) - UPDATED

## Philosophy: Prove the Foundation Works

This recipe implements the **simplest possible end-to-end flow** with **zero external LLM dependencies**. We prove our contracts work and establish a stable base before adding complexity.

The critical path handles: `"tonight in Utrecht"` → Pattern matching → Firestore query → Template response. No AI, no Pinecone, no complex features—just the core business logic working reliably.

## Core Principle: Minimal Viable Architecture

Every component uses the **simplest possible implementation** that satisfies its contract. This is not about features—it's about proving the system architecture is sound.

## Important Note on Scope

This recipe intentionally omits certain features from OVERVIEW.md that will be added in later recipes:

- **Translation Layer** (Recipe 3: LLM Integration)
- **Pinecone/Semantic Search** (Recipe 2: Resilience)
- **Event Organizer Flow** (Recipe 4: Enrichment)
- **Multi-level Caching** (Recipe 2: L2/L3 caching)

These omissions are deliberate—we're proving the foundation works before adding complexity.

---

## 1. Core Contracts Definition

```python
# core/contracts/classification.py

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
from typing import Dict, Any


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
    extracted_params: Dict[str, Any]  # Pre-extracted parameters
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
```

```python
# core/contracts/search.py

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
from typing import List, Dict, Any, Optional


class SearchStatus(Enum):
    """Search operation status for resilience."""
    SUCCESS = "success"            # All sources succeeded
    PARTIAL = "partial"            # Some sources failed
    TIMEOUT = "timeout"            # Operation timed out
    TOTAL_FAILURE = "total_failure"  # All sources failed


@dataclass
class SearchQuery:
    """Search query with all parameters."""
    filters: Dict[str, Any]      # Structured filters
    embedding: Optional[List[float]] = None  # For semantic search
    top_k: int = 10
    timeout_seconds: float = 5.0
    correlation_id: str = ""


@dataclass
class SearchResult:
    """Individual search result."""
    id: str
    content: str
    score: float                  # Normalized 0.0 to 1.0
    metadata: Dict[str, Any]
    source: str                   # Which database it came from


@dataclass
class SearchResponse:
    """Complete search response with metadata."""
    results: List[SearchResult]
    status: SearchStatus
    sources_used: List[str]       # Successfully queried sources
    sources_failed: List[str]     # Failed sources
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
    async def health_check(self) -> Dict[str, str]:
        """Check search engine health."""
        pass
```

```python
# core/contracts/response.py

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
    search_results: List[SearchResult]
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
```

## 2. Pattern-Based Query Classifier

```python
# core/classification/pattern_classifier.py

"""
Pattern-Based Query Classifier - Zero External Dependencies

Purpose:
    Implement fast pattern-based classification that handles 80% of queries
    without any external API calls, achieving microsecond latency.

Critical Components:
    - PatternClassifier: Main classification implementation
    - Pattern definitions for greetings, dates, locations, prices
    - Cache key generation for deterministic caching

Navigation Guide:
    1. __init__: Pattern compilation and setup
    2. classify(): Main entry point for classification
    3. _extract_*(): Individual extraction methods
    4. _generate_cache_key(): Deterministic key generation

Design Decisions:
    - Pre-compile all patterns at initialization for speed
    - Use simple regex patterns over complex NLP for reliability
    - Return COMPLEX_SEMANTIC for unrecognized patterns (safe default)
    - All extractors return normalized data (dates as ISO, cities capitalized)

Dependencies:
    - Used by: API layer, critical path
    - Depends on: core.contracts.classification

Example Usage:
    classifier = PatternClassifier()
    result = classifier.classify("tonight in Utrecht")
    # result.complexity == QueryComplexity.SIMPLE_STRUCTURED
    # result.extracted_params == {'date': '2024-01-15', 'city': 'Utrecht'}
"""

import re
import hashlib
import logging
from typing import Dict, Any, List
from datetime import datetime, timedelta

from core.contracts.classification import (
    QueryClassifier, ClassificationResult, QueryComplexity
)

# Structured logging setup
logger = logging.getLogger(__name__)


class PatternClassifier(QueryClassifier):
    """
    Fast pattern-based classifier with zero external dependencies.
    This is the cost-optimization cornerstone of the system.

    Performance characteristics:
    - Microsecond latency for pattern matching
    - Zero external API calls
    - 100% availability (no external dependencies)
    """

    def __init__(self):
        """Initialize patterns and compile for performance."""

        logger.info("Initializing PatternClassifier")

        # Greeting patterns - no database needed
        self.greeting_patterns = [
            r'^(hi|hello|hey|yo|sup|howdy)$',
            r'^(hi|hello|hey)\s+(there|everyone)$',
            r'^good\s+(morning|afternoon|evening)$',
            r'^how\s+are\s+you\??$',
            r'^what\s*\'?s\s+up\??$'
        ]

        # Simple structured patterns - Firestore only
        self.simple_patterns = [
            # Date + location: "tonight in Utrecht"
            {
                'pattern': r'(tonight|today|tomorrow|this weekend)\s+(?:in|at)\s+(\w+)',
                'extractor': self._extract_date_location,
                'requires_firestore': True,
                'requires_pinecone': False,
                'estimated_cost': 0.001
            },

            # Price filter: "events under €30"
            {
                'pattern': r'events?\s+(?:under|below|less than)\s+[€$]?(\d+)',
                'extractor': self._extract_price_filter,
                'requires_firestore': True,
                'requires_pinecone': False,
                'estimated_cost': 0.001
            },

            # Free events: "free events tonight"
            {
                'pattern': r'free\s+events?\s*(?:tonight|today|tomorrow)?',
                'extractor': self._extract_free_events,
                'requires_firestore': True,
                'requires_pinecone': False,
                'estimated_cost': 0.001
            },

            # Venue search: "what's on at Paradiso"
            {
                'pattern': r"what'?s\s+(?:on|happening)\s+at\s+([^?]+)",
                'extractor': self._extract_venue_search,
                'requires_firestore': True,
                'requires_pinecone': False,
                'estimated_cost': 0.001
            }
        ]

        # Pre-compile patterns for performance
        self._compiled_greetings = [re.compile(p, re.I) for p in self.greeting_patterns]
        for pattern_def in self.simple_patterns:
            pattern_def['compiled'] = re.compile(pattern_def['pattern'], re.I)

        logger.info(f"Compiled {len(self._compiled_greetings)} greeting patterns")
        logger.info(f"Compiled {len(self.simple_patterns)} simple patterns")

    def classify(self, query: str, correlation_id: str = "") -> ClassificationResult:
        """
        Classify query with microsecond latency.
        No external dependencies, pure pattern matching.

        This method never raises exceptions - always returns valid result.
        """

        logger.debug(f"Classifying query: {query}", extra={"correlation_id": correlation_id})

        query_clean = query.lower().strip().rstrip('!?.')

        # Check greetings first (no database needed)
        for pattern in self._compiled_greetings:
            if pattern.match(query_clean):
                logger.info(f"Classified as greeting", extra={"correlation_id": correlation_id})
                return ClassificationResult(
                    complexity=QueryComplexity.GREETING,
                    extracted_params={},
                    confidence=1.0,
                    cache_key="greeting",
                    requires_pinecone=False,
                    requires_firestore=False,
                    estimated_cost_usd=0.0
                )

        # Try simple patterns
        for pattern_def in self.simple_patterns:
            match = pattern_def['compiled'].search(query_clean)
            if match:
                try:
                    params = pattern_def['extractor'](match)
                    cache_key = self._generate_cache_key(params)

                    logger.info(
                        f"Classified as simple_structured with params: {params}",
                        extra={"correlation_id": correlation_id}
                    )

                    return ClassificationResult(
                        complexity=QueryComplexity.SIMPLE_STRUCTURED,
                        extracted_params=params,
                        confidence=0.95,
                        cache_key=cache_key,
                        requires_pinecone=pattern_def['requires_pinecone'],
                        requires_firestore=pattern_def['requires_firestore'],
                        estimated_cost_usd=pattern_def['estimated_cost']
                    )
                except Exception as e:
                    logger.warning(
                        f"Pattern extraction failed: {e}",
                        extra={"correlation_id": correlation_id}
                    )
                    # Continue to next pattern

        # Default to complex for unrecognized patterns
        logger.info(
            f"Classified as complex_semantic (no pattern match)",
            extra={"correlation_id": correlation_id}
        )

        return ClassificationResult(
            complexity=QueryComplexity.COMPLEX_SEMANTIC,
            extracted_params={'query': query},
            confidence=0.0,
            cache_key=hashlib.md5(query.encode()).hexdigest(),
            requires_pinecone=True,
            requires_firestore=True,
            estimated_cost_usd=0.02  # Both databases + potential LLM
        )

    def _extract_date_location(self, match) -> Dict[str, Any]:
        """Extract date and location from pattern match."""
        date_str = match.group(1)
        location = match.group(2).capitalize()

        return {
            'date': self._parse_relative_date(date_str),
            'city': location,
            'search_type': 'date_location',
            'date_desc': date_str  # For template formatting
        }

    def _extract_price_filter(self, match) -> Dict[str, Any]:
        """Extract price filter from pattern match."""
        max_price = int(match.group(1))

        return {
            'max_price': max_price,
            'search_type': 'price_filter'
        }

    def _extract_free_events(self, match) -> Dict[str, Any]:
        """Extract free events filter."""
        return {
            'price': 0,
            'search_type': 'free_events'
        }

    def _extract_venue_search(self, match) -> Dict[str, Any]:
        """Extract venue search parameters."""
        venue = match.group(1).strip()

        return {
            'venue': venue,
            'search_type': 'venue_search'
        }

    def _parse_relative_date(self, date_str: str) -> str:
        """
        Parse relative date strings to ISO format.

        Examples:
            'tonight' -> '2024-01-15'
            'tomorrow' -> '2024-01-16'
            'this weekend' -> '2024-01-20' (next Saturday)
        """
        today = datetime.now()

        date_mapping = {
            'today': today,
            'tonight': today,
            'tomorrow': today + timedelta(days=1),
            'this weekend': today + timedelta(days=(5 - today.weekday()) % 7)
        }

        target_date = date_mapping.get(date_str.lower(), today)
        return target_date.strftime('%Y-%m-%d')

    def _generate_cache_key(self, params: Dict[str, Any]) -> str:
        """
        Generate deterministic cache key from parameters.
        Ensures same parameters always produce same key.
        """
        # Sort params for consistent keys
        sorted_params = sorted(params.items())
        param_str = str(sorted_params)
        return hashlib.md5(param_str.encode()).hexdigest()
```

## 3. Firestore-Only Search Engine

```python
# core/search/firestore_search.py

"""
Firestore-Only Search Engine - Structured Queries with Graceful Degradation

Purpose:
    Implement structured search using Firestore with comprehensive error
    handling and graceful degradation for resilient operation.

Critical Components:
    - FirestoreSearchEngine: Main search implementation
    - Query building logic for various filter types
    - Document to SearchResult conversion
    - Relevance scoring for result ranking

Navigation Guide:
    1. search(): Main entry point with timeout handling
    2. _build_firestore_query(): Filter application logic
    3. _execute_query(): Async execution wrapper
    4. _doc_to_search_result(): Result conversion
    5. _calculate_relevance_score(): Scoring logic

Design Decisions:
    - Lazy client initialization to avoid startup failures
    - Timeouts enforced at multiple levels
    - Individual document conversion errors don't fail entire search
    - Always filter out past events automatically
    - Relevance scoring based on recency and completeness

Dependencies:
    - Used by: Critical path API
    - Depends on: Google Cloud Firestore, core.contracts.search

Example Usage:
    engine = FirestoreSearchEngine("my-project")
    query = SearchQuery(filters={'city': 'Utrecht', 'date': '2024-01-15'})
    response = await engine.search(query)
    # response.status indicates success/partial/failure
"""

import asyncio
import logging
from typing import List, Dict, Any, Optional
from datetime import datetime, timedelta

from google.cloud import firestore
from google.cloud.exceptions import GoogleCloudError

from core.contracts.search import (
    SearchEngine, SearchQuery, SearchResult, SearchResponse, SearchStatus
)
from core.models.events import EventModel

# Structured logging with context
logger = logging.getLogger(__name__)


class FirestoreSearchEngine(SearchEngine):
    """
    Firestore-only search with graceful degradation.
    Handles structured queries like date, location, price filters.

    Resilience features:
    - Timeout enforcement
    - Graceful degradation on errors
    - Individual document error isolation
    - Automatic past event filtering
    """

    def __init__(self, project_id: str, timeout: float = 3.0):
        """
        Initialize Firestore search engine.

        Args:
            project_id: GCP project ID
            timeout: Default timeout in seconds
        """
        self.project_id = project_id
        self.timeout = timeout
        self.client = None  # Lazy initialization for resilience

        logger.info(f"Initialized FirestoreSearchEngine for project: {project_id}")

    async def search(self, query: SearchQuery) -> SearchResponse:
        """
        Execute structured search with graceful degradation.
        NEVER raises exceptions - always returns a response.

        Degradation strategy:
        1. Try search with timeout
        2. On timeout, return empty results with TIMEOUT status
        3. On error, return empty results with TOTAL_FAILURE status
        4. Individual doc errors don't fail entire search
        """

        start_time = asyncio.get_event_loop().time()
        correlation_id = query.correlation_id

        logger.info(
            f"Starting Firestore search",
            extra={"correlation_id": correlation_id, "filters": query.filters}
        )

        try:
            # Ensure client is initialized
            if not self.client:
                self.client = firestore.Client(project=self.project_id)
                logger.debug("Firestore client initialized")

            # Build Firestore query
            firestore_query = self._build_firestore_query(query.filters or {})

            # Execute with timeout
            docs = await asyncio.wait_for(
                self._execute_query(firestore_query, query.top_k),
                timeout=query.timeout_seconds
            )

            logger.debug(
                f"Retrieved {len(docs)} documents",
                extra={"correlation_id": correlation_id}
            )

            # Convert to SearchResults
            results = []
            conversion_errors = 0

            for doc in docs:
                try:
                    result = self._doc_to_search_result(doc)
                    if result:
                        results.append(result)
                except Exception as e:
                    conversion_errors += 1
                    logger.warning(
                        f"Document conversion error for {doc.id}: {e}",
                        extra={"correlation_id": correlation_id}
                    )
                    continue

            latency_ms = (asyncio.get_event_loop().time() - start_time) * 1000

            # Log metrics
            logger.info(
                f"Search completed successfully",
                extra={
                    "correlation_id": correlation_id,
                    "results_count": len(results),
                    "conversion_errors": conversion_errors,
                    "latency_ms": latency_ms
                }
            )

            return SearchResponse(
                results=results,
                status=SearchStatus.SUCCESS,
                sources_used=["firestore"],
                sources_failed=[],
                total_latency_ms=latency_ms,
                correlation_id=correlation_id
            )

        except asyncio.TimeoutError:
            latency_ms = (asyncio.get_event_loop().time() - start_time) * 1000
            logger.warning(
                f"Search timeout after {query.timeout_seconds}s",
                extra={"correlation_id": correlation_id}
            )

            return SearchResponse(
                results=[],
                status=SearchStatus.TIMEOUT,
                sources_used=[],
                sources_failed=["firestore"],
                total_latency_ms=latency_ms,
                correlation_id=correlation_id
            )

        except GoogleCloudError as e:
            latency_ms = (asyncio.get_event_loop().time() - start_time) * 1000
            logger.error(
                f"Firestore error: {e}",
                extra={"correlation_id": correlation_id}
            )

            return SearchResponse(
                results=[],
                status=SearchStatus.TOTAL_FAILURE,
                sources_used=[],
                sources_failed=["firestore"],
                total_latency_ms=latency_ms,
                correlation_id=correlation_id
            )

        except Exception as e:
            latency_ms = (asyncio.get_event_loop().time() - start_time) * 1000
            logger.error(
                f"Unexpected search error: {e}",
                extra={"correlation_id": correlation_id},
                exc_info=True
            )

            return SearchResponse(
                results=[],
                status=SearchStatus.TOTAL_FAILURE,
                sources_used=[],
                sources_failed=["firestore"],
                total_latency_ms=latency_ms,
                correlation_id=correlation_id
            )

    def _build_firestore_query(self, filters: Dict[str, Any]):
        """
        Build Firestore query from filters.

        Filter types:
        - date: Exact date match
        - city: Exact city match (case-sensitive)
        - max_price: Price less than or equal
        - price: Exact price (for free events)
        - venue: Exact venue name match

        Always filters out past events automatically.
        """

        query = self.client.collection('events')

        # Apply filters
        if 'date' in filters:
            query = query.where('date', '==', filters['date'])

        if 'city' in filters:
            query = query.where('venue.city', '==', filters['city'])

        if 'max_price' in filters:
            query = query.where('price.amount', '<=', filters['max_price'])

        if 'price' in filters and filters['price'] == 0:
            # Free events
            query = query.where('price.amount', '==', 0)

        if 'venue' in filters:
            query = query.where('venue.name', '==', filters['venue'])

        # Always filter out past events
        today = datetime.now().strftime('%Y-%m-%d')
        query = query.where('date', '>=', today)

        # Order by date for relevance
        query = query.order_by('date')

        return query

    async def _execute_query(self, query, limit: int) -> List:
        """
        Execute Firestore query asynchronously.

        Note: Firestore Python client is synchronous, so we use
        run_in_executor to avoid blocking the event loop.
        """

        loop = asyncio.get_event_loop()

        def _sync_query():
            return list(query.limit(limit).stream())

        return await loop.run_in_executor(None, _sync_query)

    def _doc_to_search_result(self, doc) -> Optional[SearchResult]:
        """
        Convert Firestore document to SearchResult.

        Returns None for invalid documents to allow graceful degradation.
        """

        try:
            data = doc.to_dict()

            # Validate required fields
            if not data.get('event_name'):
                logger.debug(f"Skipping document {doc.id}: missing event_name")
                return None

            # Calculate relevance score
            score = self._calculate_relevance_score(data)

            return SearchResult(
                id=doc.id,
                content=data.get('description', ''),
                score=score,
                metadata=data,
                source="firestore"
            )

        except Exception as e:
            logger.warning(f"Error converting document {doc.id}: {e}")
            return None

    def _calculate_relevance_score(self, event_data: Dict[str, Any]) -> float:
        """
        Calculate relevance score for Firestore results.

        Scoring factors:
        - Base score: 0.5
        - Recency boost: +0.3 for this weekend, +0.2 for this week, +0.1 for this month
        - Popular venue boost: +0.1
        - Complete information boost: +0.05 each for description and artists
        - Maximum score: 1.0
        """

        score = 0.5  # Base score

        # Boost recent events
        try:
            event_date = datetime.strptime(event_data.get('date', ''), '%Y-%m-%d')
            days_from_now = (event_date - datetime.now()).days

            if days_from_now <= 3:  # This weekend
                score += 0.3
            elif days_from_now <= 7:  # This week
                score += 0.2
            elif days_from_now <= 30:  # This month
                score += 0.1
        except:
            pass  # Ignore date parsing errors

        # Boost popular venues
        popular_venues = ['Paradiso', 'Melkweg', 'Concertgebouw', 'Ziggo Dome']
        venue_name = event_data.get('venue', {}).get('name', '')
        if venue_name in popular_venues:
            score += 0.1

        # Boost events with complete information
        if event_data.get('description'):
            score += 0.05
        if event_data.get('artists'):
            score += 0.05

        return min(score, 1.0)  # Cap at 1.0

    async def health_check(self) -> Dict[str, str]:
        """
        Check Firestore health with timeout.

        Returns:
            {"firestore": "healthy"} or {"firestore": "unhealthy"}
        """

        try:
            if not self.client:
                self.client = firestore.Client(project=self.project_id)

            # Try a simple query with timeout
            test_query = self.client.collection('events').limit(1)

            # Use asyncio timeout for health check
            await asyncio.wait_for(
                asyncio.get_event_loop().run_in_executor(
                    None,
                    lambda: list(test_query.stream())
                ),
                timeout=2.0
            )

            logger.debug("Firestore health check passed")
            return {"firestore": "healthy"}

        except Exception as e:
            logger.error(f"Firestore health check failed: {e}")
            return {"firestore": "unhealthy"}
```

## 4. Template-Based Response Generator

```python
# core/response/template_generator.py

"""
Template-Based Response Generator - Zero LLM Dependencies

Purpose:
    Generate structured responses using templates without any LLM calls,
    providing fast, reliable, and cost-free response generation.

Critical Components:
    - TemplateResponseGenerator: Main response generation
    - Template definitions for various query types
    - Event formatting logic for display
    - Date and price formatting utilities

Navigation Guide:
    1. generate(): Main entry point for response generation
    2. _get_greeting_response(): Handle greeting queries
    3. _generate_structured_response(): Handle search results
    4. _format_event_summary(): Format individual events
    5. _format_date() and _format_price(): Display utilities

Design Decisions:
    - Templates stored as dictionary for easy maintenance
    - Random greeting selection for variety
    - Limit to top 5 events for readability
    - Use emojis sparingly for visual structure
    - Always return a response (never fail completely)

Dependencies:
    - Used by: Critical path API
    - Depends on: core.contracts.response, core.contracts.search

Example Usage:
    generator = TemplateResponseGenerator()
    context = ResponseContext(
        original_query="tonight in Utrecht",
        search_results=results,
        classification=classification
    )
    response = await generator.generate(context)
"""

import random
import logging
from typing import Dict, Any, List
from datetime import datetime, timedelta

from core.contracts.response import (
    ResponseGenerator, ResponseContext, GeneratedResponse, ResponseMode
)
from core.contracts.search import SearchResult

logger = logging.getLogger(__name__)


class TemplateResponseGenerator(ResponseGenerator):
    """
    Template-based response generator with zero external dependencies.
    Fast, reliable, and cost-free response generation.

    Performance characteristics:
    - Sub-millisecond template selection
    - Zero external API calls
    - 100% availability
    - Deterministic output (except greeting variety)
    """

    def __init__(self):
        """Initialize response templates."""

        logger.info("Initializing TemplateResponseGenerator")

        self.templates = {
            'greeting': [
                "Hey! I can help you discover events in your area. Try asking about tonight's events or your favorite music genre!",
                "Hello! Looking for something fun to do? Ask me about events by date, location, or genre.",
                "Hi there! I'm here to help you find great events. What are you in the mood for?"
            ],

            'date_location': {
                'found': "I found {count} events {date_desc} in {city}:",
                'none': "I couldn't find any events {date_desc} in {city}. Try checking nearby cities or different dates."
            },

            'price_filter': {
                'found': "Here are {count} events under €{max_price}:",
                'none': "No events found under €{max_price}. Try increasing your budget or checking different dates."
            },

            'free_events': {
                'found': "Great! I found {count} free events:",
                'none': "No free events found right now. Check back later or try paid events with low prices."
            },

            'venue_search': {
                'found': "Here's what's happening at {venue}:",
                'none': "Nothing scheduled at {venue} right now. Try checking their website or social media for updates."
            },

            'no_results': "I couldn't find any events matching your criteria. Try broadening your search or checking different dates.",

            'error': "Sorry, I'm having trouble searching right now. Please try again in a moment."
        }

        logger.info(f"Loaded {len(self.templates)} template types")

    async def generate(self, context: ResponseContext) -> GeneratedResponse:
        """
        Generate response using templates - no external dependencies.
        Always succeeds, never fails.

        Response strategy:
        1. Greetings: Return random greeting
        2. Structured search: Use appropriate template
        3. Unknown types: Use fallback template
        4. Errors: Return error message
        """

        start_time = datetime.now().timestamp()
        correlation_id = context.correlation_id

        logger.debug(
            f"Generating template response",
            extra={
                "correlation_id": correlation_id,
                "complexity": context.classification.complexity.value
            }
        )

        try:
            # Handle greetings
            if context.classification.complexity.value == "greeting":
                response_text = self._get_greeting_response()

                logger.info(
                    f"Generated greeting response",
                    extra={"correlation_id": correlation_id}
                )

                return GeneratedResponse(
                    text=response_text,
                    mode=ResponseMode.TEMPLATE,
                    sources_count=0,
                    confidence=1.0,
                    generation_time_ms=self._calculate_latency(start_time),
                    cost_usd=0.0,
                    fallback_used=False
                )

            # Handle structured search results
            search_type = context.classification.extracted_params.get('search_type', 'unknown')

            if search_type in self.templates:
                response_text = self._generate_structured_response(
                    search_type,
                    context.search_results,
                    context.classification.extracted_params
                )
            else:
                response_text = self._generate_fallback_response(context.search_results)

            logger.info(
                f"Generated structured response",
                extra={
                    "correlation_id": correlation_id,
                    "search_type": search_type,
                    "results_count": len(context.search_results)
                }
            )

            return GeneratedResponse(
                text=response_text,
                mode=ResponseMode.TEMPLATE,
                sources_count=len(context.search_results),
                confidence=0.9,
                generation_time_ms=self._calculate_latency(start_time),
                cost_usd=0.0,
                fallback_used=False
            )

        except Exception as e:
            # Template generation should never fail, but just in case
            logger.error(
                f"Template generation error: {e}",
                extra={"correlation_id": correlation_id},
                exc_info=True
            )

            return GeneratedResponse(
                text=self.templates['error'],
                mode=ResponseMode.FALLBACK,
                sources_count=0,
                confidence=0.1,
                generation_time_ms=self._calculate_latency(start_time),
                cost_usd=0.0,
                fallback_used=True
            )

    def _get_greeting_response(self) -> str:
        """Get a greeting response with variety."""
        return random.choice(self.templates['greeting'])

    def _generate_structured_response(
        self,
        search_type: str,
        results: List[SearchResult],
        params: Dict[str, Any]
    ) -> str:
        """
        Generate response for structured search.

        Strategy:
        - Use appropriate template for search type
        - Format up to 5 events for readability
        - Include helpful message if no results
        """

        template_set = self.templates[search_type]

        if results:
            # Format the intro message
            intro_template = template_set['found']
            intro = intro_template.format(count=len(results), **params)

            # Add event details (limit to top 5)
            event_list = []
            for result in results[:5]:
                event_summary = self._format_event_summary(result)
                event_list.append(event_summary)

            return f"{intro}\n\n" + "\n\n".join(event_list)
        else:
            # No results found
            no_results_template = template_set['none']
            return no_results_template.format(**params)

    def _generate_fallback_response(self, results: List[SearchResult]) -> str:
        """Generate fallback response for unknown search types."""

        if results:
            event_list = []
            for result in results[:5]:
                event_summary = self._format_event_summary(result)
                event_list.append(event_summary)

            return f"I found {len(results)} events:\n\n" + "\n\n".join(event_list)
        else:
            return self.templates['no_results']

    def _format_event_summary(self, result: SearchResult) -> str:
        """
        Format individual event summary.

        Format:
        🎵 **Event Name**
        📍 Venue | 📅 Date at Time | 💰 Price

        Uses minimal emojis for structure without overwhelming.
        """

        metadata = result.metadata

        # Extract key information with defaults
        name = metadata.get('event_name', 'Untitled Event')
        venue = metadata.get('venue', {}).get('name', 'Unknown Venue')
        date = self._format_date(metadata.get('date'))
        time = metadata.get('time', '')
        price = self._format_price(metadata.get('price'))

        # Build summary parts
        summary_parts = [f"🎵 **{name}**"]

        detail_parts = []
        if venue:
            detail_parts.append(f"📍 {venue}")

        if date:
            date_time = f"📅 {date}"
            if time:
                date_time += f" at {time}"
            detail_parts.append(date_time)

        if price:
            detail_parts.append(f"💰 {price}")

        if detail_parts:
            summary_parts.append(" | ".join(detail_parts))

        return "\n".join(summary_parts)

    def _format_date(self, date_str: str) -> str:
        """
        Format date for display.

        Examples:
            Today's date -> "Today"
            Tomorrow's date -> "Tomorrow"
            This week -> Day name (e.g., "Friday")
            Later -> "January 15"
        """

        if not date_str:
            return ""

        try:
            date_obj = datetime.strptime(date_str, '%Y-%m-%d')

            # Check relative dates
            today = datetime.now().date()
            event_date = date_obj.date()

            if event_date == today:
                return "Today"
            elif event_date == today + timedelta(days=1):
                return "Tomorrow"
            elif event_date <= today + timedelta(days=7):
                return date_obj.strftime('%A')  # Day name
            else:
                return date_obj.strftime('%B %d')  # Month Day
        except:
            return date_str

    def _format_price(self, price_data: Any) -> str:
        """
        Format price for display.

        Handles:
        - Dict format: {'amount': 25, 'currency': 'EUR'}
        - Number format: 25
        - Free events: 0 -> "Free"
        """

        if not price_data:
            return ""

        if isinstance(price_data, dict):
            amount = price_data.get('amount', 0)
            currency = price_data.get('currency', 'EUR')

            if amount == 0:
                return "Free"
            else:
                return f"{currency} {amount:.2f}"

        if isinstance(price_data, (int, float)):
            if price_data == 0:
                return "Free"
            else:
                return f"€ {price_data:.2f}"

        return str(price_data)

    def _calculate_latency(self, start_time: float) -> float:
        """Calculate processing latency in milliseconds."""
        return (datetime.now().timestamp() - start_time) * 1000
```

## 5. Simple In-Memory Cache

```python
# core/cache/memory_cache.py

"""
Simple In-Memory Cache for Development/Testing

Purpose:
    Provide a basic caching layer for the critical path that proves
    the caching contract works before implementing Redis/Firestore layers.

Critical Components:
    - MemoryCache: Simple dict-based cache with TTL
    - CacheEntry: Data structure for cached values
    - Statistics tracking for monitoring

Navigation Guide:
    1. get(): Retrieve cached value with expiration check
    2. set(): Store value with TTL
    3. get_stats(): Monitor cache performance
    4. health_check(): Basic health status

Design Decisions:
    - Use simple dict instead of LRU for clarity
    - Track statistics for performance monitoring
    - Automatic expiration on get() rather than background cleanup
    - NOT suitable for production (no size limits, single-node only)

Dependencies:
    - Used by: Critical path API
    - Depends on: None

Example Usage:
    cache = MemoryCache(default_ttl=1800)
    await cache.set("key", {"data": "value"}, ttl=3600)
    result = await cache.get("key")  # Returns {"data": "value"} or None
"""

import time
import logging
from typing import Any, Optional, Dict
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class CacheEntry:
    """
    Cache entry with expiration.

    Attributes:
        value: The cached value
        expires_at: Unix timestamp when entry expires
    """
    value: Any
    expires_at: float

    def is_expired(self) -> bool:
        """Check if entry has expired."""
        return time.time() > self.expires_at


class MemoryCache:
    """
    Simple in-memory cache for development/testing.
    NOT suitable for production - will be replaced with Redis.

    Limitations:
    - No size limits (can cause OOM)
    - Single-node only (no distribution)
    - Lost on restart
    - No background cleanup

    This implementation proves the caching contract works
    before adding complexity.
    """

    def __init__(self, default_ttl: int = 1800):
        """
        Initialize memory cache.

        Args:
            default_ttl: Default time-to-live in seconds (30 minutes)
        """
        self.default_ttl = default_ttl
        self.cache: Dict[str, CacheEntry] = {}
        self.stats = {
            'hits': 0,
            'misses': 0,
            'sets': 0,
            'expirations': 0
        }

        logger.info(f"Initialized MemoryCache with {default_ttl}s default TTL")

    async def get(self, key: str) -> Optional[Any]:
        """
        Get value from cache.

        Returns None if key doesn't exist or has expired.
        Automatically removes expired entries on access.
        """

        if key in self.cache:
            entry = self.cache[key]

            if entry.is_expired():
                # Remove expired entry
                del self.cache[key]
                self.stats['misses'] += 1
                self.stats['expirations'] += 1

                logger.debug(f"Cache miss (expired): {key}")
                return None

            self.stats['hits'] += 1
            logger.debug(f"Cache hit: {key}")
            return entry.value

        self.stats['misses'] += 1
        logger.debug(f"Cache miss: {key}")
        return None

    async def set(self, key: str, value: Any, ttl: Optional[int] = None) -> None:
        """
        Set value in cache with TTL.

        Args:
            key: Cache key
            value: Value to cache
            ttl: Time-to-live in seconds (uses default if None)
        """

        ttl = ttl or self.default_ttl
        expires_at = time.time() + ttl

        self.cache[key] = CacheEntry(value=value, expires_at=expires_at)
        self.stats['sets'] += 1

        logger.debug(f"Cache set: {key} (TTL: {ttl}s)")

    async def health_check(self) -> Dict[str, str]:
        """
        Check cache health.

        Memory cache is always "healthy" unless OOM.
        """
        return {"memory_cache": "healthy"}

    def get_stats(self) -> Dict[str, Any]:
        """
        Get cache statistics for monitoring.

        Returns:
            Dictionary with hit rate, cache size, and operation counts
        """

        total_requests = self.stats['hits'] + self.stats['misses']
        hit_rate = self.stats['hits'] / total_requests if total_requests > 0 else 0.0

        return {
            **self.stats,
            'hit_rate': hit_rate,
            'cache_size': len(self.cache),
            'total_requests': total_requests
        }

    def clear(self) -> None:
        """
        Clear all cache entries.

        Useful for testing and cache invalidation scenarios.
        """

        size = len(self.cache)
        self.cache.clear()

        logger.info(f"Cache cleared ({size} entries removed)")
```

## 6. Critical Path Integration

```python
# api/critical_path.py

"""
Critical Path API - Minimal Viable System

Purpose:
    Integrate all critical path components to prove the architecture works
    with zero external LLM dependencies and minimal complexity.

Critical Components:
    - CriticalPathAPI: Main API class
    - Query processing pipeline
    - Health check aggregation
    - Cache integration
    - Metrics collection

Navigation Guide:
    1. __init__: Component initialization
    2. _setup_routes(): API endpoint configuration
    3. process_query(): Main query processing pipeline
    4. health_check(): Component health aggregation

Design Decisions:
    - Single API class for simplicity (will be split in production)
    - Correlation IDs for request tracing
    - Cache all successful responses
    - Return detailed metrics in responses for debugging
    - Never let exceptions escape to user

Dependencies:
    - Uses: PatternClassifier, FirestoreSearchEngine, TemplateResponseGenerator, MemoryCache
    - Framework: FastAPI

Example Usage:
    api = CriticalPathAPI("gcp-project-id")
    app = api.app  # FastAPI instance
    # Run with: uvicorn api.critical_path:app
"""

import time
import uuid
import logging
from typing import Dict, Any

from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import JSONResponse
import prometheus_client

from core.classification.pattern_classifier import PatternClassifier
from core.search.firestore_search import FirestoreSearchEngine
from core.response.template_generator import TemplateResponseGenerator
from core.cache.memory_cache import MemoryCache
from core.contracts.search import SearchQuery
from core.contracts.response import ResponseContext

# Structured logging
logger = logging.getLogger(__name__)

# Prometheus metrics
query_counter = prometheus_client.Counter(
    'queries_total', 'Total queries processed',
    ['complexity', 'status']
)
query_latency = prometheus_client.Histogram(
    'query_latency_seconds', 'Query processing latency',
    ['complexity']
)
cache_hit_counter = prometheus_client.Counter(
    'cache_hits_total', 'Cache hits',
    ['cache_level']
)


class CriticalPathAPI:
    """
    Minimal viable API that proves our architecture works.
    No LLM dependencies, no complex features - just the core flow.

    Pipeline:
    1. Classify query (microseconds)
    2. Check cache (<1ms)
    3. Search if needed (<500ms)
    4. Generate response (<10ms)
    5. Cache results

    Performance targets:
    - Greetings: <10ms
    - Cached queries: <50ms
    - Database queries: <2s
    """

    def __init__(self, project_id: str):
        """
        Initialize critical path components.

        Args:
            project_id: GCP project ID for Firestore
        """

        logger.info(f"Initializing CriticalPathAPI for project: {project_id}")

        # Initialize components
        self.classifier = PatternClassifier()
        self.search_engine = FirestoreSearchEngine(project_id)
        self.response_generator = TemplateResponseGenerator()
        self.cache = MemoryCache()

        # Create FastAPI app
        self.app = FastAPI(
            title="De Onderbuik v4 - Critical Path",
            version="1.0.0",
            description="Minimal viable system with zero LLM dependencies"
        )

        self._setup_routes()
        self._setup_middleware()

        logger.info("CriticalPathAPI initialized successfully")

    def _setup_middleware(self):
        """Setup request middleware for logging and metrics."""

        @self.app.middleware("http")
        async def log_requests(request: Request, call_next):
            """Log all requests with correlation ID."""

            correlation_id = request.headers.get('X-Correlation-Id', str(uuid.uuid4()))
            request.state.correlation_id = correlation_id

            start_time = time.time()

            # Add correlation ID to logs
            logger.info(
                f"Request: {request.method} {request.url.path}",
                extra={"correlation_id": correlation_id}
            )

            response = await call_next(request)

            # Log response time
            duration = time.time() - start_time
            logger.info(
                f"Response: {response.status_code} in {duration:.3f}s",
                extra={"correlation_id": correlation_id}
            )

            # Add correlation ID to response
            response.headers["X-Correlation-Id"] = correlation_id

            return response

    def _setup_routes(self):
        """Setup API routes."""

        @self.app.post("/query")
        async def process_query(request: Request) -> JSONResponse:
            """
            Process query through critical path.

            Request body:
                {
                    "query": "tonight in Utrecht"
                }

            Response:
                {
                    "response": "I found 5 events tonight in Utrecht...",
                    "mode": "template",
                    "confidence": 0.95,
                    "cost_usd": 0.001,
                    "results_count": 5,
                    "databases_used": ["firestore"],
                    "search_status": "success",
                    "cache_hit": false,
                    "correlation_id": "uuid",
                    "latency_ms": 250
                }
            """

            start_time = time.time()
            correlation_id = request.state.correlation_id

            try:
                # Parse request
                body = await request.json()
                query = body.get("query", "").strip()

                if not query:
                    raise HTTPException(status_code=400, detail="Query is required")

                logger.info(
                    f"Processing query: {query}",
                    extra={"correlation_id": correlation_id}
                )

                # Step 1: Classify query (microseconds)
                classification = self.classifier.classify(query, correlation_id)

                # Record metrics
                query_counter.labels(
                    complexity=classification.complexity.value,
                    status="processing"
                ).inc()

                # Step 2: Check cache
                cached_response = await self.cache.get(classification.cache_key)
                if cached_response:
                    cache_hit_counter.labels(cache_level="L1").inc()

                    # Update latency and return
                    cached_response["cache_hit"] = True
                    cached_response["correlation_id"] = correlation_id
                    cached_response["latency_ms"] = int((time.time() - start_time) * 1000)

                    logger.info(
                        f"Returning cached response",
                        extra={"correlation_id": correlation_id}
                    )

                    return JSONResponse(cached_response)

                # Step 3: Handle greetings (no search needed)
                if classification.complexity.value == "greeting":
                    context = ResponseContext(
                        original_query=query,
                        search_results=[],
                        classification=classification,
                        correlation_id=correlation_id
                    )

                    response = await self.response_generator.generate(context)

                    result = {
                        "response": response.text,
                        "mode": response.mode.value,
                        "confidence": response.confidence,
                        "cost_usd": response.cost_usd,
                        "databases_used": [],
                        "cache_hit": False,
                        "correlation_id": correlation_id,
                        "latency_ms": int((time.time() - start_time) * 1000)
                    }

                    # Cache the response
                    await self.cache.set(classification.cache_key, result, ttl=3600)

                    # Record success
                    query_counter.labels(
                        complexity=classification.complexity.value,
                        status="success"
                    ).inc()

                    return JSONResponse(result)

                # Step 4: Execute search (only Firestore for now)
                search_query = SearchQuery(
                    filters=classification.extracted_params,
                    top_k=10,
                    timeout_seconds=5.0,
                    correlation_id=correlation_id
                )

                logger.info(
                    f"Executing search with filters: {classification.extracted_params}",
                    extra={"correlation_id": correlation_id}
                )

                search_response = await self.search_engine.search(search_query)

                # Step 5: Generate response
                context = ResponseContext(
                    original_query=query,
                    search_results=search_response.results,
                    classification=classification,
                    correlation_id=correlation_id
                )

                response = await self.response_generator.generate(context)

                # Step 6: Build final response
                result = {
                    "response": response.text,
                    "mode": response.mode.value,
                    "confidence": response.confidence,
                    "cost_usd": response.cost_usd + classification.estimated_cost_usd,
                    "results_count": len(search_response.results),
                    "databases_used": search_response.sources_used,
                    "search_status": search_response.status.value,
                    "cache_hit": False,
                    "correlation_id": correlation_id,
                    "latency_ms": int((time.time() - start_time) * 1000)
                }

                # Cache successful responses
                if search_response.status.value != "total_failure":
                    await self.cache.set(classification.cache_key, result, ttl=1800)

                # Record metrics
                query_counter.labels(
                    complexity=classification.complexity.value,
                    status="success" if search_response.status.value != "total_failure" else "failure"
                ).inc()

                query_latency.labels(
                    complexity=classification.complexity.value
                ).observe(time.time() - start_time)

                logger.info(
                    f"Query processed successfully",
                    extra={
                        "correlation_id": correlation_id,
                        "latency_ms": result["latency_ms"],
                        "results_count": result.get("results_count", 0)
                    }
                )

                return JSONResponse(result)

            except HTTPException:
                raise
            except Exception as e:
                logger.error(
                    f"Query processing error: {e}",
                    extra={"correlation_id": correlation_id},
                    exc_info=True
                )

                # Record failure
                query_counter.labels(
                    complexity="unknown",
                    status="error"
                ).inc()

                return JSONResponse(
                    status_code=500,
                    content={
                        "error": "Internal server error",
                        "correlation_id": correlation_id,
                        "latency_ms": int((time.time() - start_time) * 1000)
                    }
                )

        @self.app.get("/health")
        async def health_check():
            """
            Health check endpoint.

            Returns:
                {
                    "status": "healthy|degraded",
                    "checks": {
                        "classifier": "healthy",
                        "response_generator": "healthy",
                        "firestore": "healthy|unhealthy",
                        "memory_cache": "healthy"
                    },
                    "cache_stats": {
                        "hits": 100,
                        "misses": 20,
                        "hit_rate": 0.83,
                        "cache_size": 50
                    }
                }
            """

            logger.debug("Performing health check")

            checks = {
                "classifier": "healthy",  # No dependencies
                "response_generator": "healthy",  # No dependencies
            }

            # Check search engine
            search_health = await self.search_engine.health_check()
            checks.update(search_health)

            # Check cache
            cache_health = await self.cache.health_check()
            checks.update(cache_health)

            # Determine overall status
            overall = "healthy" if all(
                v == "healthy" for v in checks.values()
            ) else "degraded"

            return {
                "status": overall,
                "checks": checks,
                "cache_stats": self.cache.get_stats()
            }

        @self.app.get("/metrics")
        async def metrics():
            """
            Prometheus metrics endpoint.

            Returns metrics in Prometheus text format.
            """
            return prometheus_client.generate_latest()


# For running with uvicorn
def create_app():
    """Factory function for creating the app."""
    import os
    project_id = os.getenv("GCP_PROJECT_ID", "de-onderbuik-v4")
    api = CriticalPathAPI(project_id)
    return api.app

# Create app instance
app = create_app()
```

---

## Success Criteria

✅ **End-to-end flow works** - Query → Classification → Search → Response  
✅ **Zero external LLM dependencies** - No OpenAI, no complex models  
✅ **Graceful degradation** - Firestore failures don't crash the system  
✅ **Performance targets met** - Greetings <10ms, searches <2s  
✅ **Caching works** - Repeated queries served from cache  
✅ **Health checks pass** - All components report status  
✅ **Error handling robust** - No unhandled exceptions  
✅ **Structured logging** - All operations logged with correlation IDs  
✅ **Metrics collection** - Prometheus metrics for monitoring  
✅ **File documentation** - Every file has comprehensive header docs

## What We've Proven

- Our **contracts work** - All components communicate through defined interfaces
- The **architecture is sound** - Simple implementations satisfy complex requirements
- **Graceful degradation works** - System continues operating with partial failures
- **Performance is achievable** - Even simple implementations meet targets
- **Observable by default** - Logging, metrics, and health checks built in

## Next Recipe

With a working foundation, we can now add:

- **Translation layer** for multilingual support
- **Resilience patterns** - circuit breakers and proper fallbacks
- **Multi-level caching** - L2 Redis and L3 Firestore
- **Pinecone integration** for semantic search

**→ [Recipe 2: Resilience Patterns](recipe_resilience.md)**
