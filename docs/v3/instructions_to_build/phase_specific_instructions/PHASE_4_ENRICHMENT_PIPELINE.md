# Phase 4: Enrichment Pipeline — Code Directives

## Objective

Build the background enrichment system that progressively enhances contexts with additional information from external sources, while managing API costs and rate limits.

## Critical Decisions & Rationale

### 1. Background Worker Architecture

**Directive**: Use a pull-based worker model with Cloud Tasks for reliability. Rate limiting should be handled within service clients, not at the job level.

```python
# Worker architecture:
class EnrichmentWorker:
    def __init__(self):
        self.task_client = CloudTasksClient()
        self.enrichment_graph = EnrichmentGraph()
        self.running = False

    async def start(self):
        """Main worker loop - pulls and processes jobs."""
        self.running = True

        while self.running:
            try:
                # Pull next job from queue
                job = await self.task_client.pull_task(
                    queue="enrichment-queue",
                    lease_duration_seconds=300  # 5 min lease
                )

                if not job:
                    await asyncio.sleep(5)  # No jobs, wait
                    continue

                # Process enrichment
                await self.process_job(job)

                # Acknowledge completion
                await self.task_client.ack_task(job.id)

            except Exception as e:
                logger.error(f"Worker error: {e}")
                await asyncio.sleep(10)  # Error backoff

    async def process_job(self, job: EnrichmentJob):
        """Execute enrichment graph for a job.

        Note: Rate limiting is handled within individual service clients
        (TavilyEnricher, LLM clients) to allow for service-specific
        backoff strategies and retry logic.
        """

        try:
            # Execute enrichment - service clients handle their own rate limits
            result = await self.enrichment_graph.process(
                context_id=job.context_id,
                metadata=job.metadata
            )

            # Update metrics
            await self.metrics.record_enrichment(result)

        except RateLimitException as e:
            # Service client hit rate limit - requeue with exponential backoff
            delay = min(300, 60 * (2 ** job.retry_count))
            await self.task_client.requeue(job, delay_seconds=delay)
            logger.warning(f"Rate limited, requeueing job {job.id} with {delay}s delay")
```

**Why Pull-Based Model**:

- Workers control their load
- Automatic retries with Cloud Tasks
- No lost jobs on worker failure
- Easy to scale horizontally

**Alternatives Considered**:

- Push-based: Risk of overwhelming workers
- Pub/Sub: More complex for job tracking
- Celery: Additional infrastructure overhead

**Recommendation**: Use Cloud Tasks for production, in-memory queue for development.

### 2. Entity Recognition & Extraction

**Directive**: Extract entities from context for targeted enrichment using robust validation methods instead of LLM confidence scores.

