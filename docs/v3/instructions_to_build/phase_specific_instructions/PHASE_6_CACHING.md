# Phase 6: Caching — Code Directives (Production-Hardened)

## Objective

Implement a comprehensive multi-tier caching strategy to minimize API calls, reduce latency, and optimize costs across all system components in a distributed, production-safe environment.

## Critical Decisions & Rationale

### 1. Multi-Tier Cache Architecture

**Directive**: Implement three cache tiers with automatic promotion and demotion, designed for stateless, distributed deployment.

```python
# Cache tier architecture:
class CacheTierManager:
    def __init__(self):
        # L1: In-memory cache (fastest, smallest)
        self.memory_cache = TTLCache(
            maxsize=1000,  # Items
            ttl=300  # 5 minutes
        )

        # L2: Redis cache (fast, medium)
        self.redis_cache = Redis(
            host=settings.REDIS_HOST,
            decode_responses=True,
            max_connections=50
        )

        # L3: Firestore cache collection (persistent, largest)
        self.firestore_cache = Firestore()

        # Cache statistics (distributed-safe)
        self.stats = DistributedCacheStatistics(self.redis_cache)

    async def get(self, key: str, cache_type: str = "all") -> Optional[Any]:
        """Retrieve from cache with automatic promotion."""

        start_time = time.time()

        # L1: Check memory first
        if cache_type in ["all", "memory"]:
            value = self.memory_cache.get(key)
            if value is not None:
                await self.stats.record_hit("L1", time.time() - start_time)
                return value

        # L2: Check Redis
        if cache_type in ["all", "redis"]:
            value = await self.redis_cache.get(key)
            if value:
                # Promote to L1
                self.memory_cache[key] = value
                await self.stats.record_hit("L2", time.time() - start_time)
                return json.loads(value)

        # L3: Check Firestore
        if cache_type in ["all", "firestore"]:
            doc = await self.firestore_cache.get(f"cache/{key}")
            if doc and self.is_valid(doc):
                value = doc["value"]
                # Promote to L1 and L2
                await self.promote_to_upper_tiers(key, value, doc)
                await self.stats.record_hit("L3", time.time() - start_time)
                return value

        await self.stats.record_miss(time.time() - start_time)
        return None

    async def set(self, key: str, value: Any, ttl: int = 3600):
        """Store in all appropriate cache tiers."""

        # Determine which tiers based on value size and importance
        size = len(json.dumps(value))

        # L1: Small, frequently accessed items
        if size < 10240:  # 10KB
            self.memory_cache[key] = value

        # L2: Medium items
        if size < 1048576:  # 1MB
            await self.redis_cache.setex(
                key,
                ttl,
                json.dumps(value)
            )

        # L3: Everything (persistent)
        await self.firestore_cache.set(f"cache/{key}", {
            "value": value,
            "created_at": datetime.now(),
            "ttl": ttl,
            "size": size,
            "access_count": 0
        })

    async def promote_to_upper_tiers(self, key: str, value: Any, doc: Dict):
        """Promote hot data to faster tiers using optimized logic."""

        # Atomically increment and get the NEW access count
        await self.firestore_cache.update(f"cache/{key}", {
            "access_count": firestore.Increment(1),
            "last_accessed": datetime.now()
        })

        # Use the pre-increment value for promotion decisions
        current_access_count = doc.get("access_count", 0)

        # Promote based on access patterns using known count
        if current_access_count >= 10:
            # Hot item - promote to Redis
            await self.redis_cache.setex(key, 3600, json.dumps(value))

        if current_access_count >= 50:
            # Very hot - promote to memory
            self.memory_cache[key] = value
```

**Why Multi-Tier**:

- Optimizes for access patterns
- Balances speed vs capacity
- Automatic hot data promotion
- Cost-effective storage
- Stateless design for horizontal scaling

**Alternatives Considered**:

- Single Redis cache: Limited by memory
- Only in-memory: Lost on restart, not shared across instances
- Only persistent: Too slow for hot paths

**Recommendation**: Use all three tiers with smart promotion logic and distributed-safe operations.

### 2. Cache Key Strategy

**Directive**: Use hierarchical, versioned cache keys with namespace separation and collision-resistant hashing.

