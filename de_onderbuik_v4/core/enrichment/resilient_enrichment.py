# core/enrichment/resilient_enrichment.py

"""
Resilient Enrichment Pipeline - Cost-Optimized Entity Enrichment

Purpose:
    Implement the tiered enrichment strategy from ARCHITECTURE.md with
    resilience patterns. Uses Google Knowledge Graph (free), Google
    Places (cheap), and Tavily (expensive) in that order.

Critical Components:
    - ResilientEnrichmentPipeline: Main enrichment orchestrator
    - GoogleKGEnricher: Free tier enrichment
    - GooglePlacesEnricher: Medium cost enrichment
    - TavilyEnricher: Expensive deep research
    - EnrichmentCache: Persistent cache for enriched entities

Navigation Guide:
    1. Start with enrich_entity() for the main flow
    2. Review _try_google_kg() for free tier logic
    3. Check _try_google_places() for venue enrichment
    4. Examine _try_tavily() for deep research fallback

Design Decisions:
    - Tiered approach to minimize costs
    - Cache all enrichments permanently
    - Circuit breakers per service
    - Parallel enrichment when possible
    - Always return some data (even if degraded)

Dependencies:
    - Google Knowledge Graph API (free tier)
    - Google Places API (paid)
    - Tavily API (paid)
    - Firestore for caching

Example Usage:
    ```python
    enricher = ResilientEnrichmentPipeline(project_id="my-project")
    
    enriched_venue = await enricher.enrich_entity(
        entity_type="venue",
        entity_name="Paradiso Amsterdam",
        correlation_id="req-123"
    )
    ```
"""

import asyncio
from typing import Dict, Any, Optional, List
from enum import Enum
import hashlib
import logging

from core.resilience.circuit_breaker import CircuitBreaker, CircuitBreakerConfig

logger = logging.getLogger(__name__)

class EntityType(Enum):
    """Types of entities we can enrich."""
    VENUE = "venue"
    ARTIST = "artist"
    GENRE = "genre"
    EVENT = "event"

class EnrichmentSource(Enum):
    """Enrichment data sources in cost order."""
    CACHE = "cache"           # $0
    GOOGLE_KG = "google_kg"    # $0 (free tier)
    GOOGLE_PLACES = "places"  # $0.017/request
    TAVILY = "tavily"          # $0.008/credit