```python
# Entity extraction strategy:
class EntityExtractor:
    def __init__(self):
        # Use smaller model for entity recognition
        self.model = "gpt-3.5-turbo"
        self.categories = ["venue", "artist", "organizer", "sponsor"]
        self.entity_validator = EntityValidator()

    async def extract_entities(self, context: str) -> Dict[str, List[Entity]]:
        """Extract entities that need enrichment with robust validation."""

        prompt = f"""
        Extract entities from this event context that would benefit from additional information.

        Categories: {', '.join(self.categories)}

        For each entity provide:
        - name: exact name as mentioned
        - category: one of the categories above
        - context: surrounding text (20 words)
        - mentions: list of all occurrences in the text

        Context: {context}
        """

        response = await self.llm.complete(
            prompt,
            response_format={"type": "json_object"},
            temperature=0.1
        )

        entities = json.loads(response)

        # Validate entities using robust methods
        validated = {}
        for category in self.categories:
            validated[category] = []
            for entity in entities.get(category, []):
                if await self.validate_entity(entity, context):
                    validated[category].append(entity)

        return validated

    async def validate_entity(self, entity: Entity, original_context: str) -> bool:
        """Validate entity using pattern matching and data source checks."""

        # Check entity actually exists in context (case-insensitive)
        if entity["name"].lower() not in original_context.lower():
            return False

        # Category-specific validation
        if entity["category"] == "venue":
            # Venues often have location indicators
            venue_patterns = ["theater", "hall", "club", "arena", "center", "centre",
                            "café", "cafe", "bar", "venue", "space", "gallery"]
            if not any(p in entity["name"].lower() or p in entity["context"].lower()
                      for p in venue_patterns):
                # Check against known venue database if available
                if not await self.entity_validator.is_known_venue(entity["name"]):
                    return False

        elif entity["category"] == "artist":
            # Artists should have performance context
            performance_indicators = ["perform", "play", "show", "concert", "dj",
                                     "band", "artist", "musician", "singer"]
            if not any(ind in entity["context"].lower() for ind in performance_indicators):
                return False

        elif entity["category"] == "organizer":
            # Organizers should have organizing context
            org_indicators = ["presents", "organiz", "host", "produc", "promot"]
            if not any(ind in entity["context"].lower() for ind in org_indicators):
                return False

        # Check minimum name length and basic validity
        if len(entity["name"].strip()) < 2 or entity["name"].isdigit():
            return False

        return True

    def prioritize_entities(self, entities: Dict[str, List[Entity]]) -> List[Entity]:
        """Determine enrichment order based on importance and frequency."""
        priorities = {
            "venue": 1,     # Most important
            "artist": 2,    # Second priority
            "organizer": 3,
            "sponsor": 4
        }

        # Flatten and sort by priority and mention frequency
        all_entities = []
        for category, items in entities.items():
            for item in items:
                item["priority"] = priorities[category]
                # Boost priority for frequently mentioned entities
                item["score"] = priorities[category] - (0.1 * len(item.get("mentions", [1])))
                all_entities.append(item)

        return sorted(all_entities, key=lambda x: x["score"])

class EntityValidator:
    """Validates entities against known data sources and patterns."""

    def __init__(self):
        self.venue_cache = set()  # Load from database/API
        self.artist_cache = set()  # Load from music databases

    async def is_known_venue(self, name: str) -> bool:
        """Check if venue exists in known databases."""
        # Check local cache first
        if name.lower() in self.venue_cache:
            return True

        # Could query external APIs like Google Places, Foursquare, etc.
        # For now, return False if not in cache
        return False
```

**Why Entity-Based Enrichment**:

- Targeted API calls reduce costs
- Higher quality results
- Cacheable entity information
- Progressive enhancement

### 3. Tavily Search Integration

**Directive**: Use Tavily for structured web search with cost optimization and built-in rate limiting.

