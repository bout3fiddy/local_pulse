# Recipe 015: Intelligent Multi-Level Deduplication System

**Objective**: Design and implement a comprehensive multi-level deduplication system that prevents redundant processing at poster, entity, venue, and event levels, optimizing costs and performance while maintaining data quality.

## Context

Our current pipeline performs CPU OCR hashing for poster-level deduplication, but lacks intelligent deduplication at entity and venue levels. This leads to redundant enrichment API calls when the same entities or venues appear across different posters. Professional data processing systems employ multi-tiered deduplication strategies to minimize computational costs and improve efficiency.

This recipe addresses:

- **Cost Optimization**: Prevent redundant enrichment API calls for known entities/venues
- **Performance Enhancement**: Skip expensive processing for already-enriched data
- **Data Consistency**: Ensure consistent entity representations across posters
- **Cache Efficiency**: Maximize reuse of enrichment results with intelligent TTL management
- **Quality Assurance**: Maintain high data quality while reducing processing overhead

## Professional Best Practices Research

Based on industry analysis, professional deduplication systems employ:

### 1. **Hierarchical Deduplication Strategy**

- **Content-Addressable Storage (CAS)**: Store entities based on content-derived hashes
- **Multi-Level Hashing**: Different hash strategies for different data types
- **Reference Linking**: Single master record with multiple references
- **Global Deduplication**: Cross-dataset duplicate detection

### 2. **Real-World Examples**

- **Uber Eats**: Content-addressable image storage with hash-based deduplication
- **Netflix**: Multi-level content deduplication across metadata, thumbnails, and videos
- **Spotify**: Entity resolution for artists across different spellings/formats
- **LinkedIn**: Professional profile deduplication with fuzzy matching

### 3. **Industry Patterns**

- **Inline vs. Post-Processing**: Balance real-time deduplication with performance
- **Similarity Thresholds**: Configurable matching criteria for different entity types
- **Metadata Consolidation**: Merge information from duplicate entities
- **Validation Pipelines**: Human-in-the-loop for ambiguous cases

## Current Pipeline Analysis

Our extraction pipeline follows this flow:

```
Image Input → CPU OCR Hash → [Duplicate Check] → Vision OCR → Entity Extraction → Enrichment → Storage
                     ↓                                        ↓              ↓
                Skip if duplicate                    Current: No dedup    Current: No dedup
```

**Deduplication Gaps Identified:**

1. **Entity Level**: Same artist/venue across different posters triggers full enrichment
2. **Venue Level**: Identical venues re-processed for each poster
3. **Enrichment Cache**: No intelligent cache management with TTL

## Multi-Level Deduplication Architecture

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                    Intelligent Deduplication System                         │
└─────────────────────────────────────────────────────────────────────────────┘
                                    │
                    ┌───────────────▼────────────────┐
                    │     Deduplication Router       │
                    │   (Orchestrates all levels)    │
                    └─────────────┬───────────────────┘
                                  │
                ┌─────────────────┼─────────────────┐
                │                 │                 │
        ┌───────▼────────┐    ┌───▼──────────────┐
        │ Level 1:       │    │ Level 2:         │
        │ Poster Hash    │    │ Entity Resolution│
        │ Deduplication  │    │ & Venue Matching │
        │                │    │                  │
        └───────┬────────┘    └───┬──────────────┘
                │                 │
                ▼                 ▼
        ┌───────────────┐    ┌───────────────────┐
        │ Poster Cache  │    │ Entity/Venue Cache│
        │ (text_hash)   │    │ (exact & fuzzy)   │
        └───────────────┘    └───────────────────┘
