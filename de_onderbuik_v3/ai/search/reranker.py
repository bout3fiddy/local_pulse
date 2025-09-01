"""
Result reranking module for improved search relevance.

This module provides:
- Cross-encoder reranking for better relevance
- Score normalization and calibration
- Diversity-aware reranking
- Performance optimization
"""

# ============================================================================
# PROMPTS
# ============================================================================

# System prompt for batch relevance scoring of search results
# Model: thinking task (thinking capability)
# Input tokens: ~200-400 (system prompt + user query + document previews)
# Output tokens: ~50-100 (JSON array of relevance scores)
# Cost per query: ~$0.0002-0.0008 (depends on number of documents to score)
# Used in: _score_batch() method for cross-encoder style reranking
BATCH_SCORING_SYSTEM_PROMPT = """You are a relevance scoring expert.
Score each document's relevance to the query on a scale of 0.0 to 1.0.
Consider:
- Direct answer to the query
- Contextual relevance
- Information completeness
Return ONLY a JSON array of scores in order."""

# User prompt template for batch scoring with query and document context
# Model: thinking task (thinking capability)
# Input tokens: Variable based on query length and number of documents (500-2000)
# Output tokens: ~50-100 (JSON scores array)
# Cost per query: ~$0.0005-0.002 (scales with document count)
# Used in: _score_batch() method for providing query and documents to score
BATCH_SCORING_USER_PROMPT = """Query: "{query}"

Please score the relevance of each document to the query.

{documents}

Return scores as JSON: {{"scores": [0.0 to 1.0 for each document]}}"""

# ============================================================================
# MODULE IMPORTS
# ============================================================================

import logging
from typing import List, Optional, Dict, Any
from datetime import datetime
import asyncio

from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage
import numpy as np

from de_onderbuik_v3.ai.search.hybrid_search import SearchResult
from de_onderbuik_v3.core.config.settings import settings
from de_onderbuik_v3.ai.config.models import get_model_config_for_task

logger = logging.getLogger(__name__)