```python
# Tavily integration with rate limiting:
class TavilyEnricher:
    def __init__(self):
        self.client = TavilyClient(api_key=settings.TAVILY_API_KEY)
        self.cache = EntityCache()
        self.rate_limiter = RateLimiter()
        self.retry_count = 0
        self.max_retries = 3

    async def enrich_entity(self, entity: Entity) -> Optional[str]:
        """Search for additional information about entity with rate limiting."""

        # Check cache first
        cached = await self.cache.get(entity["name"], entity["category"])
        if cached and cached.age_days < 7:
            return cached.enrichment

        # Build search query
        query = self.build_query(entity)

        # Rate limiting with exponential backoff
        for attempt in range(self.max_retries):
            try:
                # Check rate limit before making request
                if not await self.rate_limiter.acquire("tavily"):
                    # Calculate backoff delay
                    delay = min(300, 30 * (2 ** attempt))
                    logger.info(f"Tavily rate limit reached, waiting {delay}s")
                    await asyncio.sleep(delay)
                    continue

                # Tavily search with specific parameters
                results = await self.client.search(
                    query=query,
                    search_depth="advanced",  # Better results
                    max_results=5,            # Limit for cost
                    include_domains=[         # Trusted sources
                        "wikipedia.org",
                        "last.fm",
                        "residentadvisor.net",  # Correct domain
                        "spotify.com",
                        "musicbrainz.org"
                    ],
                    exclude_domains=[         # Avoid noise
                        "facebook.com",
                        "instagram.com",
                        "twitter.com"
                    ]
                )

                # Record successful API call
                await self.rate_limiter.record_usage("tavily")

                # Synthesize findings
                enrichment = await self.synthesize_results(
                    entity=entity,
                    search_results=results
                )

                # Cache result
                await self.cache.store(
                    entity["name"],
                    entity["category"],
                    enrichment
                )

                return enrichment

            except RateLimitError as e:
                # API returned rate limit error
                if attempt < self.max_retries - 1:
                    delay = e.retry_after if hasattr(e, 'retry_after') else 60 * (2 ** attempt)
                    logger.warning(f"Tavily rate limit error, retry {attempt + 1}/{self.max_retries} after {delay}s")
                    await asyncio.sleep(delay)
                else:
                    # Max retries reached, propagate to worker for requeue
                    raise RateLimitException(f"Tavily rate limit after {self.max_retries} attempts")

            except Exception as e:
                logger.error(f"Tavily search error: {e}")
                if attempt < self.max_retries - 1:
                    await asyncio.sleep(10 * (attempt + 1))
                else:
                    return None

        return None

    def build_query(self, entity: Entity) -> str:
        """Create optimal search query."""

        if entity["category"] == "venue":
            return f'{entity["name"]} venue location capacity history Amsterdam'
        elif entity["category"] == "artist":
            return f'{entity["name"]} musician artist genre albums spotify discography'
        elif entity["category"] == "organizer":
            return f'{entity["name"]} events organizer promoter company'
        else:
            return entity["name"]
```

**Why Tavily**:

- Structured API responses
- Domain filtering capability
- Cost-effective for research
- Good rate limits

### 4. LLM Synthesis of Findings

**Directive**: Use LLM to synthesize search results into natural context additions with semantic validation.

```python
# Synthesis approach with semantic validation:
class EnrichmentSynthesizer:
    def __init__(self):
        # Model configuration handled in ai/config/models.py
        # Uses 'synthesis' and 'embeddings' task types
        self.quality_validator = QualityValidator()

    async def synthesize_findings(self,
                                   original_context: str,
                                   entity: Entity,
                                   search_results: List[dict]) -> str:
        """Convert search results into contextual additions."""

        # Prepare search findings
        findings = "\n".join([
            f"- {r['title']}: {r['snippet']}"
            for r in search_results[:3]  # Top 3 results
        ])

        prompt = f"""
        Add relevant information about {entity['name']} to this context.

        Original context:
        {original_context}

        Search findings about {entity['name']}:
        {findings}

        Instructions:
        - Add 2-3 sentences of relevant background
        - Maintain the narrative style
        - Only include factual, useful information
        - Don't repeat what's already mentioned
        - Focus on: history, capacity, style, notable facts

        Return ONLY the additional sentences to append.
        """

        addition = await self.llm.complete(
            prompt,
            temperature=0.3,  # Factual synthesis
            max_tokens=200
        )

        # Validate quality using semantic checks
        if await self.validate_addition_semantic(addition, original_context):
            return f"\n\n{addition}"
        else:
            return ""

    async def validate_addition_semantic(self, addition: str, original: str) -> bool:
        """Ensure addition is valuable using semantic analysis."""

        # Check basic length constraints
        if len(addition) < 50 or len(addition) > 500:
            return False

        # Semantic similarity check for redundancy
        similarity = await self.calculate_semantic_similarity(addition, original)
        if similarity > 0.85:  # Too similar to existing content
            logger.info(f"Addition too similar to original (similarity: {similarity})")
            return False

        # Use a quality validation LLM call (low-cost model)
        quality_check = await self.quality_validator.assess_enrichment(
            original_context=original,
            addition=addition
        )

        return quality_check.is_valuable

    async def calculate_semantic_similarity(self, text1: str, text2: str) -> float:
        """Calculate cosine similarity between text embeddings."""

        # Get embeddings for both texts
        embeddings = await self.llm.embed_batch(
            [text1, text2],
            model=self.embedding_model
        )

        # Calculate cosine similarity
        import numpy as np
        vec1, vec2 = embeddings[0], embeddings[1]
        similarity = np.dot(vec1, vec2) / (np.linalg.norm(vec1) * np.linalg.norm(vec2))

        return float(similarity)

class QualityValidator:
    """Validates enrichment quality using a low-cost LLM check."""

    def __init__(self):
        self.model = "gpt-3.5-turbo"  # Low-cost validation model

    async def assess_enrichment(self, original_context: str, addition: str) -> ValidationResult:
        """Assess if an enrichment adds value."""

        prompt = f"""
        Assess if this addition provides valuable new information to the context.

        Original context (first 200 chars): {original_context[:200]}...

        Proposed addition: {addition}

        Return JSON with:
        - is_valuable: true if addition provides new, relevant information
        - is_redundant: true if information already exists in context
        - is_relevant: true if addition relates to the event/entity
        - confidence: 0-1 score
        """

        response = await self.llm.complete(
            prompt,
            response_format={"type": "json_object"},
            temperature=0.1,
            max_tokens=100
        )

        result = json.loads(response)

        return ValidationResult(
            is_valuable=result["is_valuable"] and result["is_relevant"] and not result["is_redundant"],
            confidence=result["confidence"]
        )
```

