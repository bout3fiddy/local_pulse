# Cache Manager Utilities

High-performance caching utility layer that agents can use directly for storing and retrieving enrichment data, avoiding redundant API calls and reducing costs.

## Key Features

### 🚀 Direct Synchronous Access

- Agents instantiate and use CacheManager directly - no orchestrator involvement
- Fast, blocking calls for immediate results
- Sub-10ms response times for cache operations

### ⏰ TTL Management

- Automatic expiration checking with configurable TTLs
- Timezone-aware datetime handling
- Automatic cleanup of expired entries

### 🔑 Key Normalization

- Unicode normalization (NFKD) for consistent keys
- Collision-resistant key generation with MD5 hashing
- Special character handling and cleanup

### 🖼️ Perceptual Hash Support

- `PerceptualHashManager` for generating and comparing image hashes
- `ImageDeduplicationCache` for content-based duplicate detection
- Similarity detection using Hamming distance calculations
- Cache keys based on perceptual hashes instead of file paths

### 💰 Cost Tracking

- API cost tracking and savings calculation
- Performance statistics and hit rate monitoring
- Estimated monthly savings reporting

### ⚡ Performance Optimizations

- Connection pooling with reused Firestore clients
- Batch operations for multi-get/set operations
- Payload compression for large data (>1KB)
- Thread-safe operations with proper locking

## Cache Manager Classes

### 1. CacheManager (Base Class)

```python
from de_onderbuik.utils.cache_manager import CacheManager

cache = CacheManager('my_collection', ttl_days=30)

# Basic operations
cache.set('key', {'data': 'value'})
data = cache.get('key')
cache.delete('key')

# Batch operations
results = cache.get_multi(['key1', 'key2', 'key3'])

# Statistics
stats = cache.get_stats()
print(f"Hit rate: {stats['hit_rate']:.2%}")
```

### 2. VenueCacheManager

```python
from de_onderbuik.utils.cache_manager import VenueCacheManager

venue_cache = VenueCacheManager(ttl_days=7)

# Location-aware caching
venue_cache.set_venue('Madison Square Garden', venue_data, 'New York')
venue = venue_cache.get_venue('Madison Square Garden', 'New York')

# Query by city
venues = venue_cache.get_venues_by_city('New York', limit=50)
```

### 3. ArtistCacheManager

```python
from de_onderbuik.utils.cache_manager import ArtistCacheManager

artist_cache = ArtistCacheManager(ttl_days=30)

# Artist caching
artist_cache.set_artist('The Beatles', artist_data)
artist = artist_cache.get_artist('The Beatles')

# Query by genre
rock_artists = artist_cache.get_artists_by_genre('rock', limit=25)
```

### 4. PerceptualHashManager

```python
from de_onderbuik.utils.cache_manager import PerceptualHashManager

phash_manager = PerceptualHashManager(hash_size=8, similarity_threshold=5)

# Generate hashes
phash = phash_manager.generate_phash('image.jpg')
phash_from_pil = phash_manager.generate_phash_from_pil(pil_image)
phash_from_bytes = phash_manager.generate_phash_from_bytes(image_bytes)

# Compare similarity
is_similar = phash_manager.are_similar(phash1, phash2)
distance = phash_manager.hamming_distance(phash1, phash2)

# Batch similarity search
similar_hashes = phash_manager.find_similar_in_batch(target_hash, hash_list)
```

### 5. ImageDeduplicationCache

```python
from de_onderbuik.utils.cache_manager import ImageDeduplicationCache

dedup_cache = ImageDeduplicationCache(ttl_days=90)

# Check for duplicates
duplicate_info = dedup_cache.check_duplicate('new_image.jpg')
if duplicate_info:
    print(f"Duplicate found: {duplicate_info['match_type']}")
else:
    # Process and register new image
    processing_result = process_image('new_image.jpg')
    phash = dedup_cache.register_image('new_image.jpg', processing_result)
```

### 6. CostAwareCacheManager

```python
from de_onderbuik.utils.cache_manager import CostAwareCacheManager

cost_cache = CostAwareCacheManager('enrichment_cache', ttl_days=30)

# Track cost savings
data = cost_cache.get_with_cost_tracking('venue_key', 'tavily_search')
if data is None:
    # Perform expensive API call
    data = call_expensive_api()
    cost_cache.set('venue_key', data)

# Get cost statistics
cost_stats = cost_cache.get_cost_stats()
print(f"Total savings: ${cost_stats['cost_savings']['total_savings']:.3f}")
```

## Factory Functions

Convenient factory functions for common cache types:

```python
from de_onderbuik.utils.cache_manager import (
    create_venue_cache,
    create_artist_cache,
    create_image_dedup_cache,
    create_cost_aware_cache
)

# Create specialized caches
venue_cache = create_venue_cache(ttl_days=7)
artist_cache = create_artist_cache(ttl_days=30)
image_cache = create_image_dedup_cache(ttl_days=90)
cost_cache = create_cost_aware_cache('my_collection', ttl_days=15)
```

## Usage in Agents

### Direct Agent Integration