```python
# Cache key generation:
class CacheKeyGenerator:
    def __init__(self):
        self.version = "v1"  # Cache version for invalidation
        self.namespace_separator = ":"

    def generate_key(self,
                    namespace: str,
                    operation: str,
                    params: Dict) -> str:
        """Generate consistent cache keys with collision-resistant hashing."""

        # Sort params for consistency
        sorted_params = sorted(params.items())

        # Use SHA256 for better collision resistance
        param_hash = hashlib.sha256(
            json.dumps(sorted_params).encode()
        ).hexdigest()[:16]  # First 16 chars of SHA256

        # Hierarchical key structure
        key_parts = [
            self.version,
            namespace,
            operation,
            param_hash
        ]

        return self.namespace_separator.join(key_parts)

    def generate_pattern(self, namespace: str = "*", operation: str = "*") -> str:
        """Generate key pattern for bulk operations."""

        pattern_parts = [
            self.version,
            namespace,
            operation,
            "*"
        ]

        return self.namespace_separator.join(pattern_parts)

    # Specific key generators
    def embedding_key(self, text: str) -> str:
        """Key for embedding cache."""
        text_hash = hashlib.sha256(text.encode()).hexdigest()
        return f"{self.version}:embeddings:{text_hash}"

    def search_key(self, query: str, filters: Dict = None) -> str:
        """Key for search result cache."""
        return self.generate_key(
            "search",
            "results",
            {"query": query, "filters": filters or {}}
        )

    def context_key(self, context_id: str) -> str:
        """Key for context document cache."""
        return f"{self.version}:contexts:{context_id}"

    def entity_key(self, entity_name: str, entity_type: str) -> str:
        """Key for entity enrichment cache."""
        normalized_name = entity_name.lower().replace(" ", "_")
        return f"{self.version}:entities:{entity_type}:{normalized_name}"
```

**Why This Key Strategy**:

- Versioning enables cache invalidation
- Namespaces prevent collisions
- SHA256 provides superior collision resistance over MD5
- Consistent hashing for params
- 16 character hash provides 64 bits of entropy

### 3. Intelligent Cache Invalidation (Production-Safe)

**Directive**: Implement smart invalidation with cascading and TTL strategies using distributed-safe dependency tracking. **CRITICAL: Never use Redis KEYS command in production - always use SCAN for pattern matching.**