**Why LLM Synthesis**:

- Maintains narrative style
- Filters irrelevant information
- Natural integration with existing context
- Quality control through validation

### 5. Progressive Enhancement Strategy

**Directive**: Enhance contexts incrementally with optimistic locking to prevent race conditions in concurrent environments.

```python
# Progressive enhancement with concurrency control:
class ProgressiveEnhancer:
    def __init__(self):
        self.max_enrichment_rounds = 3
        self.min_time_between_rounds = 3600  # 1 hour
        self.max_retry_attempts = 3

    async def enhance_context(self, context_id: str) -> EnhancementResult:
        """Progressively enrich a context with optimistic locking."""

        for attempt in range(self.max_retry_attempts):
            try:
                # Load current context with version info
                context_doc = await self.storage.get_context_with_version(context_id)
                metadata = await self.storage.get_metadata(context_id)

                # Store the version we're working with
                working_version = context_doc.version
                working_updated_at = context_doc.updated_at

                # Check enrichment history
                if metadata["enrichment_count"] >= self.max_enrichment_rounds:
                    return EnhancementResult(skipped=True, reason="max_rounds")

                last_enriched = metadata.get("last_enriched")
                if last_enriched:
                    time_since = (datetime.now() - last_enriched).seconds
                    if time_since < self.min_time_between_rounds:
                        return EnhancementResult(skipped=True, reason="too_recent")

                # Extract entities not yet enriched
                entities = await self.extract_new_entities(
                    context_doc.content,
                    metadata.get("enriched_entities", [])
                )

                if not entities:
                    return EnhancementResult(skipped=True, reason="no_new_entities")

                # Enrich top entities
                enrichments = []
                enriched_entities = []

                for entity in entities[:3]:  # Limit per round
                    enrichment = await self.enrich_entity(entity)
                    if enrichment:
                        enrichments.append(enrichment)
                        enriched_entities.append(entity["name"])

                if not enrichments:
                    return EnhancementResult(skipped=True, reason="no_enrichments")

                # Append to context
                enhanced_context = context_doc.content + "\n\n" + "\n\n".join(enrichments)

                # Atomic update with version check
                update_success = await self.update_context_atomic(
                    context_id=context_id,
                    new_content=enhanced_context,
                    enriched_entities=enriched_entities,
                    round=metadata["enrichment_count"] + 1,
                    expected_version=working_version,
                    expected_updated_at=working_updated_at
                )

                if update_success:
                    return EnhancementResult(
                        success=True,
                        entities_enriched=len(enriched_entities),
                        new_length=len(enhanced_context),
                        round=metadata["enrichment_count"] + 1
                    )
                else:
                    # Version mismatch - another worker updated the context
                    logger.info(f"Version mismatch for context {context_id}, retrying (attempt {attempt + 1})")
                    await asyncio.sleep(1 * (attempt + 1))  # Brief backoff
                    continue

            except ConcurrentModificationError as e:
                logger.warning(f"Concurrent modification detected: {e}")
                if attempt < self.max_retry_attempts - 1:
                    await asyncio.sleep(2 * (attempt + 1))
                    continue
                else:
                    # Max retries reached, job will be requeued
                    raise

        # Failed after all retries
        return EnhancementResult(skipped=True, reason="concurrent_modification")

    async def update_context_atomic(self,
                                   context_id: str,
                                   new_content: str,
                                   enriched_entities: List[str],
                                   round: int,
                                   expected_version: int,
                                   expected_updated_at: datetime) -> bool:
        """Atomically update context with optimistic locking.

        Returns True if update succeeded, False if version mismatch.
        """

        # Use Firestore transaction or conditional update
        transaction = self.firestore.transaction()

        @firestore.transactional
        def update_in_transaction(transaction):
            # Get current document
            doc_ref = self.firestore.collection("contexts").document(context_id)
            doc = doc_ref.get(transaction=transaction)

            if not doc.exists:
                raise ValueError(f"Context {context_id} not found")

            current_data = doc.to_dict()

            # Check version hasn't changed
            if (current_data.get("version") != expected_version or
                current_data.get("updated_at") != expected_updated_at):
                # Another worker has modified the document
                return False

            # Perform update with new version
            update_data = {
                "content": new_content,
                "enriched_entities": firestore.ArrayUnion(enriched_entities),
                "enrichment_count": round,
                "last_enriched": datetime.now(),
                "version": expected_version + 1,  # Increment version
                "updated_at": datetime.now()
            }

            transaction.update(doc_ref, update_data)
            return True

        return await update_in_transaction(transaction)
```

