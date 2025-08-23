"""
Cache utilities for the Local Pulse agent tools.

This module provides Firestore caching functionality for venue and artist data,
preventing redundant API calls and managing enrichment status.
"""

from typing import Optional, List, Dict, Any
from google.cloud import firestore
from google.cloud.firestore import Client
import logging
from datetime import datetime

from ...data.schemas import CachedVenue, CachedArtist, EnrichmentStatus
from ...app.core.config import settings

logger = logging.getLogger(__name__)


class CacheManager:
    """Manager for Firestore cache operations."""
    
    def __init__(self, firestore_client: Optional[Client] = None):
        """Initialize the cache manager."""
        self.db = firestore_client or firestore.Client(project=settings.GCP_PROJECT_ID)
        self.venues_collection = "cached_venues"
        self.artists_collection = "cached_artists"
    
    def _generate_venue_key(self, name: str, city: str) -> str:
        """Generate a consistent key for venue caching."""
        return f"{name.lower().strip()}_{city.lower().strip()}"
    
    def _generate_artist_key(self, name: str) -> str:
        """Generate a consistent key for artist caching."""
        return name.lower().strip()
    
    async def get_cached_venue(self, name: str, city: str) -> Optional[CachedVenue]:
        """Retrieve cached venue information from Firestore."""
        try:
            venue_key = self._generate_venue_key(name, city)
            doc_ref = self.db.collection(self.venues_collection).document(venue_key)
            doc = doc_ref.get()
            
            if doc.exists:
                data = doc.to_dict()
                logger.info(f"Found cached venue: {name} in {city}")
                return CachedVenue(**data)
            
            logger.info(f"No cached venue found: {name} in {city}")
            return None
            
        except Exception as e:
            logger.error(f"Error retrieving cached venue {name} in {city}: {str(e)}")
            return None
    
    async def get_cached_artist(self, name: str) -> Optional[CachedArtist]:
        """Retrieve cached artist information from Firestore."""
        try:
            artist_key = self._generate_artist_key(name)
            doc_ref = self.db.collection(self.artists_collection).document(artist_key)
            doc = doc_ref.get()
            
            if doc.exists:
                data = doc.to_dict()
                logger.info(f"Found cached artist: {name}")
                return CachedArtist(**data)
            
            logger.info(f"No cached artist found: {name}")
            return None
            
        except Exception as e:
            logger.error(f"Error retrieving cached artist {name}: {str(e)}")
            return None
    
    async def cache_venue(self, venue: CachedVenue) -> bool:
        """Store venue information in Firestore cache."""
        try:
            venue_key = self._generate_venue_key(venue.name, venue.city)
            venue_data = venue.model_dump()
            venue_data['updated_at'] = datetime.utcnow()
            
            doc_ref = self.db.collection(self.venues_collection).document(venue_key)
            doc_ref.set(venue_data)
            
            logger.info(f"Cached venue: {venue.name} in {venue.city} with status {venue.enrichment_status}")
            return True
            
        except Exception as e:
            logger.error(f"Error caching venue {venue.name} in {venue.city}: {str(e)}")
            return False
    
    async def cache_artist(self, artist: CachedArtist) -> bool:
        """Store artist information in Firestore cache."""
        try:
            artist_key = self._generate_artist_key(artist.name)
            artist_data = artist.model_dump()
            artist_data['updated_at'] = datetime.utcnow()
            
            doc_ref = self.db.collection(self.artists_collection).document(artist_key)
            doc_ref.set(artist_data)
            
            logger.info(f"Cached artist: {artist.name} with status {artist.enrichment_status}")
            return True
            
        except Exception as e:
            logger.error(f"Error caching artist {artist.name}: {str(e)}")
            return False


# Global cache manager instance (lazy-loaded)
_cache_manager: Optional[CacheManager] = None


def get_cache_manager() -> CacheManager:
    """Get or create the global cache manager instance."""
    global _cache_manager
    if _cache_manager is None:
        _cache_manager = CacheManager()
    return _cache_manager
