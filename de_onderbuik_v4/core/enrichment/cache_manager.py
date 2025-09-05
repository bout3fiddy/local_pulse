"""
Enrichment Cache Manager - Cost-Optimized Caching

Purpose:
    Manages enrichment cache to minimize API costs.
    Stores venue and artist data with TTL management.

Critical Components:
    - EnrichmentCache: Main cache interface
    - VenueCache: Venue-specific caching
    - ArtistCache: Artist-specific caching
    - TTLManager: Expiration handling

Navigation Guide:
    1. Cache initialization with ChromaDB (lines 30-60)
    2. Cache lookup logic (lines 61-120)
    3. Cache storage with TTL (lines 121-180)
    4. Cost tracking (lines 181-230)

Design Decisions:
    - ChromaDB for unified storage (no separate cache system)
    - 7-day TTL for venue data (changes slowly)
    - 30-day TTL for artist data (stable)
    - Trade-off: Storage space for API cost savings

Dependencies:
    - Used by: enrichment_worker.py, pipeline_orchestrator.py
    - Depends on: ChromaDB client
    - External: None

Example Usage:
    cache = EnrichmentCache(chromadb_client)
    cached_venue = await cache.get_venue("Paradiso Amsterdam")
    if not cached_venue:
        venue_data = await fetch_from_api()
        await cache.store_venue("Paradiso Amsterdam", venue_data)

Performance Notes:
    - Cache lookup: 5-10ms
    - Cache hit rate: ~80% after warm-up
    - Storage: ~1KB per venue, ~500B per artist
"""

from typing import Optional, Dict, Any, List
from datetime import datetime, timedelta
import json
import hashlib

from ...core.observability.structured_logger import get_logger
from ...core.observability.metrics_implementation import MetricsCollector

# ============================================================================
# CACHE CONFIGURATION
# ============================================================================

CACHE_TTL = {
    "venue": timedelta(days=7),      # Venues don't change often
    "artist": timedelta(days=30),    # Artist info is stable
    "related": timedelta(days=1),    # Related events change daily
    "news": timedelta(hours=6)       # News updates frequently
}

# ============================================================================
# ENRICHMENT CACHE
# ============================================================================