**Why Progressive Enhancement**:

- Spreads API costs over time
- Allows for priority-based enrichment
- Maintains context freshness
- Enables A/B testing of enrichments

### 6. Cost Management & Throttling

**Directive**: Implement strict cost controls and rate limiting.

```python
# Cost management:
class CostManager:
    def __init__(self):
        self.daily_budget = 10.0  # $10/day
        self.hourly_budget = 1.0  # $1/hour
        self.costs = {
            "tavily_search": 0.001,  # $0.001 per search
            "llm_synthesis": 0.0005,  # Approximate
            "embedding_update": 0.0001
        }

    async def can_proceed(self, operation: str) -> bool:
        """Check if operation is within budget."""

        # Get current spend
        daily_spend = await self.get_spend("daily")
        hourly_spend = await self.get_spend("hourly")

        # Check limits
        operation_cost = self.costs.get(operation, 0.001)

        if daily_spend + operation_cost > self.daily_budget:
            logger.warning("Daily budget exceeded")
            return False

        if hourly_spend + operation_cost > self.hourly_budget:
            logger.warning("Hourly budget exceeded")
            return False

        return True

    async def record_cost(self, operation: str, actual_cost: float = None):
        """Track spending."""

        cost = actual_cost or self.costs.get(operation, 0.001)

        await self.redis.hincrby(
            f"costs:daily:{datetime.now().date()}",
            operation,
            int(cost * 10000)  # Store as cents * 100
        )

        await self.redis.hincrby(
            f"costs:hourly:{datetime.now().hour}",
            operation,
            int(cost * 10000)
        )

# Rate limiting:
class RateLimiter:
    def __init__(self):
        self.limits = {
            "tavily": {"per_minute": 60, "per_hour": 1000},
            "openrouter": {"per_minute": 100, "per_hour": 5000}
        }

    async def acquire(self, service: str, cost: int = 1) -> bool:
        """Try to acquire rate limit tokens."""

        # Check minute limit
        minute_key = f"rate:{service}:minute:{datetime.now().minute}"
        minute_count = await self.redis.incr(minute_key)
        await self.redis.expire(minute_key, 60)

        if minute_count > self.limits[service]["per_minute"]:
            return False

        # Check hour limit
        hour_key = f"rate:{service}:hour:{datetime.now().hour}"
        hour_count = await self.redis.incr(hour_key)
        await self.redis.expire(hour_key, 3600)

        if hour_count > self.limits[service]["per_hour"]:
            return False

        return True
```