class CrossEncoderReranker:
    """
    Cross-encoder based reranker for search results.
    
    This reranker:
    - Uses LLM to score query-document pairs
    - Provides more accurate relevance scoring
    - Balances relevance with diversity
    - Optimizes for user intent
    """
    
    def __init__(self):
        """Initialize reranker with LLM."""
        self.llm = ChatOpenAI(
            model=get_model_config_for_task("thinking")["model"],
            temperature=0.1,  # Low temperature for consistent scoring
            openai_api_key=settings.openrouter_api_key.get_secret_value(),
            base_url="https://openrouter.ai/api/v1"
        )
        
        # Configuration
        self.batch_size = 5  # Process in batches for efficiency
        self.diversity_weight = 0.15  # Weight for diversity scoring
        
        logger.info("🎯 Initialized CrossEncoderReranker")
    
    async def rerank(self,
                    query: str,
                    results: List[SearchResult],
                    top_k: int = 10,
                    include_diversity: bool = True) -> List[SearchResult]:
        """
        Rerank search results for better relevance.
        
        Args:
            query: Original search query
            results: List of search results to rerank
            top_k: Number of results to return
            include_diversity: Whether to consider diversity
            
        Returns:
            Reranked list of search results
        """
        if not results:
            return []
        
        if len(results) <= 3:
            # Don't rerank very small result sets
            logger.debug("📋 Skipping rerank for small result set")
            return results[:top_k]
        
        start_time = datetime.now()
        logger.info(f"🎯 Reranking {len(results)} results for query: '{query[:50]}...'")
        
        # Score all results
        scored_results = await self._score_results(query, results)
        
        # Apply diversity if requested
        if include_diversity and len(scored_results) > 5:
            scored_results = self._apply_diversity(scored_results)
        
        # Sort by final score
        scored_results.sort(key=lambda x: x[1], reverse=True)
        
        # Extract top results
        reranked = [result for result, score in scored_results[:top_k]]
        
        elapsed_ms = int((datetime.now() - start_time).total_seconds() * 1000)
        logger.info(f"✅ Reranking completed in {elapsed_ms}ms")
        
        return reranked
    
    async def _score_results(self,
                            query: str,
                            results: List[SearchResult]) -> List[tuple[SearchResult, float]]:
        """
        Score each result against the query.
        
        Args:
            query: Search query
            results: Results to score
            
        Returns:
            List of (result, score) tuples
        """
        scored = []
        
        # Process in batches for efficiency
        for i in range(0, len(results), self.batch_size):
            batch = results[i:i + self.batch_size]
            batch_scores = await self._score_batch(query, batch)
            
            for result, score in zip(batch, batch_scores):
                # Combine with original score (weighted average)
                # New score: 70%, Original score: 30%
                combined_score = (score * 0.7) + (result.score * 0.3)
                scored.append((result, combined_score))
        
        return scored
    
    async def _score_batch(self,
                          query: str,
                          batch: List[SearchResult]) -> List[float]:
        """
        Score a batch of results.
        
        Args:
            query: Search query
            batch: Batch of results
            
        Returns:
            List of relevance scores
        """
        # Create batch scoring prompt
        batch_prompt = self._create_batch_prompt(query, batch)
        
        messages = [
            SystemMessage(content=BATCH_SCORING_SYSTEM_PROMPT),
            HumanMessage(content=batch_prompt)
        ]
        
        try:
            response = await self.llm.ainvoke(
                messages,
                response_format={"type": "json_object"}
            )
            
            # Parse scores
            import json
            scores_data = json.loads(response.content)
            
            # Extract scores array
            if isinstance(scores_data, dict):
                scores = scores_data.get("scores", [])
            else:
                scores = scores_data
            
            # Ensure we have the right number of scores
            if len(scores) != len(batch):
                logger.warning(f"⚠️ Score count mismatch: expected {len(batch)}, got {len(scores)}")
                # Fallback to original scores
                scores = [r.score for r in batch]
            
            # Ensure scores are floats in 0-1 range
            scores = [max(0.0, min(1.0, float(s))) for s in scores]
            
            return scores
            
        except Exception as e:
            logger.error(f"❌ Batch scoring failed: {e}")
            # Return original scores as fallback
            return [r.score for r in batch]
    
    def _create_batch_prompt(self, query: str, batch: List[SearchResult]) -> str:
        """
        Create prompt for batch scoring.
        
        Args:
            query: Search query
            batch: Batch of results
            
        Returns:
            Formatted prompt
        """
        documents = []
        for idx, result in enumerate(batch, 1):
            # Truncate content for prompt efficiency
            content = result.content[:500] if len(result.content) > 500 else result.content
            
            # Include key metadata
            metadata_str = ""
            if result.metadata:
                key_metadata = {
                    k: v for k, v in result.metadata.items()
                    if k in ['date', 'venue', 'title', 'artist', 'genre']
                }
                if key_metadata:
                    metadata_str = f"\nMetadata: {key_metadata}"
            
            documents.append(f"Document {idx}:\n{content}{metadata_str}")
        
        documents_text = chr(10).join(documents)
        prompt = BATCH_SCORING_USER_PROMPT.format(
            query=query,
            documents=documents_text
        )
        
        return prompt
    
    def _apply_diversity(self, scored_results: List[tuple[SearchResult, float]]) -> List[tuple[SearchResult, float]]:
        """
        Apply diversity scoring to reduce redundancy.
        
        Args:
            scored_results: Results with relevance scores
            
        Returns:
            Results with adjusted scores for diversity
        """
        if len(scored_results) < 2:
            return scored_results
        
        logger.debug("🌈 Applying diversity scoring")
        
        # Track selected results for diversity comparison
        adjusted = []
        selected_contents = []
        
        for result, score in scored_results:
            # Calculate similarity penalty based on already selected results
            diversity_penalty = 0.0
            
            if selected_contents:
                # Simple content overlap check (could use embeddings for better similarity)
                for selected in selected_contents:
                    overlap = self._calculate_overlap(result.content, selected)
                    diversity_penalty = max(diversity_penalty, overlap)
            
            # Adjust score based on diversity
            adjusted_score = score * (1.0 - self.diversity_weight * diversity_penalty)
            adjusted.append((result, adjusted_score))
            
            # Track content for future comparisons
            if len(selected_contents) < 5:  # Only track top results
                selected_contents.append(result.content)
        
        return adjusted
    
    def _calculate_overlap(self, content1: str, content2: str) -> float:
        """
        Calculate content overlap between two texts.
        
        Args:
            content1: First text
            content2: Second text
            
        Returns:
            Overlap score (0-1)
        """
        # Simple word-based overlap (could be improved with embeddings)
        words1 = set(content1.lower().split())
        words2 = set(content2.lower().split())
        
        if not words1 or not words2:
            return 0.0
        
        intersection = words1.intersection(words2)
        union = words1.union(words2)
        
        if not union:
            return 0.0
        
        # Jaccard similarity
        similarity = len(intersection) / len(union)
        
        # Also check for exact substring matches (for duplicate detection)
        if len(content1) > 100 and len(content2) > 100:
            # Check if one is substring of another (likely duplicate)
            if content1[:100] in content2 or content2[:100] in content1:
                similarity = max(similarity, 0.9)
        
        return similarity
