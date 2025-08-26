"""
High-performance caching utility layer for agents.

This module provides direct-access cache utilities that agents can use for storing
and retrieving enrichment data, avoiding redundant API calls and reducing costs.

Key Features:
- Direct synchronous access for immediate results
- TTL management with automatic expiration
- Key normalization for collision resistance
- Perceptual hash support for image deduplication
- Specialized cache managers for different data types
- Cost tracking and performance statistics
"""

try:
    from google.cloud import firestore
except ImportError:
    # Allow imports to work without Google Cloud SDK for testing
    firestore = None

try:
    import imagehash
    from PIL import Image
except ImportError:
    # Allow imports to work without image processing libraries for testing
    imagehash = None
    Image = None

from datetime import datetime, timedelta
from typing import Dict, Optional, Any, List, Union, Tuple
import hashlib
import unicodedata
import json
import logging
from de_onderbuik.utils.logging_config import get_logger
import threading
from concurrent.futures import ThreadPoolExecutor
import gzip
import base64

logger = get_logger(__name__)


class CacheManager:
    """Direct-access cache utility for venue and artist data."""

    def __init__(self, collection_name: str, ttl_days: int = 30, project_id: Optional[str] = None):
        """
        Initialize cache manager for a specific collection.

        Args:
            collection_name: Firestore collection name (e.g., 'cached_venues')
            ttl_days: Time-to-live in days before cache entries expire
            project_id: GCP project ID. If None, uses default credentials.
        """
        if firestore is None:
            raise ImportError("google-cloud-firestore is required for CacheManager")
            
        self.db = firestore.Client(project=project_id) if project_id else firestore.Client()
        self.collection = self.db.collection(collection_name)
        self.ttl = timedelta(days=ttl_days)
        self.collection_name = collection_name
        self._stats_lock = threading.Lock()
        self.stats = {
            'hits': 0,
            'misses': 0,
            'expired': 0,
            'errors': 0
        }

    def _normalize_key(self, raw_key: str) -> str:
        """
        Generate normalized, consistent cache keys.

        - Unicode normalization (NFKD)
        - Lowercase conversion
        - Remove special characters
        - Handle collisions with hashing

        Args:
            raw_key: Original key string

        Returns:
            Normalized cache key
        """
        try:
            # Normalize unicode characters
            normalized = unicodedata.normalize('NFKD', raw_key)
            # Convert to lowercase and remove special chars
            clean_key = ''.join(c.lower() for c in normalized
                               if c.isalnum() or c.isspace())
            clean_key = '_'.join(clean_key.split())

            # Add hash suffix for collision resistance
            key_hash = hashlib.md5(raw_key.encode()).hexdigest()[:8]
            return f"{clean_key}_{key_hash}"
        except Exception as e:
            logger.error(f"Error normalizing key '{raw_key}': {e}")
            # Fallback to simple hash
            return hashlib.md5(raw_key.encode()).hexdigest()

    def _compress_payload(self, payload: Dict[str, Any]) -> str:
        """Compress large payloads using gzip."""
        try:
            json_str = json.dumps(payload, default=str)
            if len(json_str) > 1024:  # Only compress if > 1KB
                compressed = gzip.compress(json_str.encode('utf-8'))
                return base64.b64encode(compressed).decode('utf-8')
            return json_str
        except Exception as e:
            logger.error(f"Error compressing payload: {e}")
            return json.dumps(payload, default=str)

    def _decompress_payload(self, compressed_data: str) -> Dict[str, Any]:
        """Decompress payload if it was compressed."""
        try:
            # Try to decode as base64 first (compressed)
            try:
                compressed_bytes = base64.b64decode(compressed_data.encode('utf-8'))
                decompressed = gzip.decompress(compressed_bytes).decode('utf-8')
                return json.loads(decompressed)
            except:
                # Not compressed, parse as regular JSON
                return json.loads(compressed_data)
        except Exception as e:
            logger.error(f"Error decompressing payload: {e}")
            return {}

    def get(self, key: str, raw: bool = False) -> Optional[Dict[str, Any]]:
        """
        Retrieve cached data if valid and not expired.

        Args:
            key: Cache key (will be normalized unless raw=True)
            raw: If True, use key as-is without normalization

        Returns:
            Cached data payload or None if miss/expired
        """
        cache_key = key if raw else self._normalize_key(key)

        try:
            doc_ref = self.collection.document(cache_key)
            doc = doc_ref.get()

            if not doc.exists:
                with self._stats_lock:
                    self.stats['misses'] += 1
                return None

            data = doc.to_dict()
            cached_at = data.get('cached_at')

            # Check TTL
            if cached_at:
                # Handle both timezone-aware and naive datetimes
                now = datetime.now()
                if cached_at.tzinfo:
                    now = datetime.now(cached_at.tzinfo)
                
                age = now - cached_at
                if age > self.ttl:
                    with self._stats_lock:
                        self.stats['expired'] += 1
                    # Optionally delete expired entry
                    try:
                        doc_ref.delete()
                    except:
                        pass  # Ignore deletion errors
                    return None

            with self._stats_lock:
                self.stats['hits'] += 1

            # Handle compressed payloads
            payload = data.get('payload')
            if isinstance(payload, str):
                return self._decompress_payload(payload)
            return payload

        except Exception as e:
            with self._stats_lock:
                self.stats['errors'] += 1
            logger.error(f"Cache get error for key '{cache_key}': {e}")
            return None

    def set(self, key: str, payload: Dict[str, Any],
            metadata: Optional[Dict] = None, raw: bool = False) -> bool:
        """
        Store data in cache with automatic TTL.

        Args:
            key: Cache key (will be normalized unless raw=True)
            payload: Data to cache
            metadata: Optional metadata to store alongside payload
            raw: If True, use key as-is without normalization

        Returns:
            True if successful, False otherwise
        """
        cache_key = key if raw else self._normalize_key(key)

        try:
            # Compress payload if large
            compressed_payload = self._compress_payload(payload)
            
            data = {
                'payload': compressed_payload,
                'cached_at': datetime.now(),
                'key_original': key,  # Store original key for debugging
                'metadata': metadata or {},
                'collection': self.collection_name
            }

            self.collection.document(cache_key).set(data)
            return True

        except Exception as e:
            with self._stats_lock:
                self.stats['errors'] += 1
            logger.error(f"Cache set error for key '{cache_key}': {e}")
            return False

    def delete(self, key: str, raw: bool = False) -> bool:
        """
        Delete a cache entry.

        Args:
            key: Cache key (will be normalized unless raw=True)
            raw: If True, use key as-is without normalization

        Returns:
            True if successful, False otherwise
        """
        cache_key = key if raw else self._normalize_key(key)

        try:
            self.collection.document(cache_key).delete()
            return True
        except Exception as e:
            with self._stats_lock:
                self.stats['errors'] += 1
            logger.error(f"Cache delete error for key '{cache_key}': {e}")
            return False

    def get_multi(self, keys: List[str]) -> Dict[str, Optional[Dict]]:
        """
        Batch get multiple cache entries.

        Args:
            keys: List of cache keys

        Returns:
            Dictionary mapping original keys to cached data (or None)
        """
        results = {}
        
        if not keys:
            return results

        try:
            # Firestore batch get (max 500 docs)
            batch_size = 500
            for i in range(0, len(keys), batch_size):
                batch_keys = keys[i:i + batch_size]
                normalized_keys = {self._normalize_key(k): k for k in batch_keys}
                doc_refs = [self.collection.document(nk) for nk in normalized_keys.keys()]

                docs = self.db.get_all(doc_refs)

                for doc in docs:
                    original_key = normalized_keys.get(doc.id)
                    if not original_key:
                        continue

                    if doc.exists:
                        data = doc.to_dict()
                        cached_at = data.get('cached_at')

                        # Check TTL
                        if cached_at:
                            now = datetime.now()
                            if cached_at.tzinfo:
                                now = datetime.now(cached_at.tzinfo)
                            
                            age = now - cached_at
                            if age <= self.ttl:
                                payload = data.get('payload')
                                if isinstance(payload, str):
                                    results[original_key] = self._decompress_payload(payload)
                                else:
                                    results[original_key] = payload
                                with self._stats_lock:
                                    self.stats['hits'] += 1
                                continue

                        with self._stats_lock:
                            self.stats['expired'] += 1
                    else:
                        with self._stats_lock:
                            self.stats['misses'] += 1

                    # Set None for misses/expired
                    results[original_key] = None

                # Handle keys not found in batch
                for key in batch_keys:
                    if key not in results:
                        results[key] = None
                        with self._stats_lock:
                            self.stats['misses'] += 1

        except Exception as e:
            with self._stats_lock:
                self.stats['errors'] += 1
            logger.error(f"Cache get_multi error: {e}")
            # Return None for all keys on error
            for key in keys:
                if key not in results:
                    results[key] = None

        return results

    def get_stats(self) -> Dict[str, Any]:
        """Get cache performance statistics."""
        with self._stats_lock:
            stats_copy = self.stats.copy()
        
        total = stats_copy['hits'] + stats_copy['misses']
        hit_rate = stats_copy['hits'] / total if total > 0 else 0

        return {
            **stats_copy,
            'hit_rate': hit_rate,
            'total_requests': total,
            'collection': self.collection_name
        }

    def clear_stats(self) -> None:
        """Reset cache statistics."""
        with self._stats_lock:
            self.stats = {
                'hits': 0,
                'misses': 0,
                'expired': 0,
                'errors': 0
            }

    def cleanup_expired(self, batch_size: int = 100) -> int:
        """
        Clean up expired cache entries.

        Args:
            batch_size: Number of documents to process per batch

        Returns:
            Number of expired entries deleted
        """
        deleted_count = 0
        
        try:
            # Query for potentially expired entries
            cutoff_time = datetime.now() - self.ttl
            query = (self.collection
                    .where(filter=('cached_at', '<', cutoff_time))
                    .limit(batch_size))
            
            docs = query.stream()
            
            batch = self.db.batch()
            batch_count = 0
            
            for doc in docs:
                batch.delete(doc.reference)
                batch_count += 1
                deleted_count += 1
                
                if batch_count >= batch_size:
                    batch.commit()
                    batch = self.db.batch()
                    batch_count = 0
            
            # Commit remaining deletions
            if batch_count > 0:
                batch.commit()
                
        except Exception as e:
            logger.error(f"Error during cleanup: {e}")
        
        return deleted_count


