"""
Dual-Path Enrichment - Cost-optimized entity enrichment.

Purpose: Enrich entities using tiered API strategy
Critical Components:
  - GoogleKGEnricher: Free Knowledge Graph API
  - GooglePlacesEnricher: Paid venue details ($0.017)
  - TavilyEnricher: Deep research fallback ($0.008)

Navigation Guide:
  1. ENRICHMENT_PROMPT: Research instructions
  2. CONTRACTS: Public interfaces
  3. IMPLEMENTATION: Tiered enrichment logic

Design Decisions:
  - Free first: Always try Google KG before paid APIs
  - Cache aggressively: Never pay twice for same entity
  - Fail gracefully: Missing enrichment shouldn't break flow

Dependencies:
  - Google APIs for free/cheap enrichment
  - Tavily for deep research
  - Firestore for caching

Example Usage:
  enricher = DualPathEnricher(google_kg, places, tavily)
  result = await enricher.enrich_venue("Paradiso")
  # Returns: EnrichedEntity with metadata
"""

# =======================
# ENRICHMENT PROMPT
# =======================

ENRICHMENT_PROMPT = """
Research this entity and provide enrichment data:

Entity: {entity_name}
Type: {entity_type}
Location: {location}

Provide:
- Historical significance
- Notable characteristics
- Capacity/size (if venue)
- Genre associations (if artist/venue)
- Recent activity

Format as JSON with these fields:
description, capacity, genres, website, rating
"""

from enum import Enum
from dataclasses import dataclass, field
from typing import Dict, Any, Optional
import logging

logger = logging.getLogger(__name__)

class EnrichmentSource(Enum):
    """Sources for enrichment data."""
    CACHE = "cache"              # Free - from Firestore
    GOOGLE_KG = "google_kg"      # Free - Knowledge Graph
    GOOGLE_PLACES = "places"     # $0.017 per request
    TAVILY = "tavily"           # $0.008 per credit

@dataclass
class EnrichedEntity:
    """Enriched entity data."""
    name: str
    entity_type: str
    description: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    source: EnrichmentSource = EnrichmentSource.CACHE
    cost_usd: float = 0.0
    confidence: float = 0.0

class DualPathEnricher:
    """Cost-optimized entity enrichment."""

    def __init__(self, google_kg=None, places_api=None, tavily_api=None, cache=None):
        self.google_kg = google_kg
        self.places_api = places_api
        self.tavily_api = tavily_api
        self.cache = cache

        self.stats = {
            'enrichments_total': 0,
            'cache_hits': 0,
            'kg_hits': 0,
            'places_hits': 0,
            'tavily_hits': 0,
            'total_cost': 0.0
        }

    async def enrich_entity(
        self,
        entity_name: str,
        entity_type: str,
        location: str = "Netherlands",
        correlation_id: str = ""
    ) -> EnrichedEntity:
        """Enrich entity using cheapest available source."""

        self.stats['enrichments_total'] += 1

        # 1. Check cache first (FREE)
        if self.cache:
            if cached := await self._check_cache(entity_name, entity_type):
                self.stats['cache_hits'] += 1
                return cached

        # 2. Try Google Knowledge Graph (FREE)
        if self.google_kg and entity_type in ['artist', 'venue', 'genre']:
            if kg_result := await self._enrich_with_kg(entity_name, entity_type):
                self.stats['kg_hits'] += 1
                await self._cache_result(entity_name, entity_type, kg_result)
                return kg_result

        # 3. Try Google Places for venues ($0.017)
        if self.places_api and entity_type == 'venue':
            if places_result := await self._enrich_with_places(entity_name, location):
                self.stats['places_hits'] += 1
                self.stats['total_cost'] += 0.017
                await self._cache_result(entity_name, entity_type, places_result)
                return places_result

        # 4. Fall back to Tavily for deep research ($0.008)
        if self.tavily_api:
            if tavily_result := await self._enrich_with_tavily(entity_name, entity_type, location):
                self.stats['tavily_hits'] += 1
                self.stats['total_cost'] += 0.008
                await self._cache_result(entity_name, entity_type, tavily_result)
                return tavily_result

        # 5. Return unenriched entity
        return EnrichedEntity(
            name=entity_name,
            entity_type=entity_type,
            source=EnrichmentSource.CACHE,
            confidence=0.0
        )

    async def _check_cache(self, entity_name: str, entity_type: str) -> Optional[EnrichedEntity]:
        """Check if entity is already enriched in cache."""
        # Implementation would check Firestore
        return None

    async def _enrich_with_kg(self, entity_name: str, entity_type: str) -> Optional[EnrichedEntity]:
        """Enrich using free Google Knowledge Graph API."""
        # Implementation would call Google KG API
        return None

    async def _enrich_with_places(self, venue_name: str, location: str) -> Optional[EnrichedEntity]:
        """Enrich venue using Google Places API."""
        # Implementation would call Places API
        return None

    async def _enrich_with_tavily(
        self, entity_name: str, entity_type: str, location: str
    ) -> Optional[EnrichedEntity]:
        """Enrich using Tavily deep research."""
        # Implementation would call Tavily API
        return None

    async def _cache_result(self, entity_name: str, entity_type: str, result: EnrichedEntity):
        """Cache enrichment result for future use."""
        # Implementation would store in Firestore
        pass