**Why Strict Cost Control**:

- Prevents runaway spending
- Enables budget allocation
- Provides usage insights
- Allows for graceful degradation

### 7. Caching Strategy

**Directive**: Implement multi-level caching for entity enrichment data with EntityCache as the unified caching system.

```python
# Unified caching architecture for entity enrichments:
class EntityCache:
    """Multi-level cache for entity enrichments, keyed by entity name and category."""

    def __init__(self):
        self.memory_cache = {}  # L1: In-memory
        self.redis = Redis()    # L2: Redis
        self.firestore = Firestore()  # L3: Persistent
        self.cache_stats = CacheStatistics()

    async def get(self, entity_name: str, entity_category: str) -> Optional[CachedEnrichment]:
        """Multi-level cache lookup for entity enrichment."""

        # Generate cache key
        entity_key = self._generate_key(entity_name, entity_category)

        # L1: Memory cache (instant)
        if entity_key in self.memory_cache:
            item = self.memory_cache[entity_key]
            if item.is_fresh():
                await self.cache_stats.record_hit("memory")
                return item

        # L2: Redis cache (fast)
        redis_data = await self.redis.get(f"entity:enrichment:{entity_key}")
        if redis_data:
            item = CachedEnrichment.from_json(redis_data)
            if item.is_fresh():
                # Promote to L1
                self.memory_cache[entity_key] = item
                await self.cache_stats.record_hit("redis")
                return item

        # L3: Firestore (persistent)
        doc = await self.firestore.get(f"entity_cache/{entity_key}")
        if doc and doc.exists:
            item = CachedEnrichment.from_dict(doc.to_dict())
            if item.is_fresh():
                # Promote to L1 and L2
                await self.promote_to_cache(entity_key, item)
                await self.cache_stats.record_hit("firestore")
                return item

        await self.cache_stats.record_miss()
        return None

    async def store(self, entity_name: str, entity_category: str, enrichment: str):
        """Store enrichment in all cache levels."""

        entity_key = self._generate_key(entity_name, entity_category)

        item = CachedEnrichment(
            key=entity_key,
            entity_name=entity_name,
            entity_category=entity_category,
            enrichment=enrichment,
            created_at=datetime.now(),
            ttl_days=7,  # Refresh weekly
            age_days=0
        )

        # Store in all levels
        self.memory_cache[entity_key] = item

        await self.redis.setex(
            f"entity:enrichment:{entity_key}",
            86400 * 7,  # 7 day TTL
            item.to_json()
        )

        await self.firestore.set(
            f"entity_cache/{entity_key}",
            item.to_dict()
        )

        await self.cache_stats.record_store()

    async def promote_to_cache(self, entity_key: str, item: CachedEnrichment):
        """Promote item to higher cache levels."""

        # Promote to memory (L1)
        self.memory_cache[entity_key] = item

        # Promote to Redis (L2)
        remaining_ttl = (7 - item.age_days) * 86400
        if remaining_ttl > 0:
            await self.redis.setex(
                f"entity:enrichment:{entity_key}",
                remaining_ttl,
                item.to_json()
            )

    def _generate_key(self, entity_name: str, entity_category: str) -> str:
        """Generate consistent cache key for entity."""

        # Normalize name and category
        normalized_name = entity_name.lower().strip().replace(" ", "_")
        normalized_category = entity_category.lower()

        # Create deterministic key
        return f"{normalized_category}:{normalized_name}"

class CachedEnrichment:
    """Represents a cached entity enrichment."""

    def __init__(self, key: str, entity_name: str, entity_category: str,
                 enrichment: str, created_at: datetime, ttl_days: int = 7, age_days: int = 0):
        self.key = key
        self.entity_name = entity_name
        self.entity_category = entity_category
        self.enrichment = enrichment
        self.created_at = created_at
        self.ttl_days = ttl_days
        self.age_days = age_days or (datetime.now() - created_at).days

    def is_fresh(self) -> bool:
        """Check if cache is still valid."""
        self.age_days = (datetime.now() - self.created_at).days
        return self.age_days < self.ttl_days

    def to_json(self) -> str:
        """Serialize for Redis storage."""
        return json.dumps({
            "key": self.key,
            "entity_name": self.entity_name,
            "entity_category": self.entity_category,
            "enrichment": self.enrichment,
            "created_at": self.created_at.isoformat(),
            "ttl_days": self.ttl_days
        })

    @classmethod
    def from_json(cls, data: str) -> 'CachedEnrichment':
        """Deserialize from Redis."""
        obj = json.loads(data)
        return cls(
            key=obj["key"],
            entity_name=obj["entity_name"],
            entity_category=obj["entity_category"],
            enrichment=obj["enrichment"],
            created_at=datetime.fromisoformat(obj["created_at"]),
            ttl_days=obj["ttl_days"]
        )

    def to_dict(self) -> dict:
        """Convert to dict for Firestore."""
        return {
            "key": self.key,
            "entity_name": self.entity_name,
            "entity_category": self.entity_category,
            "enrichment": self.enrichment,
            "created_at": self.created_at,
            "ttl_days": self.ttl_days,
            "updated_at": datetime.now()
        }

    @classmethod
    def from_dict(cls, data: dict) -> 'CachedEnrichment':
        """Create from Firestore document."""
        return cls(
            key=data["key"],
            entity_name=data["entity_name"],
            entity_category=data["entity_category"],
            enrichment=data["enrichment"],
            created_at=data["created_at"],
            ttl_days=data["ttl_days"]
        )

class CacheStatistics:
    """Track cache performance metrics."""

    async def record_hit(self, level: str):
        """Record cache hit at specific level."""
        await self.metrics.increment(f"cache.hit.{level}")

    async def record_miss(self):
        """Record cache miss."""
        await self.metrics.increment("cache.miss")

    async def record_store(self):
        """Record cache store operation."""
        await self.metrics.increment("cache.store")
```