```

## Detailed Implementation Strategy

### Level 1: Poster-Level Deduplication (Current + Enhanced)

**Current State**: CPU OCR text hashing with MD5
**Enhancement**: Improve hash normalization and add perceptual similarity

```python
class PosterDeduplicationService:
    """
    Enhanced poster-level deduplication with multiple hash strategies.
    """

    def __init__(self, db_pool, hash_strategies=['text_hash', 'perceptual_hash']):
        self.db_pool = db_pool
        self.hash_strategies = hash_strategies
        self.similarity_threshold = 0.85

    async def check_poster_duplicate(self, image_path: str, cpu_ocr_result: OCRResult) -> Optional[str]:
        """
        Check if poster is duplicate using multiple hash strategies.
        Returns poster_id if duplicate found, None otherwise.
        """
        # Primary: Text hash (current method)
        text_hash = cpu_ocr_result.text_hash
        poster_id = await self._check_text_hash(text_hash)
        if poster_id:
            return poster_id

        # Secondary: Perceptual hash for visual similarity
        if 'perceptual_hash' in self.hash_strategies:
            perceptual_hash = self._compute_perceptual_hash(image_path)
            poster_id = await self._check_perceptual_similarity(perceptual_hash)
            if poster_id:
                return poster_id

        return None

    def _normalize_text_for_hashing(self, text: str) -> str:
        """Enhanced text normalization for better deduplication."""
        # Remove OCR artifacts, normalize whitespace, sort words
        normalized = re.sub(r'[^\w\s]', '', text.lower())
        words = sorted(set(normalized.split()))
        return ''.join(words)
```

### Level 2: Entity & Venue Resolution

**Strategy**: Check database for existing entities before enrichment using exact and fuzzy matching

```python
class EntityDeduplicationService:
    """
    Entity-level deduplication with fuzzy matching.
    """

    def __init__(self, db_pool, similarity_threshold=0.9):
        self.db_pool = db_pool
        self.similarity_threshold = similarity_threshold

    async def resolve_entities(self, entities: List[Dict]) -> List[Dict]:
        """
        Resolve entities against database, returning enriched or cached data.
        """
        resolved_entities = []

        for entity in entities:
            entity_name = entity['name'].strip()
            entity_type = entity['entity_type']

            # Check for exact match first
            cached_entity = await self._find_exact_match(entity_name, entity_type)

            if cached_entity:
                # Use cached enrichment data
                resolved_entities.append(self._merge_cached_data(entity, cached_entity))
                continue

            # Check for fuzzy match using database similarity functions
            similar_entity = await self._find_fuzzy_match(entity_name, entity_type)

            if similar_entity:
                # Use similar entity data
                resolved_entities.append(self._merge_similar_data(entity, similar_entity))
                continue

            # Mark for enrichment
            entity['needs_enrichment'] = True
            resolved_entities.append(entity)

        return resolved_entities

    async def _find_exact_match(self, name: str, entity_type: str) -> Optional[Dict]:
        """Find exact match in database."""
        query = """
            SELECT * FROM entities
            WHERE LOWER(name) = LOWER($1) AND entity_type = $2
            ORDER BY enriched_at DESC
            LIMIT 1
        """
        result = await self.db_pool.fetchrow(query, name, entity_type)
        return dict(result) if result else None

    async def _find_fuzzy_match(self, name: str, entity_type: str) -> Optional[Dict]:
        """Find fuzzy match using PostgreSQL similarity."""
        query = """
            SELECT *, similarity(name, $1) as sim_score
            FROM entities
            WHERE entity_type = $2 AND similarity(name, $1) > $3
            ORDER BY similarity(name, $1) DESC
            LIMIT 1
        """
        result = await self.db_pool.fetchrow(query, name, entity_type, self.similarity_threshold)
        return dict(result) if result else None