```python
# Cache invalidation with distributed dependency tracking:
class CacheInvalidator:
    def __init__(self):
        self.cache = CacheTierManager()
        self.redis_cache = Redis(
            host=settings.REDIS_HOST,
            decode_responses=True
        )
        # Dependency tracking in Redis for distributed safety
        self.dependency_prefix = "cache:deps:"

    async def register_dependency(self, key: str, depends_on: str):
        """Register cache dependency in distributed store."""

        # Use Redis Sets to track dependencies
        dep_key = f"{self.dependency_prefix}{depends_on}"
        await self.redis_cache.sadd(dep_key, key)

        # Set TTL on dependency tracking to auto-cleanup
        await self.redis_cache.expire(dep_key, 86400)  # 24 hours

    async def get_dependencies(self, key: str) -> List[str]:
        """Get all dependent keys from distributed store."""

        dep_key = f"{self.dependency_prefix}{key}"
        dependencies = await self.redis_cache.smembers(dep_key)
        return list(dependencies) if dependencies else []

    async def invalidate(self, key: str, cascade: bool = True):
        """Invalidate cache entry and dependencies."""

        # Remove from all tiers
        await self.invalidate_all_tiers(key)

        # Cascade to dependent caches
        if cascade:
            dependent_keys = await self.get_dependencies(key)
            for dep_key in dependent_keys:
                await self.invalidate(dep_key, cascade=False)

        # Clean up dependency tracking
        dep_key = f"{self.dependency_prefix}{key}"
        await self.redis_cache.delete(dep_key)

    async def invalidate_pattern(self, pattern: str):
        """
        Invalidate all keys matching pattern using SCAN (production-safe).
        CRITICAL: Never use KEYS command - always use SCAN for production safety.
        """

        # Use SCAN for non-blocking, production-safe iteration
        cursor = 0
        batch_size = 100

        while True:
            cursor, keys = await self.redis_cache.scan(
                cursor,
                match=pattern,
                count=batch_size
            )

            # Process batch of keys
            if keys:
                pipeline = self.redis_cache.pipeline()
                for key in keys:
                    pipeline.delete(key)
                await pipeline.execute()

                # Also invalidate from other tiers
                for key in keys:
                    await self.invalidate_all_tiers(key, skip_redis=True)

            # Check if iteration is complete
            if cursor == 0:
                break

    async def invalidate_namespace(self, namespace: str):
        """Invalidate entire namespace using SCAN."""

        pattern = f"{self.cache.version}:{namespace}:*"
        await self.invalidate_pattern(pattern)

    async def invalidate_all_tiers(self, key: str, skip_redis: bool = False):
        """Remove key from all cache tiers."""

        # L1: Memory cache (instance-local)
        if key in self.cache.memory_cache:
            del self.cache.memory_cache[key]

        # L2: Redis cache
        if not skip_redis:
            await self.redis_cache.delete(key)

        # L3: Firestore
        try:
            await self.cache.firestore_cache.delete(f"cache/{key}")
        except Exception as e:
            logger.warning(f"Failed to delete from Firestore: {e}")

    async def smart_ttl(self, key: str, base_ttl: int) -> int:
        """Calculate smart TTL based on access patterns."""

        # Get access statistics from distributed store
        stats = await self.get_access_stats_from_redis(key)

        if not stats:
            return base_ttl

        # Adjust TTL based on access frequency
        access_rate = stats["access_count"] / max(stats["age_hours"], 1)

        if access_rate > 10:  # Very hot
            return base_ttl * 2
        elif access_rate > 5:  # Hot
            return int(base_ttl * 1.5)
        elif access_rate < 1:  # Cold
            return base_ttl // 2
        else:
            return base_ttl

    async def get_access_stats_from_redis(self, key: str) -> Optional[Dict]:
        """Get access statistics from Redis (distributed-safe)."""

        stats_key = f"cache:stats:{key}"
        stats = await self.redis_cache.hgetall(stats_key)

        if stats:
            return {
                "access_count": int(stats.get("access_count", 0)),
                "age_hours": float(stats.get("age_hours", 1))
            }
        return None
```

**Why Smart Invalidation with SCAN**:

- **SCAN is production-safe**: Non-blocking iteration prevents Redis server freezes
- Distributed dependency tracking via Redis Sets
- Maintains cache consistency across instances
- Handles dependencies properly
- Optimizes TTL dynamically
- Supports bulk operations safely

### 4. Specialized Caches

**Directive**: Implement purpose-built caches for specific data types with appropriate invalidation strategies.

