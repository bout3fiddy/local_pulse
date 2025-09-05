# Recipe 010: Unified Search Engine - ChromaDB Native Search

## Overview

**Purpose**: Implement the unified search engine that leverages ChromaDB's native hybrid search capabilities, eliminating the need for separate vector and structured database queries with result fusion.

**Key Innovation**: Single-query hybrid search combining semantic vectors and metadata filters, achieving <200ms response times with relevance ranking.

## Architecture Context

From ARCHITECTURE_SUMMARY.md:

- Native hybrid search without result fusion
- Single unified query for semantic + structured
- Atomic operations guarantee consistency
- No synchronization issues between databases

## Prerequisites

- Recipe 006-009 completed (all collections ready)
- Events collection populated with data

## Location

Create these files:

```
de_onderbuik_v4/
├── core/
│   ├── search/
│   │   ├── unified_search.py       # Main search engine (250 lines)
│   │   ├── query_builder.py        # Query construction (200 lines)
│   │   ├── result_ranker.py        # Result ranking (200 lines)
│   │   └── search_analytics.py     # Search metrics (150 lines)
```

## Implementation Instructions

### Step 1: Implement Unified Search Engine

Create `core/search/unified_search.py`:

```python
"""
Unified Search Engine - ChromaDB Native Hybrid Search

Purpose:
    Single search interface combining semantic and structured
    queries in one atomic operation with intelligent ranking.

Critical Components:
    - UnifiedSearchEngine: Main search orchestrator
    - SearchRequest: Standardized query structure
    - SearchResponse: Enriched results with metadata
    - RelevanceScorer: Multi-factor ranking

Navigation Guide:
    1. Search request/response models (lines 40-120)
    2. Main search method (lines 121-220)
    3. Result processing (lines 221-300)
    4. Caching integration (lines 301-350)

Design Decisions:
    - Single ChromaDB query for all searches
    - Multi-factor relevance scoring
    - Automatic query expansion
    - Trade-off: Query complexity vs single operation

Dependencies:
    - Used by: API endpoints, Main Agent
    - Depends on: ChromaDB collections
    - External: None

Example Usage:
    engine = UnifiedSearchEngine(db_manager)

    results = await engine.search(
        query="jazz concerts tonight under €30",
        user_id="usr_123",
        limit=10
    )

Performance Notes:
    - Cached query: <10ms
    - Simple search: <100ms
    - Complex search with filters: <200ms
    - Query expansion: +20ms
"""

from typing import Optional, List, Dict, Any, Tuple
from datetime import datetime, timedelta
from dataclasses import dataclass, field
from enum import Enum
import hashlib
import json

from ..database.chromadb_manager import ChromaDBManager
from ..collections.events_collection import EventsCollection
from ..collections.cache_collection import CacheCollection
from ..collections.analytics_collection import AnalyticsCollection, EventType
from ..observability.structured_logger import get_logger
from .query_builder import QueryBuilder
from .result_ranker import ResultRanker

logger = get_logger(__name__)

# ============================================================================
# SEARCH MODELS
# ============================================================================

class SearchIntent(str, Enum):
    """Search intent classification."""
    DISCOVERY = "discovery"       # Broad exploration
    SPECIFIC = "specific"         # Looking for specific event
    FILTERED = "filtered"         # Heavy filtering criteria
    RECOMMENDATION = "recommendation"  # Personalized suggestions

@dataclass
class SearchFilters:
    """Structured search filters."""
    date_from: Optional[datetime] = None
    date_to: Optional[datetime] = None
    city: Optional[str] = None
    categories: List[str] = field(default_factory=list)
    price_min: Optional[float] = None
    price_max: Optional[float] = None
    venue: Optional[str] = None
    artists: List[str] = field(default_factory=list)
    capacity_min: Optional[int] = None

    def to_where_clause(self) -> Dict[str, Any]:
        """Convert to ChromaDB where clause."""
        where = {}

        if self.date_from and self.date_to:
            where["date"] = {
                "$gte": self.date_from.isoformat(),
                "$lte": self.date_to.isoformat()
            }
        elif self.date_from:
            where["date"] = {"$gte": self.date_from.isoformat()}
        elif self.date_to:
            where["date"] = {"$lte": self.date_to.isoformat()}

        if self.city:
            where["city"] = self.city

        if self.categories:
            where["category"] = {"$in": self.categories}

        if self.price_min is not None or self.price_max is not None:
            price_filter = {}
            if self.price_min is not None:
                price_filter["$gte"] = self.price_min
            if self.price_max is not None:
                price_filter["$lte"] = self.price_max
            where["price"] = price_filter

        if self.venue:
            where["venue"] = {"$contains": self.venue}

        if self.capacity_min:
            where["capacity"] = {"$gte": self.capacity_min}

        return where

@dataclass
class SearchRequest:
    """Complete search request."""
    query: Optional[str] = None  # Natural language query
    filters: SearchFilters = field(default_factory=SearchFilters)
    user_id: Optional[str] = None
    session_id: Optional[str] = None
    intent: Optional[SearchIntent] = None
    limit: int = 10
    offset: int = 0
    expand_query: bool = True
    use_cache: bool = True

    def cache_key(self) -> str:
        """Generate cache key for request."""
        key_parts = [
            self.query or "",
            json.dumps(self.filters.__dict__, default=str, sort_keys=True),
            str(self.limit),
            str(self.offset)
        ]
        key_str = "|".join(key_parts)
        return f"search:{hashlib.md5(key_str.encode()).hexdigest()}"

@dataclass
class SearchResult:
    """Single search result with metadata."""
    event_id: str
    title: str
    date: datetime
    venue: str
    price: float

    # Relevance scoring
    relevance_score: float = 0.0
    semantic_score: float = 0.0

    # Additional metadata
    category: Optional[str] = None
    artists: List[str] = field(default_factory=list)
    distance_km: Optional[float] = None

    # Enrichment data
    venue_rating: Optional[float] = None
    tickets_available: Optional[int] = None

    # Explanation
    match_reasons: List[str] = field(default_factory=list)

@dataclass
class SearchResponse:
    """Complete search response."""
    results: List[SearchResult]
    total_count: int
    search_time_ms: float
    cache_hit: bool = False
    query_expansion: Optional[str] = None
    filters_applied: Optional[Dict] = None

# ============================================================================
# UNIFIED SEARCH ENGINE
# ============================================================================

class UnifiedSearchEngine:
    """
    ChromaDB native hybrid search implementation.

    Combines semantic and structured search in single
    atomic queries with intelligent result ranking.
    """

    def __init__(self, db_manager: ChromaDBManager):
        """Initialize search engine."""
        self.db_manager = db_manager
        self.events = EventsCollection(db_manager)
        self.cache = CacheCollection(db_manager, default_ttl=300)
        self.analytics = AnalyticsCollection(db_manager)
        self.query_builder = QueryBuilder()
        self.result_ranker = ResultRanker()
        self.initialized = False

    async def initialize(self):
        """Initialize all components."""
        if not self.initialized:
            await self.events.initialize()
            await self.cache.initialize()
            await self.analytics.initialize()
            self.initialized = True
            logger.info("Unified search engine initialized")

    async def search(self, request: SearchRequest) -> SearchResponse:
        """
        Execute unified search with caching.

        @param request: Search request
        @return: Search response with ranked results
        """
        await self.initialize()

        start_time = datetime.now()

        # Check cache if enabled
        if request.use_cache:
            cache_key = request.cache_key()
            cached_result = await self.cache.get(cache_key)
            if cached_result:
                # Record cache hit
                await self.analytics.record_event(
                    EventType.CACHE_HIT,
                    user_id=request.user_id,
                    session_id=request.session_id,
                    metadata={"query": request.query}
                )

                response = SearchResponse(**cached_result)
                response.cache_hit = True
                return response

        # Detect intent if not provided
        if not request.intent:
            request.intent = self._detect_intent(request)

        # Expand query if requested
        expanded_query = None
        if request.expand_query and request.query:
            expanded_query = self.query_builder.expand_query(
                request.query,
                request.intent
            )

        # Build ChromaDB query
        query_params = self._build_chromadb_query(
            request,
            expanded_query
        )

        # Execute search
        raw_results = await self.events.collection.query(**query_params)

        # Process and rank results
        results = self._process_results(
            raw_results,
            request
        )

        # Apply personalized ranking
        if request.user_id:
            results = await self.result_ranker.personalize_results(
                results,
                request.user_id
            )

        # Build response
        search_time = (datetime.now() - start_time).total_seconds() * 1000

        response = SearchResponse(
            results=results[:request.limit],
            total_count=len(results),
            search_time_ms=search_time,
            cache_hit=False,
            query_expansion=expanded_query,
            filters_applied=request.filters.to_where_clause()
        )

        # Cache response
        if request.use_cache:
            await self.cache.set(
                cache_key,
                response.__dict__,
                ttl_seconds=300
            )

        # Record analytics
        await self.analytics.record_event(
            EventType.QUERY,
            user_id=request.user_id,
            session_id=request.session_id,
            metadata={
                "query": request.query,
                "filters": request.filters.__dict__,
                "result_count": len(results),
                "intent": request.intent.value
            },
            duration_ms=search_time
        )

        logger.info(
            f"Search completed in {search_time:.2f}ms",
            extra={
                "query": request.query,
                "results": len(results),
                "cache_hit": False,
                "user_id": request.user_id
            }
        )

        return response

    def _detect_intent(self, request: SearchRequest) -> SearchIntent:
        """
        Detect search intent from request.

        @param request: Search request
        @return: Detected intent
        """
        # Simple heuristics for intent detection
        # In production, could use ML classifier

        if not request.query and not request.filters.date_from:
            return SearchIntent.DISCOVERY

        if request.filters.price_max or request.filters.categories:
            return SearchIntent.FILTERED

        if request.query and len(request.query.split()) > 5:
            return SearchIntent.SPECIFIC

        return SearchIntent.DISCOVERY

    def _build_chromadb_query(self,
                             request: SearchRequest,
                             expanded_query: Optional[str]) -> Dict[str, Any]:
        """
        Build ChromaDB query parameters.

        @param request: Search request
        @param expanded_query: Expanded query text
        @return: ChromaDB query parameters
        """
        query_params = {
            "n_results": request.limit + request.offset + 20,  # Extra for ranking
            "include": ["metadatas", "documents", "distances"]
        }

        # Add semantic search if query provided
        if request.query or expanded_query:
            query_text = expanded_query or request.query
            query_params["query_texts"] = [query_text]

        # Add metadata filters
        where_clause = request.filters.to_where_clause()
        if where_clause:
            query_params["where"] = where_clause

        # Add status filter (always show only published events)
        if "where" not in query_params:
            query_params["where"] = {}
        query_params["where"]["status"] = "published"

        return query_params

    def _process_results(self,
                        raw_results: Any,
                        request: SearchRequest) -> List[SearchResult]:
        """
        Process raw ChromaDB results into SearchResults.

        @param raw_results: ChromaDB query results
        @param request: Original request for context
        @return: Processed search results
        """
        results = []

        if not raw_results.ids or not raw_results.ids[0]:
            return results

        for i in range(len(raw_results.ids[0])):
            metadata = raw_results.metadatas[0][i]

            # Build search result
            result = SearchResult(
                event_id=metadata["id"],
                title=metadata["title"],
                date=datetime.fromisoformat(metadata["date"]),
                venue=metadata["venue"],
                price=metadata.get("price", 0),
                category=metadata.get("category"),
                venue_rating=metadata.get("venue_rating")
            )

            # Add semantic score if available
            if raw_results.distances:
                # ChromaDB returns distance, convert to similarity
                distance = raw_results.distances[0][i]
                result.semantic_score = 1.0 / (1.0 + distance)

            # Calculate relevance score
            result.relevance_score = self.result_ranker.calculate_relevance(
                result,
                request
            )

            # Add match reasons
            result.match_reasons = self._get_match_reasons(
                result,
                request
            )

            results.append(result)

        # Sort by relevance
        results.sort(key=lambda x: x.relevance_score, reverse=True)

        # Apply offset
        if request.offset:
            results = results[request.offset:]

        return results

    def _get_match_reasons(self,
                          result: SearchResult,
                          request: SearchRequest) -> List[str]:
        """
        Generate human-readable match reasons.

        @param result: Search result
        @param request: Search request
        @return: List of match reasons
        """
        reasons = []

        if result.semantic_score > 0.8:
            reasons.append("Highly relevant to your search")

        if request.filters.price_max and result.price <= request.filters.price_max:
            reasons.append(f"Within budget (€{result.price})")

        if request.filters.city and result.venue:
            reasons.append(f"In {request.filters.city}")

        if result.venue_rating and result.venue_rating >= 4.0:
            reasons.append(f"Highly rated venue ({result.venue_rating}★)")

        return reasons
```