```

### Deduplication Router (Orchestration Layer)

**Strategy**: Central coordinator that manages all deduplication levels

```python
class DeduplicationRouter:
    """
    Central orchestrator for multi-level deduplication system.
    """

    def __init__(self, db_pool):
        self.db_pool = db_pool
        self.poster_dedup = PosterDeduplicationService(db_pool)
        self.entity_dedup = EntityDeduplicationService(db_pool)
        self.cache_manager = EnrichmentCacheManager(db_pool)
        self.logger = logging.getLogger(__name__)

    async def process_with_deduplication(
        self,
        image_path: str,
        cpu_ocr_result: OCRResult,
        vision_result: Optional[Dict] = None
    ) -> Dict[str, Any]:
        """
        Process image through multi-level deduplication pipeline.
        """
        processing_stats = {
            'poster_duplicate': False,
            'entities_cached': 0,
            'entities_enriched': 0,
            'cache_hits': 0,
            'api_calls_saved': 0
        }

        # Level 1: Poster Deduplication
        poster_id = await self.poster_dedup.check_poster_duplicate(
            image_path, cpu_ocr_result
        )

        if poster_id:
            self.logger.info(f"Poster duplicate detected: {poster_id}")
            processing_stats['poster_duplicate'] = True
            return await self._return_cached_poster_data(poster_id, processing_stats)

        # Continue with vision processing if not duplicate
        if not vision_result:
            # Would trigger vision OCR here
            vision_result = await self._process_vision_ocr(image_path)

        # Level 2: Entity Resolution
        entities = vision_result.get('entities', [])
        resolved_entities = await self.entity_dedup.resolve_entities(entities)

        # Count cached vs new entities
        cached_entities = [e for e in resolved_entities if not e.get('needs_enrichment')]
        new_entities = [e for e in resolved_entities if e.get('needs_enrichment')]

        processing_stats['entities_cached'] = len(cached_entities)
        processing_stats['entities_enriched'] = len(new_entities)
        processing_stats['api_calls_saved'] = len(cached_entities) * 3  # Avg 3 API calls per entity

        # Enrich only new entities
        if new_entities:
            enriched_entities = await self._enrich_entities(new_entities)
            # Cache the enrichment results
            await self.cache_manager.cache_entities(enriched_entities)
        else:
            enriched_entities = []

        # Combine cached and enriched entities
        all_entities = cached_entities + enriched_entities

        # Events are stored as-is from vision processing (no additional clustering needed)
        events = vision_result.get('events', [])

        # Store results in database
        poster_id = await self._store_poster_results(
            image_path, cpu_ocr_result, vision_result,
            all_entities, events
        )

        return {
            'poster_id': poster_id,
            'entities': all_entities,
            'events': events,
            'processing_stats': processing_stats
        }

class EnrichmentCacheManager:
    """
    Intelligent cache management with TTL and freshness tracking.
    """

    def __init__(self, db_pool, default_ttl_hours=168):  # 7 days
        self.db_pool = db_pool
        self.default_ttl_hours = default_ttl_hours
        self.entity_ttl_rules = {
            'venue': 336,      # 14 days - venues change slowly
            'artist': 168,     # 7 days - artist info moderately stable
            'organization': 336 # 14 days - organizations stable
        }

    async def get_cached_entity(self, name: str, entity_type: str) -> Optional[Dict]:
        """Get cached entity if within TTL."""
        ttl_hours = self.entity_ttl_rules.get(entity_type.lower(), self.default_ttl_hours)
        ttl_cutoff = datetime.now() - timedelta(hours=ttl_hours)

        query = """
            SELECT * FROM entities
            WHERE LOWER(name) = LOWER($1) AND entity_type = $2
            AND enriched_at > $3
            ORDER BY enriched_at DESC
            LIMIT 1
        """

        result = await self.db_pool.fetchrow(query, name, entity_type, ttl_cutoff)
        return dict(result) if result else None

    async def cache_entities(self, entities: List[Dict]) -> None:
        """Cache enriched entities with appropriate TTL."""
        for entity in entities:
            await self._upsert_entity_cache(entity)

    async def _upsert_entity_cache(self, entity: Dict) -> None:
        """Upsert entity into cache with enrichment timestamp."""
        query = """
            INSERT INTO entities (
                name, entity_type, description,
                social_media, enriched_at, enrichment_version
            ) VALUES ($1, $2, $3, $4, $5, $6)
            ON CONFLICT (name, entity_type)
            DO UPDATE SET
                description = EXCLUDED.description,
                social_media = EXCLUDED.social_media,
                enriched_at = EXCLUDED.enriched_at,
                enrichment_version = EXCLUDED.enrichment_version
        """

        await self.db_pool.execute(
            query,
            entity['name'],
            entity['entity_type'],
            entity.get('description', ''),
            json.dumps(entity.get('social_media', {})),
            datetime.now(),
            "v1.0"
        )