```python
# Embedding cache:
class EmbeddingCache:
    def __init__(self):
        self.cache = CacheTierManager()
        self.batch_size = 100

    async def get_or_generate(self, texts: List[str]) -> List[List[float]]:
        """Get embeddings from cache or generate."""

        results = []
        to_generate = []
        text_to_index = {}

        # Check cache for each text
        for i, text in enumerate(texts):
            key = self.generate_key(text)
            cached = await self.cache.get(key)

            if cached:
                results.append((i, cached))
            else:
                to_generate.append(text)
                text_to_index[text] = i

        # Generate missing embeddings in batches
        if to_generate:
            for batch_start in range(0, len(to_generate), self.batch_size):
                batch = to_generate[batch_start:batch_start + self.batch_size]

                # Generate embeddings
                embeddings = await self.generate_embeddings(batch)

                # Cache and collect results
                for text, embedding in zip(batch, embeddings):
                    key = self.generate_key(text)
                    await self.cache.set(key, embedding, ttl=86400 * 7)  # 7 days
                    results.append((text_to_index[text], embedding))

        # Sort by original index and return
        results.sort(key=lambda x: x[0])
        return [emb for _, emb in results]

# Search result cache with TTL-based freshness:
class SearchResultCache:
    def __init__(self):
        self.cache = CacheTierManager()
        self.ttl = 1800  # 30 minutes - fixed TTL for simplicity

    async def get_or_search(self,
                           query: str,
                           filters: Dict = None) -> List[SearchResult]:
        """
        Get search results from cache or execute search.

        Note: This cache relies on a short, fixed TTL (30 minutes) to manage
        data freshness rather than complex invalidation logic, as tracking
        all dependencies for search queries is impractical in production.
        """

        # Generate cache key
        key = self.cache.generate_search_key(query, filters)

        # Try cache
        cached = await self.cache.get(key)
        if cached:
            return [SearchResult(**r) for r in cached]

        # Execute search
        results = await self.execute_search(query, filters)

        # Cache results with fixed TTL
        await self.cache.set(
            key,
            [r.dict() for r in results],
            ttl=self.ttl
        )

        return results

    # Note: Removed invalidate_on_update method
    # Search cache relies on TTL expiration for data freshness

# Response cache:
class ResponseCache:
    def __init__(self):
        self.cache = CacheTierManager()

    async def get_or_generate(self,
                             query: str,
                             context: str) -> str:
        """Cache LLM responses for identical queries."""

        # Only cache for low-temperature, factual queries
        if self.should_cache(query):
            key = self.generate_key(query, context)

            cached = await self.cache.get(key)
            if cached:
                return cached

            response = await self.generate_response(query, context)

            # Cache for short time (facts might change)
            await self.cache.set(key, response, ttl=600)  # 10 minutes

            return response
        else:
            # Don't cache creative/personal responses
            return await self.generate_response(query, context)

    def should_cache(self, query: str) -> bool:
        """Determine if response should be cached."""

        # Cache factual queries
        factual_indicators = ["when", "where", "what time", "how much", "address"]

        # Don't cache personal/creative queries
        personal_indicators = ["recommend", "suggest", "opinion", "feel", "think"]

        query_lower = query.lower()

        has_factual = any(ind in query_lower for ind in factual_indicators)
        has_personal = any(ind in query_lower for ind in personal_indicators)

        return has_factual and not has_personal

# Entity cache with proper invalidation:
class EntityCache:
    def __init__(self):
        self.cache = CacheTierManager()
        self.ttl = 86400  # 24 hours for entity data

    async def get_or_enrich(self, entity_name: str, entity_type: str) -> Dict:
        """Get entity data from cache or enrich."""

        key = self.cache.generate_entity_key(entity_name, entity_type)

        cached = await self.cache.get(key)
        if cached:
            return cached

        # Enrich entity
        enriched = await self.enrich_entity(entity_name, entity_type)

        # Cache with appropriate TTL
        await self.cache.set(key, enriched, ttl=self.ttl)

        return enriched
```

**Why Specialized Caches**:

- Optimized for data type
- TTL-based freshness for search (avoiding complex invalidation)
- Custom TTL strategies per cache type
- Batch operation support
- Type-specific optimization

### 5. Cache Warming & Preloading

**Directive**: Implement proactive cache warming for predictable access patterns with distributed coordination.