class VenueCacheManager(CacheManager):
    """Specialized cache for venue data with location-aware keys."""

    def __init__(self, ttl_days: int = 7, project_id: Optional[str] = None):
        """
        Initialize venue cache manager.

        Args:
            ttl_days: Time-to-live in days (default 7 for venues)
            project_id: GCP project ID
        """
        super().__init__('cached_venues', ttl_days, project_id)

    def generate_venue_key(self, venue_name: str, city: Optional[str] = None) -> str:
        """
        Generate location-aware venue cache key.

        Args:
            venue_name: Name of the venue
            city: City where venue is located

        Returns:
            Cache key for the venue
        """
        if city:
            return f"{venue_name}_{city}"
        return venue_name

    def get_venue(self, venue_name: str, city: Optional[str] = None) -> Optional[Dict]:
        """
        Get venue with location context.

        Args:
            venue_name: Name of the venue
            city: City where venue is located

        Returns:
            Cached venue data or None if not found
        """
        key = self.generate_venue_key(venue_name, city)
        return self.get(key)

    def set_venue(self, venue_name: str, venue_data: Dict,
                  city: Optional[str] = None) -> bool:
        """
        Cache venue with location context.

        Args:
            venue_name: Name of the venue
            venue_data: Venue information to cache
            city: City where venue is located

        Returns:
            True if successful, False otherwise
        """
        key = self.generate_venue_key(venue_name, city)
        metadata = {
            'city': city,
            'venue_type': venue_data.get('venue_type'),
            'capacity': venue_data.get('capacity')
        }
        return self.set(key, venue_data, metadata)

    def get_venues_by_city(self, city: str, limit: int = 50) -> List[Dict]:
        """
        Get all cached venues for a specific city.

        Args:
            city: City to search for venues
            limit: Maximum number of venues to return

        Returns:
            List of venue data dictionaries
        """
        try:
            from google.cloud.firestore_v1.base_query import FieldFilter
            
            query = (self.collection
                    .where(filter=FieldFilter('metadata.city', '==', city))
                    .limit(limit))
            
            venues = []
            for doc in query.stream():
                data = doc.to_dict()
                # Check TTL
                cached_at = data.get('cached_at')
                if cached_at:
                    now = datetime.now()
                    if cached_at.tzinfo:
                        now = datetime.now(cached_at.tzinfo)
                    
                    age = now - cached_at
                    if age <= self.ttl:
                        payload = data.get('payload')
                        if isinstance(payload, str):
                            venues.append(self._decompress_payload(payload))
                        else:
                            venues.append(payload)
            
            return venues
            
        except Exception as e:
            logger.error(f"Error getting venues by city '{city}': {e}")
            return []