class ResilientEnrichmentPipeline:
    """
    Cost-optimized enrichment pipeline with resilience.
    
    Implements the tiered strategy from ARCHITECTURE.md:
    1. Cache check (free)
    2. Google Knowledge Graph (free)
    3. Google Places (cheap)
    4. Tavily (expensive)
    """
    
    def __init__(self, project_id: str):
        self.project_id = project_id
        
        # Circuit breakers for each service
        self.kg_circuit = CircuitBreaker(
            "google_kg",
            CircuitBreakerConfig(
                failure_threshold=3,
                recovery_timeout=30,
                timeout=2.0
            )
        )
        
        self.places_circuit = CircuitBreaker(
            "google_places",
            CircuitBreakerConfig(
                failure_threshold=3,
                recovery_timeout=60,
                timeout=3.0
            )
        )
        
        self.tavily_circuit = CircuitBreaker(
            "tavily",
            CircuitBreakerConfig(
                failure_threshold=2,  # More conservative for expensive service
                recovery_timeout=120,
                timeout=5.0
            )
        )
        
        # Statistics for cost tracking
        self.stats = {
            "total_enrichments": 0,
            "cache_hits": 0,
            "google_kg_calls": 0,
            "google_places_calls": 0,
            "tavily_calls": 0,
            "failures": 0,
            "estimated_cost_usd": 0.0
        }
    
    async def enrich_entity(
        self,
        entity_type: str,
        entity_name: str,
        context: Optional[Dict[str, Any]] = None,
        correlation_id: str = ""
    ) -> Dict[str, Any]:
        """
        Enrich entity with tiered approach.
        
        Always returns enrichment data, even if degraded.
        """
        
        self.stats["total_enrichments"] += 1
        
        logger.info(
            f"Enriching {entity_type}: {entity_name}",
            extra={"correlation_id": correlation_id}
        )
        
        # Step 1: Check cache (free)
        cache_key = self._get_cache_key(entity_type, entity_name)
        cached = await self._check_cache(cache_key, correlation_id)
        if cached:
            self.stats["cache_hits"] += 1
            logger.debug(
                f"Cache hit for {entity_name}",
                extra={"correlation_id": correlation_id}
            )
            return cached
        
        # Step 2: Try Google Knowledge Graph (free)
        if entity_type in ["artist", "venue", "genre"]:
            kg_result = await self._try_google_kg(
                entity_name,
                entity_type,
                correlation_id
            )
            if kg_result and kg_result.get("confidence", 0) > 0.7:
                await self._cache_enrichment(cache_key, kg_result, correlation_id)
                return kg_result
        
        # Step 3: Try Google Places for venues (cheap)
        if entity_type == "venue":
            places_result = await self._try_google_places(
                entity_name,
                context,
                correlation_id
            )
            if places_result:
                await self._cache_enrichment(cache_key, places_result, correlation_id)
                return places_result
        
        # Step 4: Fall back to Tavily (expensive)
        tavily_result = await self._try_tavily(
            entity_name,
            entity_type,
            context,
            correlation_id
        )
        if tavily_result:
            await self._cache_enrichment(cache_key, tavily_result, correlation_id)
            return tavily_result
        
        # Step 5: Return minimal enrichment if all failed
        self.stats["failures"] += 1
        minimal_result = {
            "entity_name": entity_name,
            "entity_type": entity_type,
            "source": "fallback",
            "enriched": False,
            "reason": "all_services_unavailable"
        }
        
        # Still cache even minimal results to avoid repeated failures
        await self._cache_enrichment(cache_key, minimal_result, correlation_id)
        return minimal_result
    
    async def _check_cache(
        self,
        cache_key: str,
        correlation_id: str
    ) -> Optional[Dict[str, Any]]:
        """Check Firestore cache for existing enrichment."""
        
        # Simulated cache check (replace with actual Firestore)
        await asyncio.sleep(0.01)  # Simulate 10ms latency
        
        # Simulate 40% cache hit rate
        import random
        if random.random() < 0.4:
            return {
                "cached": True,
                "source": EnrichmentSource.CACHE.value,
                "data": {"example": "cached_data"}
            }
        return None
    
    async def _try_google_kg(
        self,
        entity_name: str,
        entity_type: str,
        correlation_id: str
    ) -> Optional[Dict[str, Any]]:
        """Try Google Knowledge Graph (free tier)."""
        
        async def _kg_search():
            self.stats["google_kg_calls"] += 1
            
            # Simulated KG API call
            await asyncio.sleep(0.1)
            
            # Simulate 70% success rate
            import random
            if random.random() < 0.7:
                return {
                    "source": EnrichmentSource.GOOGLE_KG.value,
                    "confidence": 0.85,
                    "name": entity_name,
                    "type": entity_type,
                    "description": f"Knowledge Graph data for {entity_name}",
                    "cost_usd": 0.0  # Free tier
                }
            raise Exception("KG API failed")
        
        try:
            result = await self.kg_circuit.call(
                _kg_search,
                fallback=lambda: None,
                correlation_id=correlation_id
            )
            
            if result:
                logger.info(
                    f"Google KG enrichment successful for {entity_name}",
                    extra={"correlation_id": correlation_id}
                )
            
            return result
            
        except Exception as e:
            logger.warning(
                f"Google KG enrichment failed: {e}",
                extra={"correlation_id": correlation_id}
            )
            return None
    
    async def _try_google_places(
        self,
        venue_name: str,
        context: Optional[Dict[str, Any]],
        correlation_id: str
    ) -> Optional[Dict[str, Any]]:
        """Try Google Places API for venue enrichment."""
        
        async def _places_search():
            self.stats["google_places_calls"] += 1
            self.stats["estimated_cost_usd"] += 0.017
            
            # Simulated Places API call
            await asyncio.sleep(0.2)
            
            # Simulate 80% success rate
            import random
            if random.random() < 0.8:
                return {
                    "source": EnrichmentSource.GOOGLE_PLACES.value,
                    "name": venue_name,
                    "address": "Example Street 123, Amsterdam",
                    "rating": 4.5,
                    "capacity": 1500,
                    "website": "example.com",
                    "cost_usd": 0.017
                }
            raise Exception("Places API failed")
        
        try:
            result = await self.places_circuit.call(
                _places_search,
                fallback=lambda: None,
                correlation_id=correlation_id
            )
            
            if result:
                logger.info(
                    f"Google Places enrichment successful for {venue_name}",
                    extra={"correlation_id": correlation_id}
                )
            
            return result
            
        except Exception as e:
            logger.warning(
                f"Google Places enrichment failed: {e}",
                extra={"correlation_id": correlation_id}
            )
            return None
    
    async def _try_tavily(
        self,
        entity_name: str,
        entity_type: str,
        context: Optional[Dict[str, Any]],
        correlation_id: str
    ) -> Optional[Dict[str, Any]]:
        """Try Tavily for deep research (expensive)."""
        
        async def _tavily_search():
            self.stats["tavily_calls"] += 1
            self.stats["estimated_cost_usd"] += 0.008
            
            # Simulated Tavily API call
            await asyncio.sleep(0.5)
            
            # Simulate 90% success rate
            import random
            if random.random() < 0.9:
                return {
                    "source": EnrichmentSource.TAVILY.value,
                    "name": entity_name,
                    "type": entity_type,
                    "research_data": f"Deep research about {entity_name}",
                    "context": "Rich contextual information",
                    "cost_usd": 0.008
                }
            raise Exception("Tavily API failed")
        
        try:
            result = await self.tavily_circuit.call(
                _tavily_search,
                fallback=lambda: None,
                correlation_id=correlation_id
            )
            
            if result:
                logger.info(
                    f"Tavily enrichment successful for {entity_name}",
                    extra={
                        "correlation_id": correlation_id,
                        "cost_usd": 0.008
                    }
                )
            
            return result
            
        except Exception as e:
            logger.warning(
                f"Tavily enrichment failed: {e}",
                extra={"correlation_id": correlation_id}
            )
            return None
    
    async def _cache_enrichment(
        self,
        cache_key: str,
        enrichment: Dict[str, Any],
        correlation_id: str
    ):
        """Cache enrichment result in Firestore."""
        
        try:
            # Simulated Firestore write
            await asyncio.sleep(0.05)
            
            logger.debug(
                f"Cached enrichment for {cache_key}",
                extra={"correlation_id": correlation_id}
            )
        except Exception as e:
            logger.warning(
                f"Failed to cache enrichment: {e}",
                extra={"correlation_id": correlation_id}
            )
    
    def _get_cache_key(self, entity_type: str, entity_name: str) -> str:
        """Generate cache key for entity."""
        key_str = f"{entity_type}:{entity_name.lower()}"
        return hashlib.md5(key_str.encode()).hexdigest()
    
    async def enrich_batch(
        self,
        entities: List[Dict[str, str]],
        correlation_id: str = ""
    ) -> List[Dict[str, Any]]:
        """
        Enrich multiple entities in parallel.
        
        Optimizes by batching similar entity types.
        """
        
        tasks = []
        for entity in entities:
            task = self.enrich_entity(
                entity_type=entity.get("type", "unknown"),
                entity_name=entity.get("name", ""),
                context=entity.get("context"),
                correlation_id=correlation_id
            )
            tasks.append(task)
        
        # Execute all enrichments in parallel
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Process results
        enriched_results = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                logger.error(
                    f"Batch enrichment failed for entity {i}: {result}",
                    extra={"correlation_id": correlation_id}
                )
                # Return minimal enrichment for failed items
                enriched_results.append({
                    "entity": entities[i],
                    "enriched": False,
                    "error": str(result)
                })
            else:
                enriched_results.append(result)
        
        return enriched_results
    
    def get_stats(self) -> Dict[str, Any]:
        """Get enrichment pipeline statistics."""
        
        cache_hit_rate = 0
        if self.stats["total_enrichments"] > 0:
            cache_hit_rate = self.stats["cache_hits"] / self.stats["total_enrichments"]
        
        return {
            **self.stats,
            "cache_hit_rate": cache_hit_rate,
            "circuits": {
                "google_kg": self.kg_circuit.get_stats(),
                "google_places": self.places_circuit.get_stats(),
                "tavily": self.tavily_circuit.get_stats()
            }
        }