```python
# Cache warming with distributed coordination:
class CacheWarmer:
    def __init__(self):
        self.cache = CacheTierManager()
        self.scheduler = AsyncScheduler()
        self.redis_cache = Redis(host=settings.REDIS_HOST)
        self.warming_lock_prefix = "cache:warming:lock:"

    async def acquire_warming_lock(self, task_name: str, ttl: int = 300) -> bool:
        """Acquire distributed lock for warming task."""

        lock_key = f"{self.warming_lock_prefix}{task_name}"
        # Use SET NX (set if not exists) with TTL for distributed locking
        result = await self.redis_cache.set(
            lock_key,
            "1",
            nx=True,  # Only set if doesn't exist
            ex=ttl    # Expire after TTL seconds
        )
        return result is not None

    async def warm_on_startup(self):
        """Warm critical caches on system startup with distributed coordination."""

        # Try to acquire lock to prevent duplicate warming
        if not await self.acquire_warming_lock("startup_warming"):
            logger.info("Another instance is warming cache, skipping...")
            return

        logger.info("Starting cache warming...")

        # Warm popular venues
        venues = await self.get_popular_venues(limit=50)
        for venue in venues:
            key = f"entities:venue:{venue['name']}"
            await self.cache.set(key, venue, ttl=86400)

        # Warm recent contexts
        recent_contexts = await self.get_recent_contexts(hours=24)
        for context in recent_contexts:
            key = f"contexts:{context['id']}"
            await self.cache.set(key, context, ttl=3600)

        # Pre-generate embeddings for common queries
        common_queries = [
            "events this weekend",
            "concerts in Amsterdam",
            "free events",
            "jazz music",
            "electronic music"
        ]

        embeddings = await self.generate_embeddings(common_queries)
        for query, embedding in zip(common_queries, embeddings):
            key = self.embedding_key(query)
            await self.cache.set(key, embedding, ttl=86400)

        logger.info(f"Cache warming complete. Warmed {len(venues) + len(recent_contexts)} items")

    async def predictive_warming(self, user_behavior: Dict):
        """Warm cache based on predicted user needs."""

        # Time-based warming (e.g., Friday afternoon)
        if datetime.now().weekday() == 4 and datetime.now().hour >= 15:
            # Pre-cache weekend events
            weekend_events = await self.get_weekend_events()
            for event in weekend_events:
                key = f"contexts:{event['id']}"
                await self.cache.set(key, event, ttl=7200)

        # Location-based warming
        if user_behavior.get("city"):
            city_events = await self.get_city_events(user_behavior["city"])
            for event in city_events[:20]:
                key = f"search:city:{user_behavior['city']}:{event['id']}"
                await self.cache.set(key, event, ttl=3600)

    def schedule_periodic_warming(self):
        """Schedule regular cache warming tasks with distributed coordination."""

        # Warm popular items every hour (with lock)
        self.scheduler.schedule(
            self.warm_popular_items_with_lock,
            interval_seconds=3600
        )

        # Warm weekend events on Friday (with lock)
        self.scheduler.schedule_cron(
            self.warm_weekend_events_with_lock,
            cron="0 14 * * 5"  # Friday 2 PM
        )

    async def warm_popular_items_with_lock(self):
        """Warm popular items with distributed lock."""

        if await self.acquire_warming_lock("popular_items", ttl=600):
            await self.warm_popular_items()
```

**Why Cache Warming with Coordination**:

- Reduces cold start latency
- Prevents duplicate warming in distributed environment
- Improves user experience
- Predictable performance
- Proactive optimization

### 6. Cache Monitoring & Analytics (Distributed)

**Directive**: Implement comprehensive cache monitoring and optimization using centralized metrics storage.

