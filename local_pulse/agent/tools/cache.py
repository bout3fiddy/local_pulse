"""
Cache utilities for the Local Pulse agent tools.

This module provides Firestore caching functionality for venue and artist data,
preventing redundant API calls and managing enrichment status.
"""

from typing import Optional, List, Dict, Any
from google.cloud import firestore
from google.cloud.firestore import Client
import logging
import hashlib
import unicodedata
from datetime import datetime, timedelta

from ...data.schemas import CachedVenue, CachedArtist, EnrichmentStatus
from ...app.core.config import settings

logger = logging.getLogger(__name__)


class CacheManager:
    """Manager for Firestore cache operations with TTL support."""
    
    def __init__(self, firestore_client: Optional[Client] = None, ttl_days: int = 30):
        """Initialize the cache manager.
        
        Args:
            firestore_client: Firestore client instance
            ttl_days: Time-to-live for cached data in days (default: 30)
        """
        self.db = firestore_client or firestore.Client(project=settings.GCP_PROJECT_ID)
        self.venues_collection = "cached_venues"
        self.artists_collection = "cached_artists"
        self.ttl_days = ttl_days
    
    def _generate_venue_key(self, name: str, city: str) -> str:
        """Generate a robust, collision-resistant key for venue caching.
        
        Uses Unicode normalization and SHA-256 hashing for consistency.
        """
        # Normalize unicode characters (e.g., handle accents consistently)
        normalized_name = unicodedata.normalize('NFKD', name.lower().strip())
        normalized_name = ''.join(c for c in normalized_name if not unicodedata.combining(c))
        
        normalized_city = unicodedata.normalize('NFKD', city.lower().strip())
        normalized_city = ''.join(c for c in normalized_city if not unicodedata.combining(c))
        
        # Remove common variations that should map to same key
        # e.g., "St. John" vs "St John" vs "Saint John"
        normalized_name = normalized_name.replace('.', '').replace('-', ' ')
        normalized_name = normalized_name.replace('saint ', 'st ').replace('mount ', 'mt ')
        normalized_name = ' '.join(normalized_name.split())  # Normalize whitespace
        
        normalized_city = normalized_city.replace('.', '').replace('-', ' ')
        normalized_city = ' '.join(normalized_city.split())  # Normalize whitespace
        
        # Create composite key and hash it
        composite = f"{normalized_name}|{normalized_city}"
        key_hash = hashlib.sha256(composite.encode('utf-8')).hexdigest()[:16]
        
        # Return human-readable prefix with hash for debugging
        safe_prefix = ''.join(c for c in normalized_name[:20] if c.isalnum() or c == ' ').replace(' ', '_')
        return f"{safe_prefix}_{key_hash}"
    
    def _generate_artist_key(self, name: str) -> str:
        """Generate a robust, collision-resistant key for artist caching.
        
        Uses Unicode normalization and SHA-256 hashing for consistency.
        """
        # Normalize unicode characters
        normalized_name = unicodedata.normalize('NFKD', name.lower().strip())
        normalized_name = ''.join(c for c in normalized_name if not unicodedata.combining(c))
        
        # Remove common variations
        normalized_name = normalized_name.replace('.', '').replace('-', ' ')
        normalized_name = normalized_name.replace('&', 'and')
        normalized_name = normalized_name.replace('the ', '')  # Remove leading "the"
        normalized_name = ' '.join(normalized_name.split())  # Normalize whitespace
        
        # Hash for consistent length and collision resistance
        key_hash = hashlib.sha256(normalized_name.encode('utf-8')).hexdigest()[:16]
        
        # Return human-readable prefix with hash
        safe_prefix = ''.join(c for c in normalized_name[:20] if c.isalnum() or c == ' ').replace(' ', '_')
        return f"{safe_prefix}_{key_hash}"
    
    async def get_cached_venue(self, name: str, city: str) -> Optional[CachedVenue]:
        """Retrieve cached venue information from Firestore with TTL check."""
        try:
            venue_key = self._generate_venue_key(name, city)
            doc_ref = self.db.collection(self.venues_collection).document(venue_key)
            doc = doc_ref.get()
            
            if doc.exists:
                data = doc.to_dict()
                
                # Check TTL
                if self._is_cache_expired(data.get('updated_at')):
                    logger.info(f"Cache expired for venue: {name} in {city}")
                    return None
                
                logger.info(f"Found valid cached venue: {name} in {city}")
                return CachedVenue(**data)
            
            logger.info(f"No cached venue found: {name} in {city}")
            return None
            
        except Exception as e:
            logger.error(f"Error retrieving cached venue {name} in {city}: {str(e)}")
            return None
    
    async def get_cached_artist(self, name: str) -> Optional[CachedArtist]:
        """Retrieve cached artist information from Firestore with TTL check."""
        try:
            artist_key = self._generate_artist_key(name)
            doc_ref = self.db.collection(self.artists_collection).document(artist_key)
            doc = doc_ref.get()
            
            if doc.exists:
                data = doc.to_dict()
                
                # Check TTL
                if self._is_cache_expired(data.get('updated_at')):
                    logger.info(f"Cache expired for artist: {name}")
                    return None
                
                logger.info(f"Found valid cached artist: {name}")
                return CachedArtist(**data)
            
            logger.info(f"No cached artist found: {name}")
            return None
            
        except Exception as e:
            logger.error(f"Error retrieving cached artist {name}: {str(e)}")
            return None
    
    async def cache_venue(self, venue: CachedVenue) -> bool:
        """Store venue information in Firestore cache with timestamp."""
        try:
            venue_key = self._generate_venue_key(venue.name, venue.city)
            venue_data = venue.model_dump()
            venue_data['updated_at'] = datetime.utcnow()
            venue_data['expires_at'] = datetime.utcnow() + timedelta(days=self.ttl_days)
            
            doc_ref = self.db.collection(self.venues_collection).document(venue_key)
            doc_ref.set(venue_data)
            
            logger.info(f"Cached venue: {venue.name} in {venue.city} with status {venue.enrichment_status} (TTL: {self.ttl_days} days)")
            return True
            
        except Exception as e:
            logger.error(f"Error caching venue {venue.name} in {venue.city}: {str(e)}")
            return False
    
    async def cache_artist(self, artist: CachedArtist) -> bool:
        """Store artist information in Firestore cache with timestamp."""
        try:
            artist_key = self._generate_artist_key(artist.name)
            artist_data = artist.model_dump()
            artist_data['updated_at'] = datetime.utcnow()
            artist_data['expires_at'] = datetime.utcnow() + timedelta(days=self.ttl_days)
            
            doc_ref = self.db.collection(self.artists_collection).document(artist_key)
            doc_ref.set(artist_data)
            
            logger.info(f"Cached artist: {artist.name} with status {artist.enrichment_status} (TTL: {self.ttl_days} days)")
            return True
            
        except Exception as e:
            logger.error(f"Error caching artist {artist.name}: {str(e)}")
            return False
    
    def _is_cache_expired(self, updated_at: Any) -> bool:
        """Check if cached data has expired based on TTL.
        
        Args:
            updated_at: Timestamp when data was cached
            
        Returns:
            True if cache is expired, False otherwise
        """
        if not updated_at:
            return True
        
        try:
            if isinstance(updated_at, str):
                updated_at = datetime.fromisoformat(updated_at.replace('Z', '+00:00'))
            elif not isinstance(updated_at, datetime):
                # Handle Firestore timestamp
                updated_at = updated_at.to_datetime() if hasattr(updated_at, 'to_datetime') else datetime.utcnow()
            
            age = datetime.utcnow() - updated_at
            is_expired = age.days > self.ttl_days
            
            if is_expired:
                logger.debug(f"Cache expired: {age.days} days old (TTL: {self.ttl_days} days)")
            
            return is_expired
            
        except Exception as e:
            logger.warning(f"Error checking cache TTL: {e}")
            # Treat as expired if we can't determine age
            return True
    
    async def cleanup_expired_cache(self) -> Dict[str, int]:
        """Remove expired cache entries from Firestore.
        
        Returns:
            Dictionary with counts of cleaned venues and artists
        """
        cleaned = {"venues": 0, "artists": 0}
        
        try:
            # Clean expired venues
            cutoff_date = datetime.utcnow() - timedelta(days=self.ttl_days)
            venues_query = self.db.collection(self.venues_collection).where('updated_at', '<', cutoff_date)
            
            for doc in venues_query.stream():
                doc.reference.delete()
                cleaned["venues"] += 1
            
            # Clean expired artists
            artists_query = self.db.collection(self.artists_collection).where('updated_at', '<', cutoff_date)
            
            for doc in artists_query.stream():
                doc.reference.delete()
                cleaned["artists"] += 1
            
            logger.info(f"Cleaned up {cleaned['venues']} expired venues and {cleaned['artists']} expired artists")
            
        except Exception as e:
            logger.error(f"Error during cache cleanup: {e}")
        
        return cleaned


# Global cache manager instance (lazy-loaded)
_cache_manager: Optional[CacheManager] = None


def get_cache_manager() -> CacheManager:
    """Get or create the global cache manager instance."""
    global _cache_manager
    if _cache_manager is None:
        _cache_manager = CacheManager()
    return _cache_manager