class ArtistCacheManager(CacheManager):
    """Specialized cache for artist data."""

    def __init__(self, ttl_days: int = 30, project_id: Optional[str] = None):
        """
        Initialize artist cache manager.

        Args:
            ttl_days: Time-to-live in days (default 30 for artists)
            project_id: GCP project ID
        """
        super().__init__('cached_artists', ttl_days, project_id)

    def get_artist(self, artist_name: str) -> Optional[Dict]:
        """
        Get cached artist data.

        Args:
            artist_name: Name of the artist

        Returns:
            Cached artist data or None if not found
        """
        return self.get(artist_name)

    def set_artist(self, artist_name: str, artist_data: Dict) -> bool:
        """
        Cache artist data.

        Args:
            artist_name: Name of the artist
            artist_data: Artist information to cache

        Returns:
            True if successful, False otherwise
        """
        metadata = {
            'genres': artist_data.get('genres', []),
            'popularity': artist_data.get('popularity'),
            'spotify_id': artist_data.get('spotify_id')
        }
        return self.set(artist_name, artist_data, metadata)

    def get_artists_by_genre(self, genre: str, limit: int = 50) -> List[Dict]:
        """
        Get all cached artists for a specific genre.

        Args:
            genre: Genre to search for
            limit: Maximum number of artists to return

        Returns:
            List of artist data dictionaries
        """
        try:
            query = (self.collection
                    .where(filter=('metadata.genres', 'array_contains', genre))
                    .limit(limit))
            
            artists = []
            for doc in query.stream():
                data = doc.to_dict()
                # Check TTL
                cached_at = data.get('cached_at')
                if cached_at:
                    now = datetime.now()
                    if cached_at.tzinfo:
                        now = datetime.now(cached_at.tzinfo)
                    
                    age = now - cached_at
                    if age <= self.ttl:
                        payload = data.get('payload')
                        if isinstance(payload, str):
                            artists.append(self._decompress_payload(payload))
                        else:
                            artists.append(payload)
            
            return artists
            
        except Exception as e:
            logger.error(f"Error getting artists by genre '{genre}': {e}")
            return []