```python
# Distributed cache monitoring:
class DistributedCacheStatistics:
    def __init__(self, redis_client: Redis):
        self.redis = redis_client
        self.metrics_prefix = "cache:metrics:"
        self.window_size = 3600  # 1 hour rolling window

    async def record_hit(self, cache_tier: str, latency_ms: float):
        """Record cache hit in distributed store."""

        current_time = int(time.time())
        window_key = current_time // self.window_size

        # Use Redis HINCRBY for atomic counter increment
        metrics_key = f"{self.metrics_prefix}{window_key}:{cache_tier}"

        pipeline = self.redis.pipeline()
        pipeline.hincrby(metrics_key, "hits", 1)
        pipeline.hincrbyfloat(metrics_key, "latency_sum", latency_ms)
        pipeline.expire(metrics_key, self.window_size * 2)  # Keep 2 windows
        await pipeline.execute()

    async def record_miss(self, latency_ms: float):
        """Record cache miss in distributed store."""

        current_time = int(time.time())
        window_key = current_time // self.window_size

        metrics_key = f"{self.metrics_prefix}{window_key}:overall"

        pipeline = self.redis.pipeline()
        pipeline.hincrby(metrics_key, "misses", 1)
        pipeline.hincrbyfloat(metrics_key, "latency_sum", latency_ms)
        pipeline.expire(metrics_key, self.window_size * 2)
        await pipeline.execute()

    async def get_metrics(self) -> Dict:
        """Calculate cache metrics from distributed store."""

        current_time = int(time.time())
        window_key = current_time // self.window_size

        metrics = {}

        # Scan for all metrics keys in current window
        cursor = 0
        pattern = f"{self.metrics_prefix}{window_key}:*"

        while True:
            cursor, keys = await self.redis.scan(
                cursor,
                match=pattern,
                count=100
            )

            for key in keys:
                # Extract tier name from key
                tier = key.split(":")[-1]

                # Get metrics for this tier
                stats = await self.redis.hgetall(key)

                if stats:
                    hits = int(stats.get(b"hits", 0))
                    misses = int(stats.get(b"misses", 0))
                    latency_sum = float(stats.get(b"latency_sum", 0))
                    total_requests = hits + misses

                    if total_requests > 0:
                        metrics[tier] = {
                            "hit_rate": hits / total_requests,
                            "miss_rate": misses / total_requests,
                            "avg_latency_ms": latency_sum / total_requests,
                            "total_requests": total_requests
                        }

            if cursor == 0:
                break

        return metrics

class CacheMonitor:
    def __init__(self):
        self.redis = Redis(host=settings.REDIS_HOST)
        self.stats = DistributedCacheStatistics(self.redis)

        # Optional: Export to Prometheus
        self.prometheus_enabled = settings.PROMETHEUS_ENABLED
        if self.prometheus_enabled:
            self.setup_prometheus_metrics()

    def setup_prometheus_metrics(self):
        """Setup Prometheus metrics for cache monitoring."""

        from prometheus_client import Counter, Histogram, Gauge

        self.cache_hits = Counter(
            'cache_hits_total',
            'Total cache hits',
            ['tier']
        )

        self.cache_misses = Counter(
            'cache_misses_total',
            'Total cache misses',
            ['tier']
        )

        self.cache_latency = Histogram(
            'cache_latency_seconds',
            'Cache operation latency',
            ['tier', 'operation']
        )

        self.cache_hit_rate = Gauge(
            'cache_hit_rate',
            'Cache hit rate',
            ['tier']
        )

    async def export_to_prometheus(self):
        """Export metrics to Prometheus."""

        if not self.prometheus_enabled:
            return

        metrics = await self.stats.get_metrics()

        for tier, data in metrics.items():
            self.cache_hit_rate.labels(tier=tier).set(data["hit_rate"])

    async def optimize_cache_sizes(self):
        """Dynamically adjust cache strategies based on distributed metrics."""

        metrics = await self.stats.get_metrics()

        # Log performance insights
        for tier, data in metrics.items():
            if data["hit_rate"] < 0.3:
                logger.warning(
                    f"Low hit rate for {tier}: {data['hit_rate']:.2%}. "
                    f"Consider cache warming or TTL adjustment."
                )

            if data["avg_latency_ms"] > 100 and tier in ["L1", "L2"]:
                logger.warning(
                    f"High latency for {tier}: {data['avg_latency_ms']:.2f}ms"
                )

        # Alert on poor overall performance
        if "overall" in metrics:
            overall_hit_rate = 1 - metrics["overall"]["miss_rate"]
            if overall_hit_rate < 0.5:
                logger.warning(f"Low overall cache hit rate: {overall_hit_rate:.2%}")
```

**Why Distributed Monitoring**:

- Centralized metrics across all instances
- Redis-based metrics for distribution
- Optional Prometheus integration
- Identifies optimization opportunities
- Provides operational insights
- Production-ready monitoring

## Repository Structure for Phase 6

```
de_onderbuik_v3/
│
├── storage/
│   └── cache/                  # [EXTEND]
│       ├── tier_manager.py     # [CREATE] Multi-tier cache
│       ├── key_generator.py    # [CREATE] Key strategies with SHA256
│       ├── invalidator.py      # [CREATE] SCAN-based invalidation
│       ├── specialized/        # [CREATE] Type-specific caches
│       │   ├── __init__.py
│       │   ├── embedding_cache.py
│       │   ├── search_cache.py    # TTL-based freshness
│       │   ├── response_cache.py
│       │   └── entity_cache.py
│       ├── warming/            # [CREATE] Distributed cache warming
│       │   ├── __init__.py
│       │   ├── warmer.py
│       │   ├── lock_manager.py # Distributed locking
│       │   └── scheduler.py
│       └── monitoring/         # [CREATE] Distributed analytics
│           ├── __init__.py
│           ├── monitor.py
│           ├── metrics_store.py # Redis-based metrics
│           └── prometheus_exporter.py
│
├── tests/
│   ├── unit/                  # [EXTEND]
│   │   └── cache/
│   │       ├── test_tier_manager.py
│   │       ├── test_invalidation.py
│   │       ├── test_scan_safety.py # Test SCAN usage
│   │       └── test_warming.py
│   └── integration/           # [EXTEND]
│       └── test_cache_flow.py
│
└── scripts/                   # [EXTEND]
    ├── warm_cache.py         # [CREATE] Manual warming
    └── cache_stats.py        # [CREATE] Cache analytics
```

