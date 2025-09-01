"""
Response cache for LLM responses in De Onderbuik v3.

This module implements specialized caching for LLM responses with intelligent
caching decisions based on query type and content. Only caches factual,
deterministic responses to avoid stale creative content.

Key Features:
- Smart caching decisions (factual vs creative queries)
- Context-aware cache keys
- Short TTL for response freshness
- Query classification for cache eligibility
- Comprehensive response metadata tracking

@author: De Onderbuik v3 Team
@version: 1.0.0
"""

from typing import Dict, Any, Optional, List
from datetime import datetime
import hashlib

import structlog

from ..tier_manager import CacheTierManager
from ..key_generator import get_key_generator

logger = structlog.get_logger(__name__)


class ResponseCache:
    """
    Cache for LLM responses with intelligent caching decisions.
    
    This cache only stores responses for factual, low-temperature queries to
    avoid serving stale creative content. Uses short TTL to ensure freshness.
    """
    
    def __init__(self, cache_manager: Optional[CacheTierManager] = None):
        """
        Initialize response cache.
        
        @param cache_manager: Cache tier manager instance
        @type cache_manager: Optional[CacheTierManager]
        """
        self.cache = cache_manager or CacheTierManager()
        self.key_generator = get_key_generator()
        self.default_ttl = 600  # 10 minutes for response freshness
        
        # Query classification patterns
        self.factual_indicators = [
            "when", "where", "what time", "how much", "address",
            "phone", "email", "website", "hours", "location",
            "price", "cost", "date", "time", "schedule"
        ]
        
        self.personal_indicators = [
            "recommend", "suggest", "opinion", "feel", "think",
            "best", "favorite", "prefer", "like", "dislike",
            "should i", "what do you", "help me choose"
        ]
        
        self.logger = logger.bind(
            service="response_cache",
            default_ttl_minutes=self.default_ttl // 60
        )
    
    async def get_or_generate(self,
                             query: str,
                             context: str,
                             temperature: float = 0.0) -> str:
        """
        Get cached response or generate new one for eligible queries.
        
        Only caches responses for low-temperature, factual queries to avoid
        serving stale creative content.
        
        @param query: User query
        @type query: str
        @param context: Context used for generation
        @type context: str
        @param temperature: LLM temperature used
        @type temperature: float
        @return: Response text
        @rtype: str
        """
        try:
            # Only cache for low-temperature, factual queries
            if self._should_cache(query, temperature):
                # Generate context hash for cache key
                context_hash = self._hash_context(context)
                key = self.key_generator.response_key(query, context_hash)
                
                # Try to get from cache
                cached = await self.cache.get(key)
                if cached:
                    response_data = cached
                    
                    self.logger.info(
                        "Response cache hit",
                        query_length=len(query),
                        context_hash=context_hash[:8],
                        cached_at=response_data.get("cached_at"),
                        temperature=temperature
                    )
                    
                    return response_data["response"]
                
                # Generate new response
                response = await self._generate_response(query, context, temperature)
                
                # Cache the response with metadata
                response_data = {
                    "response": response,
                    "query": query,
                    "context_hash": context_hash,
                    "temperature": temperature,
                    "cached_at": datetime.now().isoformat(),
                    "response_length": len(response)
                }
                
                await self.cache.set(key, response_data, ttl=self.default_ttl)
                
                self.logger.info(
                    "Response generated and cached",
                    query_length=len(query),
                    response_length=len(response),
                    temperature=temperature,
                    ttl_minutes=self.default_ttl // 60
                )
                
                return response
            else:
                # Don't cache creative/personal responses
                self.logger.debug(
                    "Skipping cache for creative/personal query",
                    query_length=len(query),
                    temperature=temperature
                )
                
                return await self._generate_response(query, context, temperature)
                
        except Exception as e:
            self.logger.error(
                "Failed to process response request",
                query_length=len(query),
                temperature=temperature,
                error=str(e)
            )
            # Fallback to direct generation
            return await self._generate_response(query, context, temperature)
    
    def _should_cache(self, query: str, temperature: float) -> bool:
        """
        Determine if response should be cached based on query type and temperature.
        
        @param query: User query
        @type query: str
        @param temperature: LLM temperature
        @type temperature: float
        @return: True if response should be cached
        @rtype: bool
        """
        # Don't cache high-temperature (creative) responses
        if temperature > 0.3:
            return False
        
        query_lower = query.lower()
        
        # Check for factual indicators
        has_factual = any(indicator in query_lower for indicator in self.factual_indicators)
        
        # Check for personal/creative indicators
        has_personal = any(indicator in query_lower for indicator in self.personal_indicators)
        
        # Cache factual queries without personal elements
        should_cache = has_factual and not has_personal
        
        self.logger.debug(
            "Cache eligibility decision",
            query_length=len(query),
            temperature=temperature,
            has_factual=has_factual,
            has_personal=has_personal,
            should_cache=should_cache
        )
        
        return should_cache
    
    def _hash_context(self, context: str) -> str:
        """
        Generate hash of context for cache key.
        
        @param context: Context text
        @type context: str
        @return: Context hash
        @rtype: str
        """
        return hashlib.sha256(context.encode('utf-8')).hexdigest()[:16]
    
    async def _generate_response(self, 
                                query: str, 
                                context: str, 
                                temperature: float) -> str:
        """
        Generate response using the configured LLM provider.
        
        This is a placeholder that should be replaced with actual LLM
        generation logic using OpenRouter or another provider.
        
        @param query: User query
        @type query: str
        @param context: Context for generation
        @type context: str
        @param temperature: LLM temperature
        @type temperature: float
        @return: Generated response
        @rtype: str
        """
        # TODO: Implement actual LLM response generation
        # This is a placeholder that returns a dummy response
        
        self.logger.warning(
            "Using placeholder response generation",
            query_length=len(query),
            context_length=len(context),
            temperature=temperature
        )
        
        # Return dummy response for now
        return f"This is a dummy response for the query: '{query[:50]}...'"
    
    async def get_cache_stats(self) -> Dict[str, Any]:
        """
        Get response cache statistics.
        
        @return: Cache statistics
        @rtype: Dict[str, Any]
        """
        try:
            from ..invalidator import CacheInvalidator
            
            invalidator = CacheInvalidator(self.cache)
            
            # Get info about response keys
            info = await invalidator.get_cache_info("v1:responses:*")
            
            return {
                "response_keys": info.get("total_keys", 0),
                "memory_usage": info.get("total_memory", 0),
                "ttl_minutes": self.default_ttl // 60,
                "factual_indicators": len(self.factual_indicators),
                "personal_indicators": len(self.personal_indicators)
            }
            
        except Exception as e:
            self.logger.error(
                "Failed to get response cache stats",
                error=str(e)
            )
            return {"error": str(e)}
    
    async def warm_common_responses(self, common_queries: List[Dict[str, Any]]):
        """
        Warm cache with common query-context pairs.
        
        @param common_queries: List of {"query": str, "context": str} dicts
        @type common_queries: List[Dict[str, Any]]
        """
        try:
            self.logger.info(
                "Warming response cache",
                query_count=len(common_queries)
            )
            
            for item in common_queries:
                try:
                    query = item.get("query", "")
                    context = item.get("context", "")
                    
                    if query and context:
                        # Generate and cache response
                        await self.get_or_generate(query, context, temperature=0.0)
                        
                        self.logger.debug(
                            "Warmed response cache",
                            query_length=len(query)
                        )
                    
                except Exception as e:
                    self.logger.warning(
                        "Failed to warm response",
                        query=item.get("query", "")[:50],
                        error=str(e)
                    )
            
            self.logger.info(
                "Response cache warming completed",
                query_count=len(common_queries)
            )
            
        except Exception as e:
            self.logger.error(
                "Failed to warm response cache",
                query_count=len(common_queries),
                error=str(e)
            )
    
    async def invalidate_all(self):
        """
        Invalidate all cached responses (for testing or maintenance).
        """
        try:
            from ..invalidator import CacheInvalidator
            
            invalidator = CacheInvalidator(self.cache)
            await invalidator.invalidate_namespace("responses")
            
            self.logger.info("All response cache entries invalidated")
            
        except Exception as e:
            self.logger.error(
                "Failed to invalidate response cache",
                error=str(e)
            )
    
    async def update_classification_patterns(self, 
                                           factual_patterns: Optional[List[str]] = None,
                                           personal_patterns: Optional[List[str]] = None):
        """
        Update query classification patterns.
        
        @param factual_patterns: New factual indicator patterns
        @type factual_patterns: Optional[List[str]]
        @param personal_patterns: New personal indicator patterns
        @type personal_patterns: Optional[List[str]]
        """
        if factual_patterns is not None:
            self.factual_indicators = factual_patterns
            self.logger.info(
                "Updated factual indicators",
                count=len(factual_patterns)
            )
        
        if personal_patterns is not None:
            self.personal_indicators = personal_patterns
            self.logger.info(
                "Updated personal indicators", 
                count=len(personal_patterns)
            )
