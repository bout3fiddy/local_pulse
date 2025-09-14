"""
Discovery Tool - Event Search Tool for LangGraph Orchestration

Purpose:
    Wraps existing search and ranking functionality to provide event
    discovery capabilities within the LangGraph orchestration framework.

Critical Components:
    - DiscoveryTool: Main tool class wrapping UnifiedSearchEngine
    - Cache integration for performance
    - User preference application
    - Result formatting for LangGraph state

Navigation Guide:
    1. Start with run() for main execution
    2. See _build_search_request() for query preparation
    3. Check _apply_user_preferences() for personalization
    4. Review _format_for_state() for LangGraph integration

Design Decisions:
    - Wrap existing search without modification
    - Cache results for repeated queries (30min TTL)
    - Apply user preferences from mem0
    - Return structured data for state updates

Dependencies:
    - Used by: ToolExecutor via ToolRegistry
    - Depends on: unified_search, result_ranker
    - External: None (wrapped services handle externals)

Example Usage:
    tool = DiscoveryTool(search_engine, ranker, cache)
    result = await tool.run(
        query="jazz concerts tonight",
        user_preferences={"city": "amsterdam"},
        user_language="en"
    )

Performance Notes:
    - Cache hit: <10ms
    - Uncached search: 100-500ms
    - Memory usage: <5MB per search
"""

from typing import Dict, Any, Optional, List
from datetime import datetime
import hashlib
import json

from ...contracts.tools import ToolContract, ToolMetadata, ToolResult, ToolType, DiscoveryToolInterface
from ...observability.structured_logger import get_logger