class PerceptualHashManager:
    """Utilities for generating and comparing perceptual hashes."""

    def __init__(self, hash_size: int = 8, similarity_threshold: int = 5):
        """
        Initialize perceptual hash manager.

        Args:
            hash_size: Size of the hash (default 8 creates 64-bit hash)
            similarity_threshold: Max Hamming distance for similarity (default 5)
        """
        if imagehash is None or Image is None:
            raise ImportError("imagehash and PIL are required for PerceptualHashManager")
            
        self.hash_size = hash_size
        self.similarity_threshold = similarity_threshold

    def generate_phash(self, image_path: str) -> str:
        """
        Generate perceptual hash from image file.

        Args:
            image_path: Path to the image file

        Returns:
            Perceptual hash as hex string
        """
        try:
            image = Image.open(image_path)
            phash = imagehash.phash(image, hash_size=self.hash_size)
            return str(phash)
        except Exception as e:
            logger.error(f"Error generating phash for '{image_path}': {e}")
            raise

    def generate_phash_from_pil(self, image: 'Image.Image') -> str:
        """
        Generate perceptual hash from PIL Image object.

        Args:
            image: PIL Image object

        Returns:
            Perceptual hash as hex string
        """
        try:
            phash = imagehash.phash(image, hash_size=self.hash_size)
            return str(phash)
        except Exception as e:
            logger.error(f"Error generating phash from PIL image: {e}")
            raise

    def generate_phash_from_bytes(self, image_bytes: bytes) -> str:
        """
        Generate perceptual hash from image bytes.

        Args:
            image_bytes: Image data as bytes

        Returns:
            Perceptual hash as hex string
        """
        try:
            from io import BytesIO
            image = Image.open(BytesIO(image_bytes))
            phash = imagehash.phash(image, hash_size=self.hash_size)
            return str(phash)
        except Exception as e:
            logger.error(f"Error generating phash from bytes: {e}")
            raise

    def are_similar(self, phash1: str, phash2: str) -> bool:
        """
        Check if two perceptual hashes are similar.

        Args:
            phash1: First perceptual hash
            phash2: Second perceptual hash

        Returns:
            True if hashes are similar within threshold
        """
        try:
            hash1 = imagehash.hex_to_hash(phash1)
            hash2 = imagehash.hex_to_hash(phash2)
            distance = hash1 - hash2
            return distance <= self.similarity_threshold
        except Exception as e:
            logger.error(f"Error comparing hashes '{phash1}' and '{phash2}': {e}")
            return False

    def hamming_distance(self, phash1: str, phash2: str) -> int:
        """
        Calculate Hamming distance between two hashes.

        Args:
            phash1: First perceptual hash
            phash2: Second perceptual hash

        Returns:
            Hamming distance between the hashes
        """
        try:
            hash1 = imagehash.hex_to_hash(phash1)
            hash2 = imagehash.hex_to_hash(phash2)
            return hash1 - hash2
        except Exception as e:
            logger.error(f"Error calculating distance between '{phash1}' and '{phash2}': {e}")
            return float('inf')

    def find_similar_in_batch(self, target_phash: str, phash_list: List[str]) -> List[Tuple[str, int]]:
        """
        Find all similar hashes in a list with their distances.

        Args:
            target_phash: Hash to compare against
            phash_list: List of hashes to search through

        Returns:
            List of tuples (hash, distance) sorted by distance
        """
        similar = []
        
        try:
            target = imagehash.hex_to_hash(target_phash)

            for phash in phash_list:
                try:
                    current = imagehash.hex_to_hash(phash)
                    distance = target - current
                    if distance <= self.similarity_threshold:
                        similar.append((phash, distance))
                except Exception as e:
                    logger.warning(f"Error processing hash '{phash}': {e}")
                    continue

            return sorted(similar, key=lambda x: x[1])  # Sort by distance
            
        except Exception as e:
            logger.error(f"Error in batch similarity search: {e}")
            return []