### File Creation Priority

1. **First Priority (Core Caching)**:

   - `storage/cache/tier_manager.py` - Multi-tier logic
   - `storage/cache/key_generator.py` - SHA256-based key generation
   - `storage/cache/specialized/embedding_cache.py` - Embedding cache
   - `storage/cache/specialized/search_cache.py` - TTL-based search cache

2. **Second Priority (Production Safety)**:

   - `storage/cache/invalidator.py` - SCAN-based invalidation
   - `storage/cache/warming/warmer.py` - Distributed cache warming
   - `storage/cache/warming/lock_manager.py` - Distributed locking
   - `storage/cache/monitoring/metrics_store.py` - Redis metrics

3. **Third Priority (Optimization)**:
   - `storage/cache/monitoring/prometheus_exporter.py` - Metrics export
   - `scripts/warm_cache.py` - Manual warming
   - `tests/unit/cache/test_scan_safety.py` - SCAN safety tests

## Implementation Checklist

1. **Cache Infrastructure**

   - [ ] Set up Redis connection pool with proper configuration
   - [ ] Configure memory cache (instance-local)
   - [ ] Create Firestore cache collection
   - [ ] Implement tier management with distributed stats

2. **Production-Safe Operations**

   - [ ] Implement SCAN-based pattern matching (NEVER use KEYS)
   - [ ] SHA256-based key generation
   - [ ] Distributed dependency tracking in Redis
   - [ ] Distributed metrics collection

3. **Specialized Caches**

   - [ ] Embedding cache with batching
   - [ ] Search result cache with TTL-based freshness
   - [ ] Response cache for factual queries
   - [ ] Entity cache with proper invalidation

4. **Distributed Coordination**
   - [ ] Distributed lock manager for warming
   - [ ] Redis-based metrics storage
   - [ ] Cache warming with deduplication
   - [ ] Prometheus metrics export (optional)

## Testing Requirements

```python
# Test scenarios:
- SCAN usage verified (KEYS command must fail tests)
- Cache hit rate > 60% after warming
- L1 latency < 1ms
- L2 latency < 10ms
- L3 latency < 100ms
- Invalidation works across instances
- TTL adjusts based on access
- Warming completes < 30s
- Distributed locks prevent duplicate warming
- Metrics accurate across multiple instances
```

## Common Pitfalls to Avoid

1. **NEVER use Redis KEYS in production** - Always use SCAN for pattern matching
2. **Don't store instance state** - Use Redis for all shared state
3. **Don't skip distributed coordination** - Prevent duplicate operations
4. **Don't use MD5 for hashing** - SHA256 provides better collision resistance
5. **Don't over-invalidate search cache** - Use TTL-based freshness instead
6. **Don't ignore monitoring** - Can't optimize what you don't measure
7. **Don't hardcode metrics** - Use centralized storage for distributed environments

## Success Criteria

- ✅ Overall cache hit rate > 60%
- ✅ API calls reduced by 70%
- ✅ Response time improved by 50%
- ✅ No Redis KEYS usage (SCAN only)
- ✅ Distributed-safe operations
- ✅ Cache warming with deduplication
- ✅ Invalidation maintains consistency
- ✅ Memory usage stays under limits
- ✅ Monitoring works across instances
- ✅ Production-ready and horizontally scalable

## Next Phase Dependencies

Phase 7 will require:

- Working distributed cache infrastructure
- SCAN-based operations verified
- Cache warming operational with locks
- Distributed monitoring in place
- Performance baselines established

Ensure cache system is production-safe and horizontally scalable before proceeding to Phase 7.
