"""
PURPOSE: Hybrid search engine combining Pinecone semantic and Firestore structured search
CRITICAL COMPONENTS: HybridSearchEngine orchestrating parallel searches with fusion
NAVIGATION: Main search interface used by API endpoints
DESIGN DECISIONS:
    - Parallel execution for performance
    - Firestore as primary, Pinecone as enhancement
    - Result fusion with cross-source boosting
    - All operations on English content
DEPENDENCIES: vector_store, firestore_search, embedding_service
EXAMPLE USAGE:
    engine = HybridSearchEngine(firestore, pinecone, embeddings)
    response = await engine.search(query)
"""

import asyncio
import time
import logging
from typing import List, Dict, Any, Optional
from dataclasses import dataclass

from core.contracts.search import (
    SearchEngine, SearchQuery, SearchResult, SearchResponse, SearchStatus
)
from core.contracts.vector_store import VectorStore
from core.contracts.embeddings import EmbeddingService
from core.search.firestore_search import FirestoreSearchEngine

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
    - Firestore: Always queried for structured data
    - Pinecone: Queried for semantic similarity when text present
    - Parallel execution with independent failure handling
    - English-only processing for cross-language search
    
    TRADE-OFFS:
    - Parallel search adds complexity (performance vs simplicity)
    - Result fusion may miss nuances (speed vs accuracy)
    - English normalization adds latency (universality vs speed)
    """
    
    def __init__(
        self,
        firestore_engine: FirestoreSearchEngine,
        vector_store: Optional[VectorStore] = None,
        embedding_service: Optional[EmbeddingService] = None,
        fusion_config: Optional[FusionConfig] = None
    ):
        self.firestore_engine = firestore_engine
        self.vector_store = vector_store
        self.embedding_service = embedding_service
        self.fusion_config = fusion_config or FusionConfig()
        
        # Validate semantic search availability
        self.semantic_available = bool(vector_store and embedding_service)
        
        # Search statistics
        self.stats = {
            'searches_total': 0,
            'firestore_only': 0,
            'hybrid_successful': 0,
            'hybrid_partial': 0,
            'fusion_operations': 0
        }
    
    async def search(self, query: SearchQuery) -> SearchResponse:
        """
        Execute hybrid search with intelligent routing.
        
        All text processing happens in English:
        1. Query text assumed to be in English (translated upstream)
        2. Embeddings generated from English text
        3. Results contain English content
        4. Response translation happens downstream
        """
        
        start_time = time.time()
        self.stats['searches_total'] += 1
        
        # Determine search strategy
        needs_semantic = self._needs_semantic_search(query)
        
        logger.debug(
            f"Search strategy: semantic={needs_semantic}, "
            f"filters={bool(query.filters)}",
            extra={"correlation_id": query.correlation_id}
        )
        
        # Execute searches in parallel
        tasks = []
        task_names = []
        
        # Always search Firestore
        tasks.append(self._search_firestore_safe(query))
        task_names.append("firestore")
        
        # Add semantic search if needed and available
        if needs_semantic and self.semantic_available:
            tasks.append(self._search_semantic_safe(query))
            task_names.append("semantic")
        
        # Execute with resilience
        results_by_source = {}
        sources_used = []
        sources_failed = []
        
        task_results = await asyncio.gather(*tasks, return_exceptions=True)
        
        for i, result in enumerate(task_results):
            source = task_names[i]
            
            if isinstance(result, Exception):
                logger.warning(
                    f"Search source {source} failed: {result}",
                    extra={"correlation_id": query.correlation_id}
                )
                sources_failed.append(source)
            elif result:
                results_by_source[source] = result
                sources_used.append(source)
        
        # Fuse results
        all_results = []
        for results in results_by_source.values():
            all_results.extend(results)
        
        fused_results = self._fuse_and_rank(all_results, query.top_k)
        
        # Determine status
        status = self._determine_status(sources_used, sources_failed)
        
        # Update statistics
        if "semantic" in sources_used:
            self.stats['hybrid_successful'] += 1
        elif sources_failed:
            self.stats['hybrid_partial'] += 1
        else:
            self.stats['firestore_only'] += 1
        
        latency_ms = (time.time() - start_time) * 1000
        
        logger.info(
            f"Hybrid search complete: {len(fused_results)} results, "
            f"status={status.value}, latency={latency_ms:.1f}ms",
            extra={"correlation_id": query.correlation_id}
        )
        
        return SearchResponse(
            results=fused_results,
            status=status,
            sources_used=sources_used,
            sources_failed=sources_failed,
            total_latency_ms=latency_ms,
            correlation_id=query.correlation_id
        )
    
    def _needs_semantic_search(self, query: SearchQuery) -> bool:
        """Determine if semantic search would help."""
        
        if not query.text:
            return False
        
        # Semantic keywords indicating conceptual search
        semantic_indicators = [
            'vibe', 'atmosphere', 'cozy', 'energetic', 'intimate',
            'underground', 'mainstream', 'chill', 'exciting', 'unique'
        ]
        
        text_lower = query.text.lower()
        return any(indicator in text_lower for indicator in semantic_indicators)
    
    async def _search_firestore_safe(
        self,
        query: SearchQuery
    ) -> List[SearchResult]:
        """Search Firestore with error handling."""
        
        try:
            response = await self.firestore_engine.search(query)
            return response.results if response.status == SearchStatus.SUCCESS else []
        except Exception as e:
            logger.error(f"Firestore search failed: {e}")
            return []
    
    async def _search_semantic_safe(
        self,
        query: SearchQuery
    ) -> List[SearchResult]:
        """Search Pinecone with embedding generation."""
        
        try:
            # Generate embeddings (text already in English)
            embedding_result = await self.embedding_service.generate(
                query.text,
                query.correlation_id
            )
            
            if not embedding_result:
                logger.warning("Embedding generation failed")
                return []
            
            # Search vector store
            vector_results = await self.vector_store.search(
                vector=embedding_result.embeddings,
                top_k=query.top_k,
                filters=query.filters,
                correlation_id=query.correlation_id
            )
            
            # Convert to SearchResult
            search_results = []
            for vr in vector_results:
                result = SearchResult(
                    id=vr.id,
                    content=vr.content,
                    score=vr.score,
                    metadata=vr.metadata,
                    source="semantic"
                )
                search_results.append(result)
            
            return search_results
            
        except Exception as e:
            logger.error(f"Semantic search failed: {e}")
            return []
    
    def _fuse_and_rank(
        self,
        results: List[SearchResult],
        top_k: int
    ) -> List[SearchResult]:
        """
        Fuse and rank results from multiple sources.
        
        FUSION STRATEGY:
        1. Deduplicate by ID
        2. Boost cross-source matches
        3. Apply temporal and popularity boosts
        4. Sort by final score
        """
        
        if not results:
            return []
        
        self.stats['fusion_operations'] += 1
        
        # Group by ID for deduplication
        results_by_id = {}
        
        for result in results:
            if result.id not in results_by_id:
                results_by_id[result.id] = [result]
            else:
                results_by_id[result.id].append(result)
        
        # Merge and boost
        fused_results = []
        
        for result_id, result_list in results_by_id.items():
            if len(result_list) == 1:
                # Single source
                fused_results.append(result_list[0])
            else:
                # Multiple sources - merge with boost
                merged = self._merge_results(result_list)
                merged.score *= self.fusion_config.cross_source_boost
                fused_results.append(merged)
        
        # Apply additional boosts
        for result in fused_results:
            self._apply_boosts(result)
        
        # Sort and limit
        fused_results.sort(key=lambda r: r.score, reverse=True)
        
        return fused_results[:top_k]
    
    def _merge_results(self, results: List[SearchResult]) -> SearchResult:
        """Merge multiple results for same item."""
        
        # Prefer semantic score if available
        semantic_result = next(
            (r for r in results if r.source == "semantic"),
            None
        )
        
        if semantic_result:
            primary = semantic_result
        else:
            primary = results[0]
        
        # Merge metadata
        merged_metadata = {}
        for result in results:
            merged_metadata.update(result.metadata)
        
        merged_metadata['sources'] = [r.source for r in results]
        
        return SearchResult(
            id=primary.id,
            content=primary.content,
            score=primary.score,
            metadata=merged_metadata,
            source="+".join(r.source for r in results)
        )
    
    def _apply_boosts(self, result: SearchResult):
        """Apply ranking boosts based on metadata."""
        
        # Recency boost
        from datetime import datetime
        event_date = result.metadata.get('date')
        if event_date:
            try:
                date_obj = datetime.fromisoformat(event_date)
                days_until = (date_obj - datetime.now()).days
                
                if 0 <= days_until <= 3:
                    result.score *= self.fusion_config.recency_boost
            except:
                pass
        
        # Popularity boost
        venue = result.metadata.get('venue_name', '')
        popular_venues = ['Paradiso', 'Melkweg', 'Bimhuis']
        if any(v in venue for v in popular_venues):
            result.score *= self.fusion_config.popularity_boost
        
        # Completeness boost
        if result.metadata.get('description'):
            result.score *= self.fusion_config.completeness_boost
        
        # Cap at 1.0
        result.score = min(result.score, 1.0)
    
    def _determine_status(
        self,
        sources_used: List[str],
        sources_failed: List[str]
    ) -> SearchStatus:
        """Determine overall search status."""
        
        if not sources_used:
            return SearchStatus.TOTAL_FAILURE
        
        if sources_failed:
            return SearchStatus.PARTIAL_FAILURE
        
        return SearchStatus.SUCCESS
    
    async def health_check(self) -> Dict[str, Any]:
        """Check health of all components."""
        
        health = {
            "firestore": "unknown",
            "semantic": "disabled" if not self.semantic_available else "unknown",
            "overall": "unknown",
            "stats": self.stats
        }
        
        # Check Firestore
        try:
            fs_health = await self.firestore_engine.health_check()
            health["firestore"] = fs_health.get("status", "unknown")
        except:
            health["firestore"] = "unhealthy"
        
        # Check semantic search if available
        if self.semantic_available:
            try:
                vec_health = await self.vector_store.health_check()
                health["semantic"] = vec_health.get("status", "unknown")
            except:
                health["semantic"] = "unhealthy"
        
        # Overall status
        if health["firestore"] == "healthy":
            health["overall"] = "healthy"  # Can operate without semantic
        else:
            health["overall"] = "unhealthy"  # Cannot operate without Firestore
        
        return health
