"""
Cache service for managing venue and artist data in Firestore.

This module provides functions to interact with the cached_venues and cached_artists
collections in Firestore, implementing the caching layer for the enrichment pipeline.
"""

from typing import Optional, List, Dict, Any
from google.cloud import firestore
from google.cloud.firestore import Client
import logging
from datetime import datetime

from ...data.schemas import CachedVenue, CachedArtist, EnrichmentStatus
from ...app.core.config import settings

logger = logging.getLogger(__name__)


class CacheService:
    """Service class for managing Firestore cache operations."""
    
    def __init__(self, firestore_client: Optional[Client] = None):
        """
        Initialize the cache service.
        
        Args:
            firestore_client: Optional Firestore client. If None, creates a new one.
        """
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
        """
        Retrieve cached venue information from Firestore.
        
        Args:
            name: Venue name
            city: City name
            
        Returns:
            CachedVenue object if found, None otherwise
        """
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
        """
        Retrieve cached artist information from Firestore.
        
        Args:
            name: Artist name
            
        Returns:
            CachedArtist object if found, None otherwise
        """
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
        """
        Store venue information in Firestore cache.
        
        Args:
            venue: CachedVenue object to store
            
        Returns:
            True if successful, False otherwise
        """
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
        """
        Store artist information in Firestore cache.
        
        Args:
            artist: CachedArtist object to store
            
        Returns:
            True if successful, False otherwise
        """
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
    
    async def get_venues_by_status(self, status: EnrichmentStatus) -> List[CachedVenue]:
        """
        Retrieve venues by enrichment status.
        
        Args:
            status: EnrichmentStatus to filter by
            
        Returns:
            List of CachedVenue objects
        """
        try:
            query = self.db.collection(self.venues_collection).where("enrichment_status", "==", status.value)
            docs = query.stream()
            
            venues = []
            for doc in docs:
                venues.append(CachedVenue(**doc.to_dict()))
            
            logger.info(f"Found {len(venues)} venues with status {status.value}")
            return venues
            
        except Exception as e:
            logger.error(f"Error retrieving venues by status {status.value}: {str(e)}")
            return []
    
    async def get_artists_by_status(self, status: EnrichmentStatus) -> List[CachedArtist]:
        """
        Retrieve artists by enrichment status.
        
        Args:
            status: EnrichmentStatus to filter by
            
        Returns:
            List of CachedArtist objects
        """
        try:
            query = self.db.collection(self.artists_collection).where("enrichment_status", "==", status.value)
            docs = query.stream()
            
            artists = []
            for doc in docs:
                artists.append(CachedArtist(**doc.to_dict()))
            
            logger.info(f"Found {len(artists)} artists with status {status.value}")
            return artists
            
        except Exception as e:
            logger.error(f"Error retrieving artists by status {status.value}: {str(e)}")
            return []


# Global cache service instance (lazy-loaded)
_cache_service: Optional[CacheService] = None


def get_cache_service() -> CacheService:
    """Get or create the global cache service instance."""
    global _cache_service
    if _cache_service is None:
        _cache_service = CacheService()
    return _cache_service