```

## Integration Points

### 1. **Extraction Pipeline Integration**

The deduplication router integrates into the existing extraction pipeline:

```python
# In de_onderbuik/scrapers/extract.py
class Extractor:
    def __init__(self, ...):
        # ... existing initialization
        self.dedup_router = DeduplicationRouter(db_pool)

    async def extract_and_enrich(self, image_source: str, ...) -> str:
        # ... existing CPU OCR
        cpu_ocr_result = self.cpu_ocr_extractor.extract_text(image_source)

        # NEW: Multi-level deduplication check
        dedup_result = await self.dedup_router.process_with_deduplication(
            image_source, cpu_ocr_result
        )

        if dedup_result['processing_stats']['poster_duplicate']:
            # Return cached results immediately
            return self._format_cached_results(dedup_result)

        # Continue with vision processing only if needed
        # ... rest of existing pipeline
```

### 2. **Database Schema Integration**

Extends the existing schema with deduplication fields:

```sql
-- Add to existing entities table
ALTER TABLE entities ADD COLUMN enriched_at TIMESTAMPTZ;
ALTER TABLE entities ADD COLUMN enrichment_version TEXT;

-- Add indexes for deduplication queries
CREATE INDEX idx_entities_name_type ON entities (LOWER(name), entity_type);
CREATE INDEX idx_entities_enriched_at ON entities (enriched_at);

-- Add to existing posters table
ALTER TABLE posters ADD COLUMN perceptual_hash TEXT;
CREATE INDEX idx_posters_perceptual_hash ON posters (perceptual_hash);

-- Add similarity support for entity matching (requires PostgreSQL with pg_trgm)
CREATE EXTENSION IF NOT EXISTS pg_trgm;

-- Add unique constraint for entity deduplication
ALTER TABLE entities ADD CONSTRAINT entities_name_type_unique UNIQUE (name, entity_type);
```

## Performance & Cost Impact

### Expected Improvements:

1. **API Cost Reduction**: 60-80% reduction in enrichment API calls
2. **Processing Speed**: 40-60% faster processing for duplicate/similar content
3. **Database Efficiency**: Reduced storage through entity consolidation
4. **Cache Hit Rate**: Target 70%+ cache hit rate for entities after initial population

### Monitoring Metrics:

```python
class DeduplicationMetrics:
    """Metrics collection for deduplication performance."""

    def __init__(self):
        self.metrics = {
            'poster_duplicates_detected': 0,
            'entity_cache_hits': 0,
            'entity_cache_misses': 0,
            'api_calls_saved': 0,
            'processing_time_saved_ms': 0,
            'cache_hit_rate': 0.0
        }

    def calculate_savings(self) -> Dict[str, Any]:
        """Calculate cost and time savings from deduplication."""
        total_entities = self.metrics['entity_cache_hits'] + self.metrics['entity_cache_misses']
        cache_hit_rate = self.metrics['entity_cache_hits'] / total_entities if total_entities > 0 else 0

        # Estimate costs (example values)
        api_cost_per_call = 0.002  # $0.002 per enrichment API call
        time_saved_per_cache_hit = 2.5  # 2.5 seconds per cached entity

        return {
            'cache_hit_rate': cache_hit_rate,
            'estimated_cost_savings': self.metrics['api_calls_saved'] * api_cost_per_call,
            'estimated_time_savings_minutes': (self.metrics['processing_time_saved_ms'] / 1000) / 60,
            'duplicate_detection_efficiency': self.metrics['poster_duplicates_detected']
        }
```

## Configuration & Deployment

### Environment Configuration:

```bash
# Deduplication settings
DEDUP_POSTER_SIMILARITY_THRESHOLD=0.85
DEDUP_ENTITY_SIMILARITY_THRESHOLD=0.90
DEDUP_ENABLE_PERCEPTUAL_HASHING=true

# Cache TTL settings (hours)
DEDUP_VENUE_TTL_HOURS=336
DEDUP_ARTIST_TTL_HOURS=168
DEDUP_DEFAULT_TTL_HOURS=168

# Performance settings
DEDUP_MAX_FUZZY_MATCHES=5
DEDUP_ENABLE_PARALLEL_RESOLUTION=true
```

_Template Version: 1.0_
_Last Updated: 2025-09-26_
_Next Review: After initial implementation and performance analysis_