### Step 2: Implement Query Builder

Create `core/search/query_builder.py`:

```python
"""
Query Builder - Intelligent Query Construction

Purpose:
    Builds optimized ChromaDB queries with expansion,
    synonyms, and intent-based modifications.

Critical Components:
    - QueryBuilder: Main query construction
    - QueryExpander: Semantic expansion
    - FilterExtractor: Extract filters from text

Navigation Guide:
    1. Query expansion logic (lines 40-120)
    2. Filter extraction (lines 121-200)
    3. Synonym handling (lines 201-250)

Design Decisions:
    - Rule-based expansion for predictability
    - Common synonyms for event terms
    - Date parsing from natural language
    - Trade-off: Complexity vs precision

Dependencies:
    - Used by: Unified search engine
    - Depends on: NLP utilities
    - External: None

Example Usage:
    builder = QueryBuilder()

    expanded = builder.expand_query(
        "jazz tonight",
        intent=SearchIntent.DISCOVERY
    )

    filters = builder.extract_filters(
        "concerts under 30 euros next week"
    )

Performance Notes:
    - Query expansion: <20ms
    - Filter extraction: <30ms
    - Date parsing: <10ms
"""

from typing import Optional, Dict, List, Any, Tuple
from datetime import datetime, timedelta, time
import re
from dataclasses import dataclass

from .unified_search import SearchIntent, SearchFilters
from ..observability.structured_logger import get_logger

logger = get_logger(__name__)

# ============================================================================
# QUERY EXPANSION DATA
# ============================================================================

# Synonym mappings for common terms
SYNONYMS = {
    "concert": ["show", "performance", "gig", "live music"],
    "tonight": ["today", "this evening", "vandaag", "vanavond"],
    "tomorrow": ["morgen"],
    "weekend": ["saturday", "sunday", "zaterdag", "zondag"],
    "jazz": ["jazz music", "jazz concert", "jazz show"],
    "cheap": ["budget", "affordable", "goedkoop", "under 20"],
    "free": ["gratis", "no cost", "0 euro"],
}

# Category mappings
CATEGORY_KEYWORDS = {
    "music": ["concert", "show", "performance", "band", "dj", "live"],
    "arts": ["art", "gallery", "exhibition", "museum", "kunst"],
    "theater": ["theater", "play", "drama", "musical", "toneel"],
    "food": ["dinner", "restaurant", "food", "cuisine", "eten"],
    "sports": ["match", "game", "sport", "football", "voetbal"],
}

# ============================================================================
# QUERY BUILDER
# ============================================================================

class QueryBuilder:
    """
    Intelligent query construction and expansion.

    Builds optimized queries for ChromaDB with semantic
    expansion and natural language filter extraction.
    """

    def expand_query(self,
                    query: str,
                    intent: SearchIntent) -> str:
        """
        Expand query with synonyms and related terms.

        @param query: Original query
        @param intent: Search intent
        @return: Expanded query
        """
        if not query:
            return ""

        query_lower = query.lower()
        expanded_terms = [query]

        # Add synonyms
        for base_term, synonyms in SYNONYMS.items():
            if base_term in query_lower:
                # Add first 2 synonyms to avoid over-expansion
                expanded_terms.extend(synonyms[:2])

        # Intent-based expansion
        if intent == SearchIntent.DISCOVERY:
            # Broader expansion for discovery
            expanded_terms.append("events happening")
            expanded_terms.append("what's on")
        elif intent == SearchIntent.RECOMMENDATION:
            # Add personalization hints
            expanded_terms.append("recommended")
            expanded_terms.append("you might like")

        # Join unique terms
        unique_terms = []
        seen = set()
        for term in expanded_terms:
            term_lower = term.lower()
            if term_lower not in seen:
                unique_terms.append(term)
                seen.add(term_lower)

        expanded = " ".join(unique_terms)

        logger.debug(
            f"Query expanded: '{query}' -> '{expanded}'",
            extra={"original": query, "expanded": expanded}
        )

        return expanded

    def extract_filters(self, text: str) -> SearchFilters:
        """
        Extract structured filters from natural language.

        @param text: Natural language text
        @return: Extracted filters
        """
        filters = SearchFilters()
        text_lower = text.lower()

        # Extract dates
        dates = self._extract_dates(text_lower)
        if dates:
            filters.date_from = dates[0]
            if len(dates) > 1:
                filters.date_to = dates[1]
            else:
                # Single date means that specific day
                filters.date_to = dates[0].replace(hour=23, minute=59)

        # Extract price
        price = self._extract_price(text_lower)
        if price:
            if "under" in text_lower or "less than" in text_lower or "max" in text_lower:
                filters.price_max = price
            elif "over" in text_lower or "more than" in text_lower or "min" in text_lower:
                filters.price_min = price
            else:
                # Assume it's a maximum
                filters.price_max = price

        # Extract categories
        categories = self._extract_categories(text_lower)
        if categories:
            filters.categories = categories

        # Extract city
        city = self._extract_city(text_lower)
        if city:
            filters.city = city

        return filters

    def _extract_dates(self, text: str) -> List[datetime]:
        """Extract date references from text."""
        dates = []
        now = datetime.now()

        # Today/tonight
        if any(word in text for word in ["today", "tonight", "vandaag", "vanavond"]):
            dates.append(now.replace(hour=0, minute=0, second=0))

        # Tomorrow
        elif any(word in text for word in ["tomorrow", "morgen"]):
            tomorrow = now + timedelta(days=1)
            dates.append(tomorrow.replace(hour=0, minute=0, second=0))

        # This weekend
        elif "weekend" in text or "this weekend" in text:
            days_until_saturday = (5 - now.weekday()) % 7
            if days_until_saturday == 0:  # Today is Saturday
                saturday = now
            else:
                saturday = now + timedelta(days=days_until_saturday)

            dates.append(saturday.replace(hour=0, minute=0, second=0))
            dates.append((saturday + timedelta(days=1)).replace(hour=23, minute=59))

        # Next week
        elif "next week" in text:
            next_monday = now + timedelta(days=(7 - now.weekday()))
            next_sunday = next_monday + timedelta(days=6)
            dates.append(next_monday.replace(hour=0, minute=0, second=0))
            dates.append(next_sunday.replace(hour=23, minute=59))

        # This week
        elif "this week" in text:
            monday = now - timedelta(days=now.weekday())
            sunday = monday + timedelta(days=6)
            dates.append(monday.replace(hour=0, minute=0, second=0))
            dates.append(sunday.replace(hour=23, minute=59))

        return dates

    def _extract_price(self, text: str) -> Optional[float]:
        """Extract price from text."""
        # Pattern for price extraction
        price_patterns = [
            r'€\s*(\d+(?:\.\d{2})?)',  # €25 or €25.50
            r'(\d+(?:\.\d{2})?)\s*€',  # 25€ or 25.50€
            r'(\d+(?:\.\d{2})?)\s*euro',  # 25 euro
            r'(\d+(?:\.\d{2})?)\s*eur',  # 25 eur
        ]

        for pattern in price_patterns:
            match = re.search(pattern, text)
            if match:
                try:
                    return float(match.group(1))
                except ValueError:
                    pass

        return None

    def _extract_categories(self, text: str) -> List[str]:
        """Extract event categories from text."""
        categories = []

        for category, keywords in CATEGORY_KEYWORDS.items():
            if any(keyword in text for keyword in keywords):
                categories.append(category)

        return categories

    def _extract_city(self, text: str) -> Optional[str]:
        """Extract city from text."""
        # Common Dutch cities
        cities = [
            "amsterdam", "rotterdam", "den haag", "utrecht",
            "eindhoven", "groningen", "tilburg", "almere",
            "breda", "nijmegen", "haarlem", "arnhem"
        ]

        for city in cities:
            if city in text:
                # Capitalize properly
                return city.title().replace("Den Haag", "The Hague")

        return None
```