class ImageDeduplicationCache(CacheManager):
    """Specialized cache for image deduplication with perceptual hashing."""

    def __init__(self, ttl_days: int = 90, project_id: Optional[str] = None):
        """
        Initialize image deduplication cache.

        Args:
            ttl_days: Time-to-live in days (default 90 for processed images)
            project_id: GCP project ID
        """
        super().__init__('image_deduplication', ttl_days, project_id)
        self.phash_manager = PerceptualHashManager()

    def check_duplicate(self, image_path: str) -> Optional[Dict]:
        """
        Check if image or similar image was already processed.

        Args:
            image_path: Path to the image file

        Returns:
            Dictionary with duplicate information or None if not found
        """
        try:
            phash = self.phash_manager.generate_phash(image_path)

            # First check exact match
            exact_match = self.get(phash, raw=True)
            if exact_match:
                return {
                    'is_duplicate': True,
                    'match_type': 'exact',
                    'phash': phash,
                    'original_data': exact_match,
                    'similarity_score': 1.0
                }

            # For similarity search, we'd need to maintain an index of all phashes
            # This is a simplified version - in production, consider using a 
            # specialized similarity search service or maintaining a phash index
            
            return None
            
        except Exception as e:
            logger.error(f"Error checking duplicate for '{image_path}': {e}")
            return None

    def check_duplicate_by_phash(self, phash: str) -> Optional[Dict]:
        """
        Check if a perceptual hash was already processed.

        Args:
            phash: Perceptual hash string

        Returns:
            Dictionary with duplicate information or None if not found
        """
        try:
            exact_match = self.get(phash, raw=True)
            if exact_match:
                return {
                    'is_duplicate': True,
                    'match_type': 'exact',
                    'phash': phash,
                    'original_data': exact_match,
                    'similarity_score': 1.0
                }
            return None
        except Exception as e:
            logger.error(f"Error checking duplicate by phash '{phash}': {e}")
            return None

    def register_image(self, image_path: str, processing_result: Dict) -> str:
        """
        Register processed image with its perceptual hash.

        Args:
            image_path: Path to the processed image
            processing_result: Results from processing the image

        Returns:
            Perceptual hash of the registered image
        """
        try:
            phash = self.phash_manager.generate_phash(image_path)

            metadata = {
                'image_path': image_path,
                'processed_at': datetime.now(),
                'file_size': processing_result.get('file_size'),
                'dimensions': processing_result.get('dimensions'),
                'format': processing_result.get('format')
            }

            self.set(phash, processing_result, metadata, raw=True)
            return phash
            
        except Exception as e:
            logger.error(f"Error registering image '{image_path}': {e}")
            raise

    def register_image_by_phash(self, phash: str, processing_result: Dict, 
                               metadata: Optional[Dict] = None) -> bool:
        """
        Register processed image using existing perceptual hash.

        Args:
            phash: Perceptual hash of the image
            processing_result: Results from processing the image
            metadata: Optional metadata about the image

        Returns:
            True if successful, False otherwise
        """
        try:
            default_metadata = {
                'processed_at': datetime.now(),
                'registration_method': 'by_phash'
            }
            if metadata:
                default_metadata.update(metadata)

            return self.set(phash, processing_result, default_metadata, raw=True)
            
        except Exception as e:
            logger.error(f"Error registering image by phash '{phash}': {e}")
            return False

    def get_similar_images(self, target_phash: str, limit: int = 10) -> List[Dict]:
        """
        Find similar images based on perceptual hash.
        
        Note: This is a simplified implementation. For production use,
        consider implementing a proper similarity index.

        Args:
            target_phash: Hash to find similar images for
            limit: Maximum number of similar images to return

        Returns:
            List of similar image data
        """
        # This would require a more sophisticated implementation
        # For now, just return exact matches
        exact_match = self.get(target_phash, raw=True)
        return [exact_match] if exact_match else []


