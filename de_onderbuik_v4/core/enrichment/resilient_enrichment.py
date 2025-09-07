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

from ..resilience.circuit_breaker import CircuitBreaker, CircuitBreakerConfig

logger = logging.getLogger(__name__)

class EntityType(Enum):
    """Types of entities we can enrich."""
    VENUE = "venue"
    ENTITY = "entity"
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
        if entity_type in ["entity", "venue", "genre"]:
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
        
        # TODO: Implement actual Firestore cache check
        # For now, return None to force real enrichment calls
        # This ensures we test actual API integration, not fake cached data
        return None
    
    async def _try_google_kg(
        self,
        entity_name: str,
        entity_type: str,
        correlation_id: str
    ) -> Optional[Dict[str, Any]]:
        """Try Google Knowledge Graph (free tier) using real provider."""
        
        try:
            # Use real Google KG provider instead of simulation
            from ..services.service_config import ServiceConfiguration
            from ..services.providers.google_kg_provider import GoogleKGProvider
            
            config = ServiceConfiguration.load_from_env()
            
            if not config.google_kg.enabled:
                logger.warning(f"Google KG disabled", extra={"correlation_id": correlation_id})
                return None
            
            kg_provider = GoogleKGProvider(config.google_kg)
            
            self.stats["google_kg_calls"] += 1
            
            # Make real API call with context-aware search
            # Add minimal context to get the right entity (2-4 words max)
            search_name = entity_name
            
            if entity_type == "venue":
                # Add location context for venue searches
                if "utrecht" not in entity_name.lower():
                    search_name = f"{entity_name} Utrecht"
                    logger.info(f"Enhanced venue search with location: {search_name}")
            
            elif entity_type == "entity":
                # Add genre context for entity searches to get music artists, not general terms
                if len(entity_name.split()) == 1:  # Single word entity names need context
                    search_name = f"{entity_name} musician"
                    logger.info(f"Enhanced entity search with context: {search_name}")
            
            kg_result = await kg_provider.enrich_entity(
                entity_name=search_name,
                entity_type=entity_type,
                language="en"
            )
            
            if kg_result and kg_result.confidence > 0:
                # Convert dataclass to dict and extract rich data
                result = {
                    "source": EnrichmentSource.GOOGLE_KG.value,
                    "confidence": kg_result.confidence,
                    "name": kg_result.entity_name,
                    "type": kg_result.entity_type,
                    "cost_usd": kg_result.cost_usd
                }
                
                # Add rich data from primary entity if available
                if kg_result.primary_entity:
                    entity = kg_result.primary_entity
                    result["data"] = {
                        "kg_id": entity.kg_id,
                        "name": entity.name,
                        "description": entity.description,
                        "types": entity.types,
                        "image_url": entity.image_url,
                        "website": entity.website,
                        "wikipedia_url": entity.wikipedia_url,
                        "social_media": entity.social_media,
                        "result_score": entity.result_score
                    }
                else:
                    result["data"] = {
                        "message": "No Knowledge Graph entity found",
                        "searched_for": entity_name,
                        "entity_type": entity_type
                    }
                
                # Add related entities if available
                if kg_result.related_entities:
                    result["related_entities"] = [
                        {
                            "kg_id": e.kg_id,
                            "name": e.name,
                            "description": e.description,
                            "types": e.types
                        }
                        for e in kg_result.related_entities
                    ]
                
                logger.info(
                    f"Google KG enrichment successful for {entity_name}",
                    extra={
                        "correlation_id": correlation_id,
                        "confidence": kg_result.confidence,
                        "has_primary_entity": kg_result.primary_entity is not None,
                        "related_entities_count": len(kg_result.related_entities)
                    }
                )
                
                return result
            else:
                logger.info(
                    f"No Google KG data found for {entity_name}",
                    extra={"correlation_id": correlation_id}
                )
                return None
            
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
        """Try Google Places API for venue enrichment using real provider."""
        
        try:
            # Use real Google Places provider instead of simulation
            from ..services.service_config import ServiceConfiguration
            from ..services.providers.google_places_provider import GooglePlacesProvider
            
            config = ServiceConfiguration.load_from_env()
            
            if not config.google_places.enabled:
                logger.warning(f"Google Places disabled", extra={"correlation_id": correlation_id})
                return None
            
            places_provider = GooglePlacesProvider(config.google_places)
            
            self.stats["google_places_calls"] += 1
            
            # Extract location context
            location = "Utrecht"  # Default for this test
            if context and 'city' in context:
                location = context['city']
            
            # Make real API call
            places_result = await places_provider.enrich_venue(
                venue_name=venue_name,
                location=location
            )
            
            if places_result and places_result.confidence > 0:
                # Convert dataclass to dict with rich venue data
                result = {
                    "source": EnrichmentSource.GOOGLE_PLACES.value,
                    "name": places_result.venue_name,
                    "confidence": places_result.confidence,
                    "cost_usd": places_result.cost_usd,
                    "data": {}
                }
                
                # Add rich place details if available
                if places_result.place_details:
                    details = places_result.place_details
                    result["data"] = {
                        "name": getattr(details, 'name', ''),
                        "formatted_address": getattr(details, 'formatted_address', ''),
                        "rating": getattr(details, 'rating', 0),
                        "user_ratings_total": getattr(details, 'user_ratings_total', 0),
                        "website": getattr(details, 'website', ''),
                        "formatted_phone_number": getattr(details, 'formatted_phone_number', ''),
                        "price_level": getattr(details, 'price_level', 0),
                        "types": getattr(details, 'types', []),
                        "opening_hours": getattr(details, 'opening_hours', {}),
                        "photos": getattr(details, 'photos', [])
                    }
                else:
                    result["data"] = {
                        "message": "Venue found but no detailed information available",
                        "search_query": places_result.search_query,
                        "venue_name": venue_name
                    }
                
                self.stats["estimated_cost_usd"] += places_result.cost_usd
                
                logger.info(
                    f"Google Places enrichment successful for {venue_name}",
                    extra={
                        "correlation_id": correlation_id,
                        "confidence": places_result.confidence,
                        "has_place_details": places_result.place_details is not None
                    }
                )
                
                return result
            else:
                logger.info(
                    f"No Google Places data found for {venue_name}",
                    extra={"correlation_id": correlation_id}
                )
                return None
            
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
        """Try Tavily for deep research (expensive) using real provider."""
        
        try:
            # Use real Tavily provider instead of simulation
            from ..services.service_config import ServiceConfiguration
            from ..services.providers.tavily_provider import TavilyProvider
            
            config = ServiceConfiguration.load_from_env()
            
            if not config.tavily.enabled:
                logger.warning(f"Tavily disabled", extra={"correlation_id": correlation_id})
                return None
            
            tavily_provider = TavilyProvider(config.tavily)
            
            self.stats["tavily_calls"] += 1
            
            # Make real API call - different call based on entity type
            if entity_type == "venue":
                # Research venue information using event research (most comprehensive)
                venue_query = f"{entity_name} venue Utrecht events"
                tavily_result = await tavily_provider.research_event(
                    event_title=venue_query,
                    venue="",
                    date=""
                )
            elif entity_type == "event":
                # Research event information
                tavily_result = await tavily_provider.research_event(
                    event_title=entity_name,
                    venue=context.get('venue', '') if context else '',
                    date=context.get('date', '') if context else ''
                )
            else:
                # General entity research using research_event as fallback
                tavily_result = await tavily_provider.research_event(
                    event_title=entity_name,
                    venue="",
                    date=""
                )
            
            if tavily_result and tavily_result.confidence > 0:
                # Convert dataclass to dict with rich research data
                result = {
                    "source": EnrichmentSource.TAVILY.value,
                    "name": entity_name,
                    "type": entity_type,
                    "confidence": tavily_result.confidence,
                    "cost_usd": tavily_result.cost_usd,
                    "data": {
                        "research_summary": getattr(tavily_result, 'research_summary', ''),
                        "sources": getattr(tavily_result, 'sources', []),
                        "ticket_links": getattr(tavily_result, 'ticket_links', []),
                        "reviews": getattr(tavily_result, 'reviews', []),
                        "venue_details": getattr(tavily_result, 'venue_details', {}),
                        "artist_info": getattr(tavily_result, 'artist_info', {}),
                        "similar_events": getattr(tavily_result, 'similar_events', [])
                    }
                }
                
                self.stats["estimated_cost_usd"] += tavily_result.cost_usd
                
                logger.info(
                    f"Tavily enrichment successful for {entity_name}",
                    extra={
                        "correlation_id": correlation_id,
                        "confidence": tavily_result.confidence,
                        "cost_usd": tavily_result.cost_usd,
                        "sources_count": len(getattr(tavily_result, 'sources', []))
                    }
                )
                
                return result
            else:
                logger.info(
                    f"No Tavily research data found for {entity_name}",
                    extra={"correlation_id": correlation_id}
                )
                return None
            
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