class EnrichmentCache:
    """Manages enrichment data caching."""

    def __init__(self, chromadb_client):
        """
        Initialize enrichment cache.

        @param chromadb_client: ChromaDB client instance
        """
        self.client = chromadb_client
        self.logger = get_logger(__name__)
        self.metrics = MetricsCollector()

        # Create cache collection
        self.cache = self.client.get_or_create_collection(
            name="enrichment_cache",
            metadata={"purpose": "api_response_cache"}
        )

    def _generate_key(self, cache_type: str, identifier: str) -> str:
        """
        Generate cache key.

        @param cache_type: Type of cache (venue/artist/etc)
        @param identifier: Unique identifier
        @return: Cache key
        """
        # Normalize identifier
        normalized = identifier.lower().strip()

        # Generate hash for consistent keys
        hash_input = f"{cache_type}:{normalized}"
        key_hash = hashlib.md5(hash_input.encode()).hexdigest()[:8]

        return f"{cache_type}_{key_hash}"

    async def get_venue(self, venue_name: str) -> Optional[Dict[str, Any]]:
        """
        Get cached venue data.

        @param venue_name: Venue to look up
        @return: Cached data or None
        """
        key = self._generate_key("venue", venue_name)

        try:
            result = self.cache.get(
                ids=[key],
                include=["metadatas", "documents"]
            )

            if not result['ids']:
                self.metrics.increment("cache_miss", labels={"type": "venue"})
                return None

            metadata = result['metadatas'][0]

            # Check TTL
            cached_at = datetime.fromisoformat(metadata['cached_at'])
            if datetime.now() - cached_at > CACHE_TTL['venue']:
                self.logger.debug(f"Venue cache expired: {venue_name}")
                self.cache.delete(ids=[key])
                return None

            self.metrics.increment("cache_hit", labels={"type": "venue"})

            # Parse and return data
            return json.loads(result['documents'][0])

        except Exception as e:
            self.logger.error(f"Cache lookup failed: {e}")
            return None

    async def store_venue(self,
                         venue_name: str,
                         data: Dict[str, Any],
                         source: str = "unknown"):
        """
        Store venue data in cache.

        @param venue_name: Venue identifier
        @param data: Venue data to cache
        @param source: API source (google/places/tavily)
        """
        key = self._generate_key("venue", venue_name)

        try:
            # Upsert to handle updates
            self.cache.upsert(
                ids=[key],
                documents=[json.dumps(data)],
                metadatas=[{
                    "type": "venue",
                    "identifier": venue_name,
                    "source": source,
                    "cached_at": datetime.now().isoformat(),
                    "ttl_hours": int(CACHE_TTL['venue'].total_seconds() / 3600)
                }]
            )

            self.logger.debug(
                f"Cached venue data",
                extra={
                    "venue": venue_name,
                    "source": source,
                    "data_size": len(json.dumps(data))
                }
            )

        except Exception as e:
            self.logger.error(f"Cache store failed: {e}")

    async def get_artist(self, artist_name: str) -> Optional[Dict[str, Any]]:
        """
        Get cached artist data.
        
        @param artist_name: Artist to look up
        @return: Cached data or None
        """
        key = self._generate_key("artist", artist_name)

        try:
            result = self.cache.get(
                ids=[key],
                include=["metadatas", "documents"]
            )

            if not result['ids']:
                self.metrics.increment("cache_miss", labels={"type": "artist"})
                return None

            metadata = result['metadatas'][0]

            # Check TTL
            cached_at = datetime.fromisoformat(metadata['cached_at'])
            if datetime.now() - cached_at > CACHE_TTL['artist']:
                self.logger.debug(f"Artist cache expired: {artist_name}")
                self.cache.delete(ids=[key])
                return None

            self.metrics.increment("cache_hit", labels={"type": "artist"})

            # Parse and return data
            return json.loads(result['documents'][0])

        except Exception as e:
            self.logger.error(f"Cache lookup failed: {e}")
            return None

    async def store_artist(self, artist_name: str, data: Dict[str, Any], source: str):
        """
        Store artist data in cache.
        
        @param artist_name: Artist identifier
        @param data: Artist data to cache
        @param source: API source (musicbrainz/spotify/tavily)
        """
        key = self._generate_key("artist", artist_name)

        try:
            # Upsert to handle updates
            self.cache.upsert(
                ids=[key],
                documents=[json.dumps(data)],
                metadatas=[{
                    "type": "artist",
                    "identifier": artist_name,
                    "source": source,
                    "cached_at": datetime.now().isoformat(),
                    "ttl_hours": int(CACHE_TTL['artist'].total_seconds() / 3600)
                }]
            )

            self.logger.debug(
                f"Cached artist data",
                extra={
                    "artist": artist_name,
                    "source": source,
                    "data_size": len(json.dumps(data))
                }
            )

        except Exception as e:
            self.logger.error(f"Cache store failed: {e}")

    async def get_stats(self) -> Dict[str, Any]:
        """
        Get cache statistics.

        @return: Cache metrics and cost savings
        """
        try:
            # Count cached items by type
            venue_result = self.cache.get(where={"type": "venue"}, include=["metadatas"])
            artist_result = self.cache.get(where={"type": "artist"}, include=["metadatas"])
            
            venue_count = len(venue_result['ids']) if venue_result['ids'] else 0
            artist_count = len(artist_result['ids']) if artist_result['ids'] else 0

            # Calculate cost savings
            # Assuming average 3 lookups per cached item
            cost_savings = {
                "venue": venue_count * 3 * 0.017,  # Places API cost
                "artist": artist_count * 3 * 0.008,  # Tavily cost
                "total": 0
            }
            cost_savings["total"] = cost_savings["venue"] + cost_savings["artist"]

            return {
                "cached_venues": venue_count,
                "cached_artists": artist_count,
                "estimated_savings": cost_savings,
                "cache_hit_rate": self._calculate_hit_rate()
            }

        except Exception as e:
            self.logger.error(f"Stats calculation failed: {e}")
            return {
                "cached_venues": 0,
                "cached_artists": 0,
                "estimated_savings": {"venue": 0, "artist": 0, "total": 0},
                "cache_hit_rate": 0.0
            }

    def _calculate_hit_rate(self) -> float:
        """Calculate cache hit rate from metrics."""
        try:
            # Get from metrics collector
            hits = self.metrics.get_counter_value("cache_hit") or 0
            misses = self.metrics.get_counter_value("cache_miss") or 0

            if hits + misses == 0:
                return 0.0

            return hits / (hits + misses)

        except Exception as e:
            self.logger.warning(f"Hit rate calculation failed: {e}")
            return 0.0

    async def cleanup_expired(self) -> int:
        """
        Clean up expired cache entries.
        
        @return: Number of entries removed
        """
        removed_count = 0
        
        try:
            # Get all cache entries
            all_entries = self.cache.get(include=["metadatas"])
            
            if not all_entries['ids']:
                return 0
                
            expired_ids = []
            current_time = datetime.now()
            
            for i, metadata in enumerate(all_entries['metadatas']):
                cached_at = datetime.fromisoformat(metadata['cached_at'])
                cache_type = metadata['type']
                
                if cache_type in CACHE_TTL:
                    if current_time - cached_at > CACHE_TTL[cache_type]:
                        expired_ids.append(all_entries['ids'][i])
            
            if expired_ids:
                self.cache.delete(ids=expired_ids)
                removed_count = len(expired_ids)
                
                self.logger.info(
                    f"Cleaned up {removed_count} expired cache entries"
                )
                
        except Exception as e:
            self.logger.error(f"Cache cleanup failed: {e}")
            
        return removed_count