**Why Multi-Level Caching**:

- Reduces API calls by 80%+
- Fast retrieval for hot data
- Persistent storage for cold data
- Automatic cache promotion

## Repository Structure for Phase 4

```
de_onderbuik_v3/
│
├── workers/                     # [EXTEND]
│   ├── enrichment/             # [CREATE] Enrichment worker
│   │   ├── __init__.py
│   │   ├── worker.py          # Main worker loop
│   │   ├── entity_extractor.py    # Entity recognition
│   │   ├── tavily_enricher.py     # Tavily integration
│   │   ├── synthesizer.py         # LLM synthesis
│   │   └── progressive_enhancer.py # Enhancement logic
│   └── management/             # [CREATE] Worker management
│       ├── __init__.py
│       ├── cost_manager.py        # Budget control
│       ├── rate_limiter.py        # API throttling
│       └── job_scheduler.py       # Job prioritization
│
├── ai/
│   └── graphs/                 # [EXTEND]
│       ├── enrichment.py      # [CREATE] Enrichment graph
│       └── nodes/              # [EXTEND]
│           └── enrichment_nodes.py # [CREATE] Enrichment nodes
│
├── storage/
│   └── cache/                  # [EXTEND]
│       └── entity_cache.py    # [CREATE] Unified multi-level entity cache
│
├── monitoring/                  # [EXTEND]
│   ├── enrichment_metrics.py  # [CREATE] Enrichment tracking
│   └── cost_tracking.py        # [CREATE] Cost monitoring
│
├── tests/
│   ├── unit/                   # [EXTEND]
│   │   └── workers/
│   │       ├── test_entity_extractor.py
│   │       ├── test_tavily_enricher.py
│   │       ├── test_entity_cache.py
│   │       └── test_cost_manager.py
│   └── integration/            # [EXTEND]
│       └── test_enrichment_pipeline.py
│
└── scripts/                    # [EXTEND]
    ├── test_enrichment.py     # [CREATE] Manual enrichment test
    └── cost_analysis.py       # [CREATE] Cost reporting
```

