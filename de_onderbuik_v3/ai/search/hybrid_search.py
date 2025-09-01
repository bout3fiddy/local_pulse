"""
Hybrid search implementation combining semantic and metadata filtering.

This module provides intelligent search that combines:
- Semantic vector search for conceptual queries
- Metadata filtering for precise requirements
- Score normalization and result merging
- Parallel execution for performance
"""

# ============================================================================
# PROMPTS
# ============================================================================

# Filter extraction prompt for parsing search filters from natural language queries
# Model: simple task (simple capability)
# Input tokens: ~150-250 (prompt + user query)
# Output tokens: ~50-150 (JSON object with extracted filters)
# Cost per query: ~$0.0001-0.0003 (lightweight filter extraction)
# Used in: extract_query_filters() method for intelligent query parsing
FILTER_EXTRACTION_PROMPT = """Extract search filters from this query.
Return a JSON object with any of these fields that are explicitly mentioned:
- city: string (e.g., "Amsterdam", "Rotterdam")
- date: string (e.g., "2024-03-15", "tomorrow", "next week")
- venue_name: string (exact venue name if mentioned)
- price_max: number (maximum price if mentioned)
- genre: string (music genre if mentioned)
- artist: string (artist name if mentioned)

Only extract values that are clearly stated in the query.
If nothing is mentioned, return an empty object {}.

Query: {query}"""

# ============================================================================
# MODULE IMPORTS
# ============================================================================

import asyncio
import json
import logging
from typing import Dict, List, Optional, Any
from dataclasses import dataclass
from datetime import datetime

from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage

from de_onderbuik_v3.storage.vector.pinecone_adapter import PineconeAdapter
from de_onderbuik_v3.storage.cache.entity_cache import EntityCache
from de_onderbuik_v3.core.config.settings import Settings, get_settings
from de_onderbuik_v3.ai.config.models import get_model_config_for_task

logger = logging.getLogger(__name__)


@dataclass
class SearchResult:
    """
    Container for search results with normalized scoring.
    
    Attributes:
        id: Unique identifier for the result
        content: The actual content of the result
        score: Normalized score (0-1 range)
        metadata: Associated metadata
        source: Origin of result (semantic/metadata/hybrid)
    """
    id: str
    content: str
    score: float
    metadata: Dict[str, Any]
    source: str = "unknown"