class CostAwareCacheManager(CacheManager):
    """Cache manager with API cost tracking."""

    # Approximate costs per API call (in USD)
    API_COSTS = {
        'tavily_search': 0.001,  # $0.001 per search
        'openrouter_llm': 0.002,  # $0.002 per synthesis
        'geocoding': 0.005,       # $0.005 per geocode
        'spotify_api': 0.0001,    # $0.0001 per API call
        'musicbrainz_api': 0.0,   # Free API
    }

    def __init__(self, collection_name: str, ttl_days: int = 30, 
                 project_id: Optional[str] = None):
        """
        Initialize cost-aware cache manager.

        Args:
            collection_name: Firestore collection name
            ttl_days: Time-to-live in days
            project_id: GCP project ID
        """
        super().__init__(collection_name, ttl_days, project_id)
        self.cost_stats = {
            'total_savings': 0.0,
            'api_calls_avoided': 0,
            'cost_by_api': {api: 0.0 for api in self.API_COSTS.keys()}
        }

    def get_with_cost_tracking(self, key: str, api_type: str, raw: bool = False) -> Optional[Dict[str, Any]]:
        """
        Get cached data with cost tracking.

        Args:
            key: Cache key
            api_type: Type of API call this cache hit avoids
            raw: If True, use key as-is without normalization

        Returns:
            Cached data or None if not found
        """
        result = self.get(key, raw)
        
        if result is not None and api_type in self.API_COSTS:
            # Track cost savings
            cost_saved = self.API_COSTS[api_type]
            self.cost_stats['total_savings'] += cost_saved
            self.cost_stats['api_calls_avoided'] += 1
            self.cost_stats['cost_by_api'][api_type] += cost_saved
            
        return result

    def calculate_savings(self) -> float:
        """
        Calculate estimated cost savings from cache hits.

        Returns:
            Total estimated cost savings in USD
        """
        return self.cost_stats['total_savings']

    def get_cost_stats(self) -> Dict[str, Any]:
        """
        Get detailed cost statistics.

        Returns:
            Dictionary with cost tracking information
        """
        cache_stats = self.get_stats()
        
        return {
            'cache_performance': cache_stats,
            'cost_savings': self.cost_stats,
            'avg_cost_per_hit': (
                self.cost_stats['total_savings'] / cache_stats['hits'] 
                if cache_stats['hits'] > 0 else 0
            ),
            'estimated_monthly_savings': self.cost_stats['total_savings'] * 30  # Rough estimate
        }

    def reset_cost_stats(self) -> None:
        """Reset cost tracking statistics."""
        self.cost_stats = {
            'total_savings': 0.0,
            'api_calls_avoided': 0,
            'cost_by_api': {api: 0.0 for api in self.API_COSTS.keys()}
        }


# Convenience factory functions
def create_venue_cache(ttl_days: int = 7, project_id: Optional[str] = None) -> VenueCacheManager:
    """Create a venue cache manager instance."""
    return VenueCacheManager(ttl_days=ttl_days, project_id=project_id)


def create_artist_cache(ttl_days: int = 30, project_id: Optional[str] = None) -> ArtistCacheManager:
    """Create an artist cache manager instance."""
    return ArtistCacheManager(ttl_days=ttl_days, project_id=project_id)


def create_image_dedup_cache(ttl_days: int = 90, project_id: Optional[str] = None) -> ImageDeduplicationCache:
    """Create an image deduplication cache manager instance."""
    return ImageDeduplicationCache(ttl_days=ttl_days, project_id=project_id)


def create_cost_aware_cache(collection_name: str, ttl_days: int = 30, 
                           project_id: Optional[str] = None) -> CostAwareCacheManager:
    """Create a cost-aware cache manager instance."""
    return CostAwareCacheManager(collection_name=collection_name, ttl_days=ttl_days, project_id=project_id)


