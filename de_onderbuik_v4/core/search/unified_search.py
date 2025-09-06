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

from ..database.chromadb_manager import ChromaDBManager
from ..collections.events_collection import EventsCollection
from ..collections.cache_collection import CacheCollection
from ..collections.analytics_collection import AnalyticsCollection, EventType
from ..observability.structured_logger import get_logger
from .models import SearchIntent, SearchFilters, SearchRequest, SearchResult, SearchResponse
from .query_builder import QueryBuilder
from .result_ranker import ResultRanker

logger = get_logger(__name__)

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
                request.user_id,
                self.db_manager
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