class HybridSearchService:
    """
    Hybrid search service combining semantic and metadata strategies.
    
    This service orchestrates:
    - Parallel semantic and metadata searches
    - Intelligent filter extraction from queries
    - Result merging with score normalization
    - Optimized search strategies based on query type
    """
    
    def __init__(self, settings: Optional[Settings] = None):
        """Initialize search service with required adapters."""
        # Use provided settings or get default settings
        self.settings = settings or get_settings()
        
        self.vector_store = PineconeAdapter(self.settings)
        self.metadata_store = EntityCache()
        self.llm = ChatOpenAI(
            model=get_model_config_for_task("simple")["model"],
            temperature=0.1,
            openai_api_key=self.settings.openrouter_api_key.get_secret_value(),
            base_url="https://openrouter.ai/api/v1"
        )
        
        logger.info("🔍 Initialized HybridSearchService with vector and metadata stores")
    
    async def search(self,
                     query: str,
                     filters: Optional[Dict] = None,
                     top_k: int = 10) -> List[SearchResult]:
        """
        Execute hybrid search with optional filters.
        
        Args:
            query: Search query text
            filters: Optional explicit filters to apply
            top_k: Number of results to return
            
        Returns:
            List of search results ranked by relevance
            
        Note:
            This method extracts implicit filters from the query,
            combines them with explicit filters, and executes
            parallel search strategies for optimal performance.
        """
        start_time = datetime.now()
        logger.info(f"🔎 Starting hybrid search for query: '{query[:100]}...'")
        
        # Parse query for implicit filters
        extracted_filters = await self.extract_query_filters(query)
        combined_filters = {**extracted_filters, **(filters or {})}
        
        if combined_filters:
            logger.debug(f"📋 Combined filters: {combined_filters}")
        
        # Prepare parallel search tasks
        tasks = []
        
        # Always perform semantic search
        tasks.append(self.semantic_search(query, top_k=top_k*2))
        
        # Add filtered search if filters are present
        if combined_filters:
            tasks.append(self.metadata_search(combined_filters, top_k=top_k))
        
        # Execute searches in parallel for performance
        logger.debug(f"🚀 Executing {len(tasks)} parallel search strategies")
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Handle any search failures gracefully
        valid_results = []
        for idx, result in enumerate(results):
            if isinstance(result, Exception):
                logger.error(f"❌ Search task {idx} failed: {result}")
            else:
                valid_results.append(result)
        
        # Merge and normalize results
        merged = self.merge_results(*valid_results)
        
        # Rerank if we have a reranker available
        if hasattr(self, 'reranker') and self.reranker:
            merged = await self.reranker.rerank(query, merged, top_k=top_k)
        else:
            # Simple truncation if no reranker
            merged = merged[:top_k]
        
        elapsed_ms = int((datetime.now() - start_time).total_seconds() * 1000)
        logger.info(f"✅ Hybrid search completed in {elapsed_ms}ms, returning {len(merged)} results")
        
        return merged
    
    async def extract_query_filters(self, query: str) -> Dict:
        """
        Extract implicit filters from natural language query.
        
        Args:
            query: Natural language search query
            
        Returns:
            Dictionary of extracted filters
            
        Example:
            "techno events in Amsterdam next week" ->
            {"city": "Amsterdam", "genre": "techno", "date_range": "next_week"}
        """
        try:
            messages = [
                SystemMessage(content="You are a precise filter extraction assistant."),
                HumanMessage(content=FILTER_EXTRACTION_PROMPT.format(query=query))
            ]
            
            response = await self.llm.ainvoke(
                messages,
                response_format={"type": "json_object"}
            )
            
            filters = json.loads(response.content)
            
            # Clean up empty values
            filters = {k: v for k, v in filters.items() if v}
            
            if filters:
                logger.debug(f"📝 Extracted filters from query: {filters}")
            
            return filters
            
        except Exception as e:
            logger.error(f"❌ Failed to extract query filters: {e}")
            return {}
    
    async def semantic_search(self, query: str, top_k: int = 20) -> List[SearchResult]:
        """
        Perform semantic vector search.
        
        Args:
            query: Search query for semantic matching
            top_k: Number of results to retrieve
            
        Returns:
            List of semantically similar results
        """
        try:
            logger.debug(f"🧠 Executing semantic search for: '{query[:50]}...'")
            
            # Query vector store
            raw_results = await self.vector_store.query(
                query_text=query,
                top_k=top_k,
                include_metadata=True
            )
            
            # Convert to SearchResult format
            results = []
            for item in raw_results:
                results.append(SearchResult(
                    id=item.get('id', ''),
                    content=item.get('content', ''),
                    score=float(item.get('score', 0.0)),  # Already normalized (cosine similarity)
                    metadata=item.get('metadata', {}),
                    source="semantic"
                ))
            
            logger.debug(f"📊 Semantic search returned {len(results)} results")
            return results
            
        except Exception as e:
            logger.error(f"❌ Semantic search failed: {e}")
            return []
    
    async def metadata_search(self, filters: Dict, top_k: int = 10) -> List[SearchResult]:
        """
        Perform metadata-based filtering search.
        
        Args:
            filters: Metadata filters to apply
            top_k: Maximum results to return
            
        Returns:
            List of results matching metadata filters
        """
        try:
            logger.debug(f"🏷️ Executing metadata search with filters: {filters}")
            
            # Query metadata store (Firestore)
            results = []
            
            # Build Firestore query based on filters
            if 'city' in filters:
                city_events = await self.metadata_store.get_events_by_city(
                    filters['city'],
                    limit=top_k
                )
                for event in city_events:
                    results.append(SearchResult(
                        id=event.get('id', ''),
                        content=self._format_event_content(event),
                        score=1.0,  # Direct matches get high score
                        metadata=event,
                        source="metadata"
                    ))
            
            if 'venue_name' in filters:
                venue_events = await self.metadata_store.get_events_by_venue(
                    filters['venue_name'],
                    limit=top_k
                )
                for event in venue_events:
                    if event.get('id') not in [r.id for r in results]:
                        results.append(SearchResult(
                            id=event.get('id', ''),
                            content=self._format_event_content(event),
                            score=1.0,
                            metadata=event,
                            source="metadata"
                        ))
            
            logger.debug(f"📊 Metadata search returned {len(results)} results")
            return results[:top_k]
            
        except Exception as e:
            logger.error(f"❌ Metadata search failed: {e}")
            return []
    
    def merge_results(self, *result_sets) -> List[SearchResult]:
        """
        Intelligently merge results from different search methods with score normalization.
        
        Args:
            *result_sets: Variable number of result lists to merge
            
        Returns:
            Merged and deduplicated results sorted by score
            
        Note:
            - Semantic search scores are already normalized (0-1 cosine similarity)
            - Metadata matches get high default scores (1.0)
            - Duplicates are merged with weighted scoring
            - Metadata matches are weighted higher (0.7) vs semantic (0.3)
        """
        seen = {}
        merged = []
        
        for result_idx, results in enumerate(result_sets):
            for result in results:
                # Normalize scores to 0-1 range
                if result_idx == 0:  # Semantic search results
                    # Assuming semantic scores are already 0-1 (cosine similarity)
                    normalized_score = result.score
                else:  # Metadata search results
                    # Direct metadata matches get high default score
                    normalized_score = 1.0 if not hasattr(result, 'score') else result.score
                
                if result.id not in seen:
                    result.score = normalized_score
                    seen[result.id] = result
                    merged.append(result)
                else:
                    # Combine scores if duplicate (weighted average)
                    # Metadata matches weighted higher (0.7) vs semantic (0.3)
                    if result_idx == 1:  # Metadata result
                        seen[result.id].score = (seen[result.id].score * 0.3 + normalized_score * 0.7)
                    else:
                        seen[result.id].score = max(seen[result.id].score, normalized_score)
                    
                    # Mark as hybrid source
                    if seen[result.id].source != result.source:
                        seen[result.id].source = "hybrid"
        
        # Sort by final normalized score
        merged.sort(key=lambda x: x.score, reverse=True)
        
        logger.debug(f"🔀 Merged {len(merged)} unique results from {len(result_sets)} search strategies")
        
        return merged
    
    def _format_event_content(self, event: Dict) -> str:
        """
        Format event data into readable content string.
        
        Args:
            event: Event dictionary from metadata store
            
        Returns:
            Formatted string representation
        """
        parts = []
        
        if event.get('title'):
            parts.append(f"Event: {event['title']}")
        
        if event.get('venue'):
            parts.append(f"Venue: {event['venue']}")
        
        if event.get('date'):
            parts.append(f"Date: {event['date']}")
        
        if event.get('description'):
            parts.append(f"Description: {event['description'][:200]}...")
        
        return "\n".join(parts) if parts else "Event information"
