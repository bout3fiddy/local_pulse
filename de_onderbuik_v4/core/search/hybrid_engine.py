"""
PURPOSE: Hybrid search engine combining semantic and structured search using ChromaDB
CRITICAL COMPONENTS: HybridSearchEngine orchestrating unified ChromaDB queries
NAVIGATION: Main search interface used by API endpoints
DESIGN DECISIONS:
    - Single database query (ChromaDB handles both vector and metadata)
    - Unified search eliminates fusion complexity
    - Native hybrid search in ChromaDB
    - All operations on English content
DEPENDENCIES: chromadb_store for unified storage
EXAMPLE USAGE:
    engine = HybridSearchEngine(chromadb_client)
    response = await engine.search(query)
"""

import asyncio
import time
import logging
from typing import List, Dict, Any, Optional
from dataclasses import dataclass

from ..contracts.search import (
    SearchEngine, SearchQuery, SearchResult, SearchResponse, SearchStatus
)
from ..contracts.vector_store import VectorStore
from ..contracts.embeddings import EmbeddingService
from .unified_search import UnifiedSearchEngine
from .models import SearchRequest, SearchFilters

logger = logging.getLogger(__name__)

@dataclass
class FusionConfig:
    """Configuration for result fusion."""
    cross_source_boost: float = 1.15  # Boost for results in both sources
    recency_boost: float = 1.1        # Boost for upcoming events
    popularity_boost: float = 1.05    # Boost for popular venues
    completeness_boost: float = 1.02  # Boost for complete information

class HybridSearchEngine(SearchEngine):
    """
    Production hybrid search with semantic enhancement.
    
    ARCHITECTURE:
    - ChromaDB: Single query for both vector and metadata search
    - Native hybrid search without separate queries
    - Unified results without fusion complexity
    - English-only processing for cross-language search
    
    TRADE-OFFS:
    - Parallel search adds complexity (performance vs simplicity)
    - Result fusion may miss nuances (speed vs accuracy)
    - English normalization adds latency (universality vs speed)
    """
    
    def __init__(
        self,
        unified_engine: UnifiedSearchEngine,
        fusion_config: Optional[FusionConfig] = None
    ):
        self.unified_engine = unified_engine
        self.fusion_config = fusion_config or FusionConfig()
        
        # Search statistics
        self.stats = {
            'searches_total': 0,
            'unified_searches': 0,
            'cache_hits': 0
        }
    
    async def search(self, query: SearchQuery) -> SearchResponse:
        """
        Execute ChromaDB unified search (V4 simplified architecture).
        
        Delegates to UnifiedSearchEngine which handles both semantic
        and structured search in a single ChromaDB operation.
        """
        
        start_time = time.time()
        self.stats['searches_total'] += 1
        
        try:
            # Convert SearchQuery to SearchRequest for UnifiedSearchEngine
            search_request = self._convert_query_to_request(query)
            
            # Execute unified search
            unified_response = await self.unified_engine.search(search_request)
            
            # Convert response to match SearchEngine contract
            contract_results = []
            for result in unified_response.results:
                contract_results.append(SearchResult(
                    id=result.event_id,
                    content=f"{result.title} at {result.venue}",
                    score=result.relevance_score,
                    metadata={
                        "title": result.title,
                        "venue": result.venue,
                        "date": result.date.isoformat(),
                        "price": result.price,
                        "category": result.category,
                        "artists": result.artists
                    },
                    source="chromadb"
                ))
            
            # Update statistics
            self.stats['unified_searches'] += 1
            if unified_response.cache_hit:
                self.stats['cache_hits'] += 1
            
            latency_ms = (time.time() - start_time) * 1000
            
            logger.info(
                f"Unified search complete: {len(contract_results)} results, "
                f"cache_hit={unified_response.cache_hit}, latency={latency_ms:.1f}ms",
                extra={"correlation_id": query.correlation_id}
            )
            
            return SearchResponse(
                results=contract_results,
                status=SearchStatus.SUCCESS,
                sources_used=["chromadb"],
                sources_failed=[],
                total_latency_ms=latency_ms,
                correlation_id=query.correlation_id
            )
            
        except Exception as e:
            logger.error(
                f"Unified search failed: {e}",
                extra={"correlation_id": query.correlation_id}
            )
            
            latency_ms = (time.time() - start_time) * 1000
            
            return SearchResponse(
                results=[],
                status=SearchStatus.TOTAL_FAILURE,
                sources_used=[],
                sources_failed=["chromadb"],
                total_latency_ms=latency_ms,
                correlation_id=query.correlation_id
            )
    
    def _convert_query_to_request(self, query: SearchQuery) -> SearchRequest:
        """Convert SearchQuery to SearchRequest for UnifiedSearchEngine."""
        
        # Create search filters from query filters
        filters = SearchFilters()
        
        # Extract common filter fields from query.filters dict
        if query.filters:
            if 'city' in query.filters:
                filters.city = query.filters['city']
            if 'categories' in query.filters:
                filters.categories = query.filters['categories']
            if 'price_max' in query.filters:
                filters.price_max = query.filters['price_max']
            if 'venue' in query.filters:
                filters.venue = query.filters['venue']
        
        # Create SearchRequest
        return SearchRequest(
            query=getattr(query, 'text', None),  # SearchQuery might have 'text' field
            filters=filters,
            limit=query.top_k,
            use_cache=True
        )
    
    async def health_check(self) -> Dict[str, str]:
        """Check search engine health."""
        try:
            # Check if unified engine is available
            await self.unified_engine.initialize()
            return {"status": "healthy", "engine": "chromadb_unified"}
        except Exception as e:
            return {"status": "unhealthy", "error": str(e)}
    
    # End of HybridSearchEngine - all old methods removed for V4 simplification