### File Creation Priority

1. **First Priority (Core Worker)**:

   - `workers/enrichment/worker.py` - Main worker loop
   - `workers/enrichment/entity_extractor.py` - Entity recognition
   - `workers/management/cost_manager.py` - Budget control
   - `workers/management/rate_limiter.py` - Throttling

2. **Second Priority (Enrichment Logic)**:

   - `workers/enrichment/tavily_enricher.py` - Search integration
   - `workers/enrichment/synthesizer.py` - Result synthesis
   - `workers/enrichment/progressive_enhancer.py` - Enhancement strategy
   - `storage/cache/entity_cache.py` - Unified caching

3. **Third Priority (Operations)**:
   - `monitoring/enrichment_metrics.py` - Metrics tracking
   - `monitoring/cost_tracking.py` - Cost monitoring
   - `tests/integration/test_enrichment_pipeline.py` - E2E tests

## Implementation Checklist

1. **Worker Setup**

   - [ ] Implement worker loop
   - [ ] Connect to Cloud Tasks
   - [ ] Set up graceful shutdown
   - [ ] Add health checks

2. **Enrichment Logic**

   - [ ] Entity extraction from context
   - [ ] Tavily search integration
   - [ ] LLM synthesis of results
   - [ ] Progressive enhancement

3. **Cost Management**

   - [ ] Budget tracking
   - [ ] Rate limiting
   - [ ] Cost attribution
   - [ ] Alert thresholds

4. **Caching**
   - [ ] Multi-level cache setup
   - [ ] Cache promotion logic
   - [ ] TTL management
   - [ ] Cache warming

## Testing Requirements

```python
# Test scenarios:
- Enrich 100 contexts within budget
- Handle API rate limits gracefully
- Cache hit rate > 60%
- Entity extraction accuracy > 80%
- Synthesis quality validation
- Cost tracking accuracy
- Worker failover and recovery
```

## Common Pitfalls to Avoid

1. **Don't enrich everything** - Be selective based on value
2. **Don't ignore cache** - Check before API calls
3. **Don't exceed budgets** - Hard stop when limit reached
4. **Don't lose context** - Preserve original when enriching
5. **Don't block on enrichment** - Always async/background

## Success Criteria

- ✅ Enrichment adds 30-50% more content
- ✅ API costs stay under $10/day
- ✅ Cache hit rate > 60%
- ✅ Entity extraction accuracy > 80%
- ✅ Progressive enhancement works
- ✅ No context corruption
- ✅ Worker processes 1000 jobs/hour

## Next Phase Dependencies

Phase 5 will require:

- Enriched contexts in storage
- Cache system operational
- Cost tracking working
- Worker infrastructure stable

Ensure enrichment quality is validated before proceeding to Phase 5.