class DiscoveryTool(DiscoveryToolInterface):
    """Event discovery tool wrapping search and ranking."""

    name = "discovery_tool"
    description = "Search for events based on user criteria"

    # Tool metadata following contract
    metadata = ToolMetadata(
        tool_type=ToolType.DISCOVERY,
        cost_per_call=0.0,  # No external API cost
        avg_latency_ms=100,
        requires_auth=False,
        cacheable=True,
        cache_ttl_seconds=1800,  # 30 minutes
        description="Search for events based on user criteria",
        dependencies=["unified_search", "result_ranker"]
    )

    def __init__(self, search_engine=None, result_ranker=None, cache_manager=None):
        """
        Initialize Discovery Tool with search components.

        @param search_engine: Unified search engine
        @type search_engine: Optional[UnifiedSearchEngine]
        @param result_ranker: Result ranking service
        @type result_ranker: Optional[ResultRanker]
        @param cache_manager: Optional cache for results
        @type cache_manager: Optional[CacheManager]
        """
        self.search = search_engine
        self.ranker = result_ranker
        self.cache = cache_manager
        self.logger = get_logger(f"{__name__}.{self.__class__.__name__}")

    async def run(self, query: str, filters: Dict = None,
                  user_preferences: Dict = None,
                  user_language: str = "en",
                  **kwargs) -> ToolResult:
        """
        Execute event discovery search - LangGraph compatible interface.

        @param query: Search query text (in any language)
        @type query: str
        @param filters: Optional search filters
        @type filters: Optional[Dict]
        @param user_preferences: User preferences from mem0
        @type user_preferences: Optional[Dict]
        @param user_language: User's preferred language
        @type user_language: str
        @return: Tool result for state update
        @rtype: ToolResult
        """
        start_time = datetime.now()

        try:
            # Generate cache key
            cache_key = self._generate_cache_key(query, filters, user_preferences)

            # Check cache
            if self.cache:
                cached_result = await self._get_cached_result(cache_key)
                if cached_result:
                    self.logger.info(f"Cache hit for query: {query[:50]}...")
                    return self._format_for_state(cached_result, cached=True)

            # Build search request
            search_request = self._build_search_request(query, filters, user_preferences)

            # Execute search
            search_results = await self._execute_search(search_request)

            # Apply ranking with user preferences
            ranked_results = await self._apply_ranking(
                search_results,
                user_preferences,
                user_language
            )

            # Cache results
            if self.cache and ranked_results:
                await self._cache_results(cache_key, ranked_results)

            # Format for LangGraph state
            processing_time = int((datetime.now() - start_time).total_seconds() * 1000)
            
            return ToolResult(
                success=True,
                data={"results": ranked_results},
                metadata={
                    "result_count": len(ranked_results),
                    "cached": cached_result is not None,
                    "query": query[:50] + "..." if len(query) > 50 else query
                },
                processing_time_ms=processing_time,
                cached=cached_result is not None
            )

        except Exception as e:
            self.logger.error(f"Discovery tool failed: {e}", exc_info=True)
            processing_time = int((datetime.now() - start_time).total_seconds() * 1000)
            
            return ToolResult(
                success=False,
                error=str(e),
                error_type=type(e).__name__,
                data={"results": []},
                metadata={"query": query},
                processing_time_ms=processing_time
            )

    async def search(self, 
                    query: str,
                    filters: Optional[Dict] = None,
                    user_preferences: Optional[Dict] = None,
                    **kwargs) -> ToolResult:
        """
        Search for events based on criteria - Contract implementation.
        
        @param query: Search query text
        @type query: str
        @param filters: Optional search filters
        @type filters: Optional[Dict]
        @param user_preferences: User preferences for personalization
        @type user_preferences: Optional[Dict]
        @return: Search results
        @rtype: ToolResult
        """
        # Delegate to run method
        return await self.run(
            query=query,
            filters=filters,
            user_preferences=user_preferences,
            **kwargs
        )

    def get_schema(self) -> Dict[str, Any]:
        """Get the parameter schema for this tool."""
        return {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Search query text in any language"
                },
                "filters": {
                    "type": "object",
                    "description": "Optional search filters",
                    "properties": {
                        "location": {"type": "string"},
                        "price": {"type": "number"},
                        "date": {"type": "string"},
                        "genre": {"type": "string"}
                    }
                },
                "user_preferences": {
                    "type": "object",
                    "description": "User preferences from mem0"
                },
                "user_language": {
                    "type": "string",
                    "default": "en",
                    "description": "User's preferred language"
                }
            },
            "required": ["query"]
        }

    def _generate_cache_key(self, query: str, filters: Dict, preferences: Dict) -> str:
        """Generate deterministic cache key."""
        key_data = {
            "query": query.lower().strip(),
            "filters": filters or {},
            "preferences": {
                k: v for k, v in (preferences or {}).items()
                if k in ["city", "price_range", "genres"]
            }
        }
        key_string = json.dumps(key_data, sort_keys=True)
        return f"discovery:{hashlib.sha256(key_string.encode()).hexdigest()}"

    async def _get_cached_result(self, cache_key: str) -> Optional[List[Dict]]:
        """Get cached search results."""
        try:
            if hasattr(self.cache, 'get'):
                return await self.cache.get(cache_key)
            else:
                return None
        except Exception as e:
            self.logger.warning(f"Cache retrieval failed: {e}")
            return None

    async def _cache_results(self, cache_key: str, results: List[Dict]) -> None:
        """Cache search results."""
        try:
            if hasattr(self.cache, 'set'):
                await self.cache.set(
                    cache_key,
                    results,
                    ttl=self.metadata["cache_ttl_seconds"]
                )
        except Exception as e:
            self.logger.warning(f"Cache storage failed: {e}")

    def _build_search_request(self, query: str, filters: Dict, preferences: Dict) -> Dict:
        """Build search request from parameters."""
        # Merge filters with user preferences
        merged_filters = filters or {}

        if preferences:
            if "city" in preferences and "location" not in merged_filters:
                merged_filters["location"] = preferences["city"]
            if "price_range" in preferences and "price" not in merged_filters:
                merged_filters["price"] = preferences["price_range"]

        return {
            "query": query,
            "filters": merged_filters,
            "limit": merged_filters.get("limit", 10),
            "include_past_events": merged_filters.get("include_past", False)
        }

    async def _execute_search(self, search_request: Dict) -> List[Dict]:
        """Execute the actual search."""
        if not self.search:
            self.logger.warning("No search engine configured")
            return []

        try:
            # Use existing unified search engine
            if hasattr(self.search, 'search'):
                results = await self.search.search(search_request)
                # Convert SearchResult objects to dicts if needed
                if results and hasattr(results[0], 'model_dump'):
                    return [r.model_dump() for r in results]
                return results
            else:
                self.logger.warning("Search engine has no 'search' method")
                return []
                
        except Exception as e:
            self.logger.error(f"Search execution failed: {e}", exc_info=True)
            return []

    async def _apply_ranking(self, results: List[Dict],
                            preferences: Dict,
                            language: str) -> List[Dict]:
        """Apply ranking with user preferences."""
        if not results:
            return []

        try:
            if self.ranker:
                # Use the result ranker with preferences
                ranking_context = {
                    "user_preferences": preferences or {},
                    "language": language,
                    "time_context": datetime.now()
                }

                ranked = await self.ranker.rank(results, ranking_context)
                return ranked[:10]  # Top 10 results
            else:
                # Simple fallback ranking by relevance score
                return sorted(results, 
                             key=lambda x: x.get('relevance_score', 0), 
                             reverse=True)[:10]
                
        except Exception as e:
            self.logger.warning(f"Ranking failed, using original order: {e}")
            return results[:10]

    def _format_for_state(self, results: List[Dict],
                         cached: bool = False,
                         processing_time_ms: int = 0) -> Dict[str, Any]:
        """Format results for LangGraph state update."""
        return {
            "success": True,
            "results": results,
            "metadata": {
                "result_count": len(results),
                "cached": cached,
                "processing_time_ms": processing_time_ms,
                "timestamp": datetime.now().isoformat(),
                "tool": self.name
            }
        }

    def is_healthy(self) -> bool:
        """Check if the tool is healthy and ready to use."""
        # Basic health check - could be expanded
        return self.search is not None