class ProgressiveEntityCache(CostAwareCacheManager):
    """Multi-level progressive caching for entities with cost optimization."""
    
    def __init__(self, project_id: Optional[str] = None):
        super().__init__('progressive_entity_cache', ttl_days=30, project_id=project_id)
        
        # Cache levels with different TTL and data complexity
        self.cache_levels = {
            'basic': {'ttl_days': 7, 'max_data_points': 3, 'api_cost_saved': 0.002},
            'standard': {'ttl_days': 14, 'max_data_points': 8, 'api_cost_saved': 0.005}, 
            'complete': {'ttl_days': 30, 'max_data_points': 15, 'api_cost_saved': 0.010}
        }
        
        # Level-specific field mappings
        self.level_fields = {
            'basic': [
                'name', 'entity_type', 'location', 'confidence', 
                'source', 'enrichment_needed'
            ],
            'standard': [
                'name', 'entity_type', 'location', 'genres', 'social_media', 
                'popularity', 'confidence', 'spotify_id', 'biography', 'website'
            ],
            'complete': None  # All fields
        }
        
        # Progressive enrichment statistics
        self.progressive_stats = {
            'cache_hits_by_level': {level: 0 for level in self.cache_levels.keys()},
            'upgrades_performed': 0,
            'downgrades_performed': 0,
            'cost_savings_by_level': {level: 0.0 for level in self.cache_levels.keys()}
        }
    
    def get_progressive_data(self, entity_name: str, entity_type: str, 
                           requested_level: str = 'basic') -> Optional[Dict[str, Any]]:
        """
        Get cached data progressively by enrichment level.
        
        Args:
            entity_name: Name of the entity
            entity_type: Type of entity (artist, venue, etc.)
            requested_level: Requested enrichment level
            
        Returns:
            Cached data at requested level or None if not found
        """
        if requested_level not in self.cache_levels:
            requested_level = 'basic'
        
        cache_key = f"{entity_type}_{entity_name}"
        
        # Try to get data at requested level or higher
        for level in ['complete', 'standard', 'basic']:
            if self._level_satisfies_request(level, requested_level):
                level_key = f"{cache_key}_{level}"
                cached_data = self.get_with_cost_tracking(level_key, 'tavily_search')
                
                if cached_data:
                    # Track cache hit statistics
                    self.progressive_stats['cache_hits_by_level'][level] += 1
                    cost_saved = self.cache_levels[level]['api_cost_saved']
                    self.progressive_stats['cost_savings_by_level'][level] += cost_saved
                    
                    # Filter to requested level if data is more detailed
                    filtered_data = self._filter_to_level(cached_data, requested_level)
                    
                    logger.debug(f"Progressive cache hit: {entity_name} at {level} level")
                    return filtered_data
        
        return None  # Cache miss at all levels
    
    def set_progressive_data(self, entity_name: str, entity_type: str,
                           enrichment_data: Dict[str, Any], level: str) -> bool:
        """
        Store data at appropriate cache level with level-specific TTL.
        
        Args:
            entity_name: Name of the entity
            entity_type: Type of entity
            enrichment_data: Enrichment data to cache
            level: Cache level to store at
            
        Returns:
            True if successful, False otherwise
        """
        if level not in self.cache_levels:
            level = 'basic'
        
        cache_key = f"{entity_type}_{entity_name}"
        level_config = self.cache_levels[level]
        
        # Filter data to level requirements
        filtered_data = self._filter_to_level(enrichment_data, level)
        
        # Add level-specific metadata
        filtered_data['cache_level'] = level
        filtered_data['cached_at'] = datetime.now().isoformat()
        filtered_data['entity_type'] = entity_type
        filtered_data['enrichment_quality_score'] = self._calculate_quality_score(filtered_data)
        
        # Store with level-specific TTL
        original_ttl = self.ttl
        self.ttl = timedelta(days=level_config['ttl_days'])
        
        level_key = f"{cache_key}_{level}"
        success = self.set(
            level_key,
            filtered_data,
            {
                'enrichment_level': level, 
                'entity_type': entity_type,
                'data_points': len([k for k in filtered_data.keys() if filtered_data[k]]),
                'quality_score': filtered_data.get('enrichment_quality_score', 0.0)
            }
        )
        
        # Restore original TTL
        self.ttl = original_ttl
        
        if success:
            logger.info(f"Cached {entity_name} at {level} level with {len(filtered_data)} data points")
        
        return success
    
    def upgrade_cache_level(self, entity_name: str, entity_type: str,
                          from_level: str, to_level: str,
                          additional_data: Dict[str, Any]) -> bool:
        """
        Upgrade cached entity from lower to higher enrichment level.
        
        Args:
            entity_name: Name of the entity
            entity_type: Type of entity
            from_level: Current cache level
            to_level: Target cache level
            additional_data: Additional enrichment data
            
        Returns:
            True if upgrade successful, False otherwise
        """
        if not self._is_valid_upgrade(from_level, to_level):
            logger.warning(f"Invalid cache upgrade: {from_level} -> {to_level}")
            return False
        
        # Get existing data
        existing_data = self.get_progressive_data(entity_name, entity_type, from_level)
        if not existing_data:
            logger.warning(f"Cannot upgrade: no existing data at {from_level} level")
            return False
        
        # Merge with additional data
        merged_data = {**existing_data, **additional_data}
        merged_data['upgraded_from'] = from_level
        merged_data['upgrade_timestamp'] = datetime.now().isoformat()
        
        # Store at new level
        success = self.set_progressive_data(entity_name, entity_type, merged_data, to_level)
        
        if success:
            self.progressive_stats['upgrades_performed'] += 1
            logger.info(f"Upgraded {entity_name} cache: {from_level} -> {to_level}")
            
            # Optionally clean up old level to save space
            self._cleanup_old_level(entity_name, entity_type, from_level)
        
        return success
    
    def get_cache_efficiency_report(self) -> Dict[str, Any]:
        """Generate comprehensive cache efficiency report."""
        total_hits = sum(self.progressive_stats['cache_hits_by_level'].values())
        total_cost_saved = sum(self.progressive_stats['cost_savings_by_level'].values())
        
        cache_stats = self.get_cost_stats()
        
        return {
            'progressive_stats': self.progressive_stats,
            'total_cache_hits': total_hits,
            'total_cost_savings': total_cost_saved,
            'hit_distribution': {
                level: hits / total_hits if total_hits > 0 else 0
                for level, hits in self.progressive_stats['cache_hits_by_level'].items()
            },
            'average_cost_per_hit': total_cost_saved / total_hits if total_hits > 0 else 0,
            'cache_levels': self.cache_levels,
            'underlying_cache_stats': cache_stats
        }
    
    def _level_satisfies_request(self, available_level: str, requested_level: str) -> bool:
        """Check if available cache level satisfies the requested level."""
        level_hierarchy = ['basic', 'standard', 'complete']
        
        try:
            available_idx = level_hierarchy.index(available_level)
            requested_idx = level_hierarchy.index(requested_level)
            return available_idx >= requested_idx
        except ValueError:
            return False
    
    def _filter_to_level(self, data: Dict[str, Any], level: str) -> Dict[str, Any]:
        """Filter enrichment data to specified level."""
        if level == 'complete' or level not in self.level_fields:
            return data.copy()
        
        allowed_fields = self.level_fields[level]
        filtered = {}
        
        for field in allowed_fields:
            if field in data and data[field] is not None:
                filtered[field] = data[field]
        
        # Always preserve metadata fields
        metadata_fields = ['cache_level', 'cached_at', 'entity_type', 'enrichment_quality_score']
        for field in metadata_fields:
            if field in data:
                filtered[field] = data[field]
        
        return filtered
    
    def _calculate_quality_score(self, data: Dict[str, Any]) -> float:
        """Calculate quality score for enrichment data."""
        score = 0.0
        total_possible = 0.0
        
        # Score based on completeness of key fields
        key_fields = {
            'name': 0.2,
            'biography': 0.15,
            'genres': 0.15,
            'location': 0.1,
            'social_media': 0.1,
            'spotify_id': 0.1,
            'popularity': 0.1,
            'website': 0.05,
            'confidence': 0.05
        }
        
        for field, weight in key_fields.items():
            total_possible += weight
            if field in data and data[field]:
                if isinstance(data[field], (list, dict)):
                    if len(data[field]) > 0:
                        score += weight
                elif isinstance(data[field], str):
                    if len(data[field].strip()) > 0:
                        score += weight
                elif isinstance(data[field], (int, float)):
                    if data[field] > 0:
                        score += weight
                else:
                    score += weight
        
        return score / total_possible if total_possible > 0 else 0.0
    
    def _is_valid_upgrade(self, from_level: str, to_level: str) -> bool:
        """Check if upgrade path is valid."""
        level_hierarchy = ['basic', 'standard', 'complete']
        
        try:
            from_idx = level_hierarchy.index(from_level)
            to_idx = level_hierarchy.index(to_level)
            return to_idx > from_idx
        except ValueError:
            return False
    
    def _cleanup_old_level(self, entity_name: str, entity_type: str, old_level: str) -> None:
        """Clean up old cache level after upgrade."""
        try:
            cache_key = f"{entity_type}_{entity_name}_{old_level}"
            self.delete(cache_key)
            logger.debug(f"Cleaned up old cache level: {cache_key}")
        except Exception as e:
            logger.warning(f"Failed to clean up old cache level: {e}")
    
    def reset_progressive_stats(self) -> None:
        """Reset progressive caching statistics."""
        self.progressive_stats = {
            'cache_hits_by_level': {level: 0 for level in self.cache_levels.keys()},
            'upgrades_performed': 0,
            'downgrades_performed': 0,
            'cost_savings_by_level': {level: 0.0 for level in self.cache_levels.keys()}
        }


def create_progressive_cache(project_id: Optional[str] = None) -> ProgressiveEntityCache:
    """Create a progressive entity cache manager instance."""
    return ProgressiveEntityCache(project_id=project_id)