### Step 3: Implement Result Ranker

Create `core/search/result_ranker.py`:

```python
"""
Result Ranker - Multi-factor Relevance Scoring

Purpose:
    Ranks search results using multiple factors including
    semantic similarity, user preferences, and popularity.

Critical Components:
    - ResultRanker: Main ranking logic
    - RelevanceCalculator: Score computation
    - PersonalizationEngine: User-specific ranking

Navigation Guide:
    1. Relevance calculation (lines 40-120)
    2. Personalization logic (lines 121-200)
    3. Popularity scoring (lines 201-250)

Design Decisions:
    - Multi-factor scoring with weights
    - User history influences ranking
    - Recency boost for upcoming events
    - Trade-off: Personalization vs discovery

Dependencies:
    - Used by: Unified search engine
    - Depends on: User preferences
    - External: None

Example Usage:
    ranker = ResultRanker()

    score = ranker.calculate_relevance(
        result,
        request
    )

    personalized = await ranker.personalize_results(
        results,
        user_id
    )

Performance Notes:
    - Score calculation: <1ms per result
    - Personalization: <10ms for 20 results
    - Sorting: <5ms for 100 results
"""

from typing import List, Dict, Any, Optional
from datetime import datetime, timedelta
from dataclasses import dataclass
import math

from .unified_search import SearchResult, SearchRequest
from ..collections.users_collection import UsersCollection
from ..database.chromadb_manager import ChromaDBManager
from ..observability.structured_logger import get_logger

logger = get_logger(__name__)

# ============================================================================
# SCORING WEIGHTS
# ============================================================================

@dataclass
class ScoringWeights:
    """Weights for relevance factors."""
    semantic_similarity: float = 0.35
    price_match: float = 0.15
    date_proximity: float = 0.15
    venue_rating: float = 0.10
    category_match: float = 0.10
    popularity: float = 0.10
    personalization: float = 0.05

    def normalize(self):
        """Ensure weights sum to 1.0."""
        total = (
            self.semantic_similarity + self.price_match +
            self.date_proximity + self.venue_rating +
            self.category_match + self.popularity +
            self.personalization
        )
        if total > 0:
            scale = 1.0 / total
            self.semantic_similarity *= scale
            self.price_match *= scale
            self.date_proximity *= scale
            self.venue_rating *= scale
            self.category_match *= scale
            self.popularity *= scale
            self.personalization *= scale

# ============================================================================
# RESULT RANKER
# ============================================================================

class ResultRanker:
    """
    Multi-factor result ranking engine.

    Combines semantic scores with user preferences,
    popularity, and contextual factors for optimal ranking.
    """

    def __init__(self, weights: Optional[ScoringWeights] = None):
        """
        Initialize ranker with scoring weights.

        @param weights: Custom scoring weights
        """
        self.weights = weights or ScoringWeights()
        self.weights.normalize()
        self.users_collection = None

    def calculate_relevance(self,
                          result: SearchResult,
                          request: SearchRequest) -> float:
        """
        Calculate multi-factor relevance score.

        @param result: Search result
        @param request: Search request
        @return: Relevance score (0-1)
        """
        score = 0.0

        # Semantic similarity (if available)
        if result.semantic_score:
            score += result.semantic_score * self.weights.semantic_similarity

        # Price match
        price_score = self._calculate_price_score(result, request.filters)
        score += price_score * self.weights.price_match

        # Date proximity
        date_score = self._calculate_date_score(result.date)
        score += date_score * self.weights.date_proximity

        # Venue rating
        if result.venue_rating:
            rating_score = result.venue_rating / 5.0  # Normalize to 0-1
            score += rating_score * self.weights.venue_rating

        # Category match (if filters specified)
        if request.filters.categories and result.category:
            if result.category in request.filters.categories:
                score += 1.0 * self.weights.category_match

        # Popularity (simplified - could use real metrics)
        if result.tickets_available:
            popularity = 1.0 - (result.tickets_available / 100.0)
            score += min(popularity, 1.0) * self.weights.popularity

        return min(score, 1.0)  # Cap at 1.0

    async def personalize_results(self,
                                 results: List[SearchResult],
                                 user_id: str,
                                 db_manager: Optional[ChromaDBManager] = None) -> List[SearchResult]:
        """
        Apply user-specific personalization to results.

        @param results: Search results to personalize
        @param user_id: User identifier
        @param db_manager: Database manager
        @return: Personalized results
        """
        if not db_manager:
            return results

        if not self.users_collection:
            self.users_collection = UsersCollection(db_manager)
            await self.users_collection.initialize()

        # Get user preferences
        user = await self.users_collection.get_user(user_id)
        if not user:
            return results

        # Apply personalization
        for result in results:
            personal_score = 0.0

            # Category preference
            if result.category in user.preferences.categories:
                personal_score += 0.5

            # Price range preference
            if (user.preferences.price_range_min <= result.price <=
                user.preferences.price_range_max):
                personal_score += 0.3

            # Favorite venues
            if any(venue in result.venue for venue in user.favorite_venues):
                personal_score += 0.2

            # Add personalization to overall score
            result.relevance_score += personal_score * self.weights.personalization

        # Re-sort by updated scores
        results.sort(key=lambda x: x.relevance_score, reverse=True)

        logger.debug(
            f"Personalized results for user {user_id}",
            extra={"user_id": user_id, "count": len(results)}
        )

        return results

    def _calculate_price_score(self,
                              result: SearchResult,
                              filters: Any) -> float:
        """
        Calculate price match score.

        @param result: Search result
        @param filters: Search filters
        @return: Price score (0-1)
        """
        if not filters.price_max:
            return 0.5  # Neutral if no price filter

        if result.price <= filters.price_max:
            # Better score for lower prices within budget
            if filters.price_max > 0:
                return 1.0 - (result.price / filters.price_max) * 0.5
            return 1.0
        else:
            # Penalty for over budget
            overage = (result.price - filters.price_max) / filters.price_max
            return max(0, 1.0 - overage)

    def _calculate_date_score(self, event_date: datetime) -> float:
        """
        Calculate date proximity score.

        @param event_date: Event date
        @return: Date score (0-1)
        """
        now = datetime.now()
        days_until = (event_date - now).days

        if days_until < 0:
            # Past event
            return 0.0
        elif days_until == 0:
            # Today - highest priority
            return 1.0
        elif days_until <= 3:
            # Next 3 days - high priority
            return 0.9 - (days_until * 0.1)
        elif days_until <= 7:
            # This week
            return 0.7 - ((days_until - 3) * 0.05)
        elif days_until <= 30:
            # This month
            return 0.5 - ((days_until - 7) * 0.01)
        else:
            # Far future
            return 0.2

    def boost_diverse_results(self,
                             results: List[SearchResult],
                             diversity_factor: float = 0.2) -> List[SearchResult]:
        """
        Boost diversity in top results.

        @param results: Search results
        @param diversity_factor: How much to boost diversity
        @return: Diversified results
        """
        if len(results) < 3:
            return results

        # Track seen categories and venues
        seen_categories = set()
        seen_venues = set()

        diversified = []

        for result in results:
            # Apply penalty if category/venue already seen in top results
            diversity_penalty = 0.0

            if result.category in seen_categories:
                diversity_penalty += diversity_factor * 0.5

            if result.venue in seen_venues:
                diversity_penalty += diversity_factor * 0.5

            # Adjust score
            result.relevance_score *= (1.0 - diversity_penalty)

            diversified.append(result)

            # Track for next iterations (only top 5)
            if len(diversified) < 5:
                seen_categories.add(result.category)
                seen_venues.add(result.venue)

        # Re-sort
        diversified.sort(key=lambda x: x.relevance_score, reverse=True)

        return diversified
```