```python
from de_onderbuik.agent.core.base_agent import BaseAgent
from de_onderbuik.utils.cache_manager import VenueCacheManager

class VenueEnrichmentAgent(BaseAgent):
    def __init__(self):
        super().__init__()
        # Direct instantiation - no orchestrator needed
        self.cache = VenueCacheManager(ttl_days=7)

    async def enrich_venue(self, venue_name: str, city: str) -> Dict:
        # Direct, synchronous cache check
        cached = self.cache.get_venue(venue_name, city)
        if cached:
            return {'venue': cached, 'source': 'cache'}

        # Perform expensive enrichment
        enriched = await self._fetch_from_apis(venue_name, city)

        # Direct cache write
        self.cache.set_venue(venue_name, enriched, city)

        return {'venue': enriched, 'source': 'api'}
```

## Performance Characteristics

### Response Times

- **Cache Hit**: < 10ms average response time
- **Cache Miss**: < 5ms for miss detection
- **Batch Operations**: ~50ms for 100 keys
- **Key Normalization**: < 1ms per key

### Memory Usage

- **Minimal Memory Footprint**: Stateless design with Firestore backend
- **Compression**: Automatic gzip compression for payloads > 1KB
- **Connection Pooling**: Reused Firestore clients

### Concurrency

- **Thread-Safe**: All operations use proper locking
- **Concurrent Access**: Supports multiple agents accessing same cache
- **Race Condition Prevention**: Atomic operations where needed

## Cost Tracking

The system tracks API costs and calculates savings:

```python
# Approximate costs per API call (configurable)
API_COSTS = {
    'tavily_search': 0.001,    # $0.001 per search
    'openrouter_llm': 0.002,   # $0.002 per synthesis
    'geocoding': 0.005,        # $0.005 per geocode
    'spotify_api': 0.0001,     # $0.0001 per API call
    'musicbrainz_api': 0.0,    # Free API
}
```

### Cost Statistics

```python
cost_stats = cost_cache.get_cost_stats()
# Returns:
{
    'cache_performance': {...},
    'cost_savings': {
        'total_savings': 0.123,
        'api_calls_avoided': 50,
        'cost_by_api': {...}
    },
    'avg_cost_per_hit': 0.00246,
    'estimated_monthly_savings': 3.69
}
```

## Error Handling

All cache operations include comprehensive error handling:

- **Firestore Failures**: Graceful degradation, operations return None/False
- **Network Issues**: Automatic retry logic (configurable)
- **Data Corruption**: Validation and cleanup
- **TTL Edge Cases**: Timezone handling and clock skew tolerance

## Configuration

### Environment Variables

```bash
# Optional: Override default Firestore project
GOOGLE_CLOUD_PROJECT=your-project-id

# Optional: Custom TTL defaults
CACHE_DEFAULT_TTL_DAYS=30
VENUE_CACHE_TTL_DAYS=7
ARTIST_CACHE_TTL_DAYS=30
IMAGE_CACHE_TTL_DAYS=90
```

### Firestore Collections

The cache system uses these Firestore collections:

- `cached_venues` - Venue enrichment data
- `cached_artists` - Artist enrichment data
- `image_deduplication` - Processed image tracking
- Custom collections via `CacheManager('collection_name')`

## Best Practices

### 1. Choose Appropriate TTLs

- **Venues**: 7 days (locations change infrequently)
- **Artists**: 30 days (artist data is relatively stable)
- **Images**: 90 days (prevent reprocessing recent images)
- **API Results**: 1-7 days (depends on data freshness needs)

### 2. Use Specialized Managers

```python
# Good: Use specialized managers for domain-specific logic
venue_cache = VenueCacheManager()
artist_cache = ArtistCacheManager()

# Avoid: Generic cache for everything
generic_cache = CacheManager('everything')
```

### 3. Implement Cost Tracking

```python
# Track costs for expensive operations
data = cost_cache.get_with_cost_tracking(key, 'tavily_search')
if data is None:
    data = expensive_api_call()
    cost_cache.set(key, data)
```

### 4. Handle Cache Misses Gracefully

```python
def get_venue_data(venue_name, city):
    cached = venue_cache.get_venue(venue_name, city)
    if cached:
        return cached

    # Always have a fallback
    try:
        fresh_data = fetch_from_api(venue_name, city)
        venue_cache.set_venue(venue_name, fresh_data, city)
        return fresh_data
    except Exception:
        # Return minimal data or raise appropriate error
        return {'name': venue_name, 'city': city, 'status': 'unavailable'}
```

### 5. Monitor Performance

```python
# Regular monitoring
stats = cache.get_stats()
if stats['hit_rate'] < 0.7:  # Less than 70% hit rate
    logger.warning(f"Low cache hit rate: {stats['hit_rate']:.2%}")

# Cost monitoring
cost_stats = cost_cache.get_cost_stats()
logger.info(f"Monthly savings: ${cost_stats['estimated_monthly_savings']:.2f}")
```

## Testing

The cache system includes comprehensive tests with 86% coverage:

```bash
# Run cache manager tests
poetry run pytest de_onderbuik/tests/unit/utils/test_cache_manager.py -v

# Run with coverage
poetry run pytest de_onderbuik/tests/unit/utils/test_cache_manager.py --cov=de_onderbuik.utils.cache_manager --cov-report=term-missing
```

Test coverage includes:

- ✅ Key generation and normalization (77 tests)
- ✅ TTL management and expiration logic
- ✅ Batch operations and performance
- ✅ Error handling scenarios
- ✅ Concurrency and thread safety
- ✅ Performance characteristics
- ✅ Cost tracking functionality
- ✅ Perceptual hashing operations
- ✅ Image deduplication logic
- ✅ Hash distance calculations