## Validation Checklist

- [ ] Single ChromaDB query for all searches
- [ ] Hybrid search works (semantic + filters)
- [ ] Results ranked by multiple factors
- [ ] Query expansion improves results
- [ ] Natural language filter extraction works
- [ ] Personalization applies user preferences
- [ ] Cache provides <10ms responses
- [ ] Analytics tracks all searches
- [ ] All files under 300 lines

## Testing Requirements

```python
"""Test unified search engine."""

import pytest
from datetime import datetime, timedelta

@pytest.mark.asyncio
async def test_unified_search():
    """Test basic unified search."""
    engine = UnifiedSearchEngine(db_manager)
    await engine.initialize()

    request = SearchRequest(
        query="jazz concerts",
        filters=SearchFilters(
            city="Amsterdam",
            price_max=30
        ),
        limit=10
    )

    response = await engine.search(request)

    assert response.results
    assert response.search_time_ms < 200
    assert all(r.price <= 30 for r in response.results)

@pytest.mark.asyncio
async def test_query_expansion():
    """Test query expansion."""
    builder = QueryBuilder()

    expanded = builder.expand_query(
        "cheap jazz tonight",
        SearchIntent.DISCOVERY
    )

    assert "jazz" in expanded
    assert any(syn in expanded for syn in ["affordable", "budget"])
    assert any(time in expanded for time in ["today", "this evening"])

@pytest.mark.asyncio
async def test_natural_language_filters():
    """Test filter extraction from text."""
    builder = QueryBuilder()

    filters = builder.extract_filters(
        "concerts under 30 euros tomorrow in amsterdam"
    )

    assert filters.price_max == 30
    assert filters.city == "Amsterdam"
    assert filters.date_from is not None

@pytest.mark.asyncio
async def test_result_ranking():
    """Test multi-factor ranking."""
    ranker = ResultRanker()

    result = SearchResult(
        event_id="evt_123",
        title="Jazz Night",
        date=datetime.now() + timedelta(days=1),
        venue="Paradiso",
        price=25.0,
        semantic_score=0.9,
        venue_rating=4.5
    )

    request = SearchRequest(
        query="jazz",
        filters=SearchFilters(price_max=30)
    )

    score = ranker.calculate_relevance(result, request)

    assert 0 <= score <= 1
    assert score > 0.5  # Should be highly relevant
```

## Expected Outcomes

1. **Single Query**: All searches in one ChromaDB operation
2. **<200ms Latency**: Fast response times
3. **Relevant Results**: Multi-factor ranking works
4. **Natural Language**: Filters extracted from text
5. **Personalization**: User preferences applied

## Next Steps

After completing Recipe 010:

1. Proceed to Recipe 011 (Data Population)
2. Implement search analytics dashboard
3. Add A/B testing for ranking
4. Build recommendation engine

---

_"The best search is invisible—it just works."_
