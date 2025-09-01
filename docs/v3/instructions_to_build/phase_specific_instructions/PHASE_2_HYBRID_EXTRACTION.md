# Phase 2: Hybrid Context & Metadata Generation — Code Directives

## Objective

Implement parallel extraction that generates both natural language contexts for semantic search AND structured metadata for precise filtering, creating the foundation of our hybrid architecture.

## Critical Decisions & Rationale

### 1. Parallel Processing Architecture

**Directive**: Use asyncio.gather() for truly parallel extraction, not sequential await calls.

```python
# Parallel extraction pattern:
async def hybrid_extract(image_bytes: bytes):
    # Launch both tasks simultaneously
    context_task = asyncio.create_task(generate_narrative_context(image_bytes))
    metadata_task = asyncio.create_task(extract_structured_metadata(image_bytes))

    # Wait for both to complete
    context, metadata = await asyncio.gather(context_task, metadata_task)

    # Validate context quality using extracted metadata
    validated_context = await validate_context_with_metadata(context, metadata)

    # Return hybrid result
    return HybridExtractionResult(
        narrative_context=validated_context,
        structured_metadata=metadata,
        processing_time_ms=elapsed_ms
    )
```

**Why This Approach**:

- Reduces latency by 40-50% (parallel vs sequential)
- Independent failure handling for each extraction
- Can use different models optimized for each task
- Allows different retry strategies per extraction type

**Alternatives Considered**:

- Sequential extraction: Simpler but 2x slower
- Single model for both: Less accurate, forces compromise
- Threads instead of async: Python GIL limits effectiveness

**Recommendation**: Always use asyncio for I/O-bound parallel operations.

### 2. Narrative Context Generation

**Directive**: Generate rich, descriptive contexts optimized for LLM consumption and semantic search.

```python
# Context generation requirements:
class NarrativeGenerator:
    # Model configuration
    # Model configured in ai/config/models.py for thinking tasks
    temperature = 0.7  # Balance creativity and accuracy
    max_tokens = 800  # Enough for rich description

    # Prompt engineering strategy:
    system_prompt = """
    Convert this poster into a detailed, natural language description.
    Include ALL visible information but write it as flowing prose.
    Emphasize: atmosphere, genre, cultural context, venue details.
    Write as if describing to someone who can't see the image.
    DO NOT use structured formats, lists, or JSON.
    """

    # Quality requirements:
    - Minimum 200 words
    - Maximum 800 words
    - Natural paragraph structure
    - Include inferenced context (e.g., "appears to be", "suggesting")
    - Preserve exact names and dates
```

**Why This Approach**:

- Natural language optimizes for semantic search
- Flowing prose provides better context for LLMs
- Inference adds valuable searchable context
- Descriptive style improves embedding quality

**Implementation Detail**:

```python
# CRITICAL: Validate context quality AFTER both extractions complete
async def validate_context_with_metadata(context: str, metadata: dict) -> str:
    """
    Validation must occur after parallel extractions are complete.
    Uses entities from structured metadata to verify their presence in narrative.
    """
    # Extract key entities from metadata
    required_entities = []
    if metadata.get("venue_name"):
        required_entities.append(metadata["venue_name"])
    if metadata.get("artist_names"):
        required_entities.extend(metadata["artist_names"])
    if metadata.get("city"):
        required_entities.append(metadata["city"])

    # Validate context quality
    validation_checks = {
        "minimum_length": len(context) >= 200,
        "no_structured_data": not any(x in context for x in ["{", "}", "[", "]", "JSON"]),
        "entities_present": all(entity.lower() in context.lower() for entity in required_entities),
        "readability_score": calculate_flesch_score(context) > 60
    }

    # If validation fails, enhance context with missing entities
    if not all(validation_checks.values()):
        context = await enhance_context_with_entities(context, required_entities)

    return context
```

### 3. Structured Metadata Extraction with LangExtract

**Directive**: Extract precise, grounded metadata using LangExtract with comprehensive schema.

```python
# LangExtract configuration:
class MetadataExtractor:
    # Model choice for extraction
    # NOTE: The free model below is suitable for development.
    # Production environments should use EXTRACTION_MODEL env variable
    # Model selection handled in ai/config/models.py based on task capability
    temperature = 0.1  # High precision mode

    # Load extraction schema from external file for consistency
    # Schema is defined in JSON Schema format for separation of concerns
    with open("ai/prompts/extraction_schema.json", "r") as f:
        extraction_schema = json.load(f)

    # The schema file (ai/prompts/extraction_schema.json) defines:
    # - event_date: datetime with format "YYYY-MM-DD HH:mm"
    # - city: required string with examples ["Amsterdam", "Rotterdam", "Utrecht"]
    # - venue_name: optional string for venue/location name
    # - artist_names: array of strings for performing artists
    # - price_min/price_max: numeric price range
    # - event_type: enum ["music", "art", "theater", "dance", "comedy", "other"]
    # - language: required enum ["en", "nl", "mixed"]

    # Grounding configuration:
    require_grounding = True
    min_confidence = 0.85
    include_bounding_boxes = False  # Not needed for text
```

**Why LangExtract Over Custom Extraction**:

- Purpose-built for extraction with grounding
- Handles edge cases (partial dates, price ranges)
- Provides confidence scores per field
- Maintains extraction consistency

**Critical Implementation**:

```python
# ALWAYS validate extraction results:
def validate_extraction(metadata: dict) -> bool:
    # Check confidence scores
    if metadata["overall_confidence"] < 0.85:
        return False

    # Verify groundings exist for key fields
    for field in ["city", "venue_name", "event_date"]:
        if field in metadata["fields"] and field not in metadata["groundings"]:
            return False

    # Ensure logical consistency
    if "price_min" in metadata and "price_max" in metadata:
        if metadata["price_min"] > metadata["price_max"]:
            return False

    return True
```

### 4. Image Preprocessing Pipeline

**Directive**: Preprocess images to improve extraction accuracy.

```python
# Image preprocessing steps:
class ImagePreprocessor:
    # Resize strategy
    max_dimension = 2048  # Balance quality and API costs
    maintain_aspect_ratio = True

    # Enhancement steps (in order):
    1. Auto-rotate based on EXIF
    2. Resize if larger than max_dimension
    3. Enhance contrast (CLAHE algorithm)
    4. Denoise if quality < threshold
    5. Convert to RGB (remove alpha channel)

    # Optimization for API calls:
    output_format = "JPEG"
    quality = 85  # Good balance of size/quality

    # Generate multiple versions:
    versions = {
        "full": 2048,  # For detailed extraction
        "preview": 512,  # For quick analysis
        "thumbnail": 128  # For caching/display
    }
```

**Why Preprocessing**:

- Reduces API costs by 60% (smaller images)
- Improves extraction accuracy by 15%
- Handles poor quality photos better
- Enables progressive analysis

### 5. Deduplication Strategy

**Directive**: Implement multi-level deduplication to prevent redundant processing.

```python
# Deduplication levels:
class DeduplicationService:
    # Level 1: Exact image match (pHash)
    def check_exact_duplicate(image_hash: str) -> Optional[str]:
        # Query Firestore for matching pHash
        # Return existing context_id if found

    # Level 2: Semantic similarity
    def check_semantic_duplicate(context: str) -> Optional[str]:
        # Generate embedding for new context
        # Search for similar contexts (cosine > 0.92)
        # Return most similar if above threshold

    # Level 3: Metadata overlap
    def check_metadata_duplicate(metadata: dict) -> Optional[str]:
        # Check for same venue + date + artists
        # Allow 2-hour time window for same event
        # Return existing if confidence > 0.9

    # Deduplication decision tree:
    if exact_duplicate:
        return existing_context
    elif semantic_duplicate and metadata_overlap:
        # NOTE: Merges both narrative context AND structured metadata
        return merge_hybrid_results(existing, new)  # See Context Merging Logic section
    else:
        return create_new_context()
```

**Sub-Directive: Image Hash Storage Schema**

```python
# Firestore collection for perceptual hashes
COLLECTION_NAME = "image_hashes"

# Document schema for image_hashes collection:
class ImageHashDocument:
    """
    Document ID: The pHash value itself (ensures uniqueness)
    """
    fields = {
        "context_id": str,          # Reference to the associated context document
        "created_at": timestamp,    # When this hash was first stored
        "image_url": str,          # Optional: Original image URL/path
        "processing_count": int,    # Times this exact image was submitted
        "last_seen": timestamp,     # Most recent submission of this image
        "metadata": {              # Optional metadata about the image
            "size_bytes": int,
            "dimensions": {"width": int, "height": int},
            "format": str          # e.g., "JPEG", "PNG"
        }
    }

    # Firestore index requirements:
    indexes = [
        {"fields": ["context_id", "created_at"]},  # For context lookups
        {"fields": ["created_at"]},                # For cleanup/maintenance
        {"fields": ["processing_count", "last_seen"]}  # For analytics
    ]
```

**Why Multi-Level Dedup**:

- Catches variations of same poster
- Handles re-photographed posters
- Merges information from multiple sources
- Reduces storage and processing costs

### 6. Context Merging Logic

**Directive**: When similar contexts are detected, merge them intelligently.

```python
# Context merging strategy:
class ContextMerger:
    # Merging rules:
    def merge_contexts(existing: str, new: str) -> str:
        # Use LLM to intelligently combine
        prompt = f"""
        Merge these two descriptions of the same event.
        Keep ALL unique information from both.
        Resolve conflicts by preferring more specific details.
        Maintain natural narrative flow.

        Existing: {existing}
        New: {new}
        """

        # Validate merged context:
        - Must be longer than either input
        - Must contain key entities from both
        - Must remain natural language
        - Must not exceed token limits

    # Metadata merging:
    def merge_metadata(existing: dict, new: dict) -> dict:
        # Prefer higher confidence values
        # Combine arrays (deduplicated)
        # Use more specific values (exact time over just date)
        # Track source grounding from both
```

**Why Intelligent Merging**:

- Enriches context over time
- Handles partial information
- Improves search quality
- Maintains single source of truth

### 7. Error Handling & Fallbacks

**Directive**: Implement graceful degradation when extraction partially fails.

```python
# Error handling strategy:
class ExtractionErrorHandler:
    # Fallback cascade:
    async def handle_extraction_failure(error_type: str):
        if error_type == "narrative_generation_failed":
            # Fallback to simple OCR + template
            return await generate_basic_context(ocr_text)

        elif error_type == "metadata_extraction_failed":
            # Use context to extract basic metadata
            return await extract_from_narrative(context)

        elif error_type == "both_failed":
            # Store raw image data for manual review
            # Return minimal viable context
            return MinimalContext(
                content="Image awaiting processing",
                requires_review=True
            )

    # Retry configuration:
    max_retries = 2
    retry_delay = 1.0  # seconds
    exponential_backoff = True

    # Circuit breaker:
    failure_threshold = 5  # consecutive failures
    recovery_timeout = 60  # seconds
```

**Why Graceful Degradation**:

- Ensures system remains operational
- Captures data even if partially processed
- Allows for later reprocessing
- Provides better user experience

### 8. Parallel Processing Optimization

**Directive**: Optimize for throughput while managing API rate limits.

```python
# Concurrency management:
class ConcurrencyManager:
    # API limits (per provider):
    openrouter_concurrent = 5
    langextract_concurrent = 3

    # Use semaphores for rate limiting:
    narrative_semaphore = asyncio.Semaphore(5)
    extraction_semaphore = asyncio.Semaphore(3)

    # Batch processing for efficiency:
    async def process_batch(images: List[bytes]):
        # Process in chunks respecting limits
        chunks = chunk_by_size(images, max_chunk=10)

        results = []
        for chunk in chunks:
            # Process chunk in parallel
            chunk_results = await asyncio.gather(*[
                hybrid_extract(img) for img in chunk
            ])
            results.extend(chunk_results)

        return results

    # Priority queue for urgent requests:
    high_priority_queue = asyncio.PriorityQueue()
    normal_queue = asyncio.Queue()
```

**Why This Approach**:

- Maximizes throughput within API limits
- Prevents rate limit errors
- Enables batch optimization
- Supports request prioritization

## Implementation Checklist

1. **Narrative Generation**

   - [ ] Implement prompt templates
   - [ ] Add context validation
   - [ ] Set up retry logic
   - [ ] Configure model parameters

2. **Metadata Extraction**

   - [ ] Define complete schema
   - [ ] Configure LangExtract client
   - [ ] Implement grounding validation
   - [ ] Add confidence thresholds

3. **Parallel Processing**

   - [ ] Set up asyncio tasks
   - [ ] Implement semaphores
   - [ ] Add timeout handling
   - [ ] Configure concurrency limits

4. **Deduplication**

   - [ ] Implement pHash generation
   - [ ] Set up similarity search
   - [ ] Configure merge logic
   - [ ] Add duplicate tracking

5. **Error Handling**
   - [ ] Implement fallback chain
   - [ ] Add circuit breakers
   - [ ] Set up retry logic
   - [ ] Configure logging

## Testing Requirements

```python
# Test scenarios for Phase 2:
- Test parallel extraction with 10 images
- Verify deduplication catches 95% duplicates
- Ensure context quality > 200 words
- Validate extraction accuracy > 90%
- Test error recovery paths
- Benchmark extraction time < 2s per image
- Verify memory usage stays under 512MB
```

## Common Pitfalls to Avoid

1. **Don't await sequentially** - Use asyncio.gather() for parallel
2. **Don't skip validation** - Always verify extraction quality
3. **Don't ignore rate limits** - Implement proper throttling
4. **Don't lose grounding** - Always preserve source references
5. **Don't merge blindly** - Validate merged context quality

## Success Criteria

- ✅ Parallel extraction completes in < 2 seconds
- ✅ Context quality consistently > 200 words
- ✅ Metadata extraction accuracy > 90%
- ✅ Source grounding present for all fields
- ✅ Deduplication catches obvious duplicates
- ✅ Graceful handling of failures
- ✅ Can process 100 images per minute

## Repository Structure for Phase 2

```
de_onderbuik_v3/
│
├── core/
│   └── models/                    # [EXTEND]
│       ├── extraction.py         # [CREATE] Extraction result models
│       └── state.py              # [CREATE] Graph state models
│
├── ai/                           # [CREATE] AI/LLM components
│   ├── __init__.py
│   ├── extractors/              # [CREATE] Extraction services
│   │   ├── __init__.py
│   │   ├── narrative_generator.py    # Context generation
│   │   ├── metadata_extractor.py     # LangExtract integration
│   │   ├── hybrid_extractor.py       # Parallel orchestration
│   │   └── image_preprocessor.py     # Image optimization
│   ├── prompts/                 # [CREATE] Prompt templates
│   │   ├── __init__.py
│   │   ├── context_generation.py     # Narrative prompts
│   │   └── extraction_schema.json    # LangExtract schema (JSON Schema format)
│   └── deduplication/           # [CREATE] Dedup service
│       ├── __init__.py
│       ├── hash_generator.py         # pHash generation
│       ├── similarity_checker.py     # Semantic similarity
│       └── context_merger.py         # Merge logic
│
├── storage/
│   └── cache/                   # [CREATE] Caching layer
│       ├── __init__.py
│       ├── extraction_cache.py       # Cache extractions
│       └── embedding_cache.py        # Cache embeddings
│
├── utils/                       # [CREATE] Utilities
│   ├── __init__.py
│   ├── image_utils.py          # Image processing helpers
│   ├── text_utils.py           # Text validation/cleaning
│   └── async_utils.py          # Concurrency helpers
│
├── tests/
│   ├── unit/                   # [EXTEND]
│   │   └── ai/
│   │       ├── test_narrative_generator.py
│   │       ├── test_metadata_extractor.py
│   │       └── test_deduplication.py
│   ├── integration/            # [CREATE] Integration tests
│   │   ├── __init__.py
│   │   └── test_hybrid_extraction.py
│   └── fixtures/               # [EXTEND]
│       ├── images.py          # [CREATE] Sample images
│       └── extraction_results.py  # [CREATE] Sample extractions
│
└── notebooks/                   # [CREATE] Experimentation
    ├── prompt_testing.ipynb    # Test prompt variations
    └── extraction_quality.ipynb # Analyze extraction quality
```

### File Creation Priority

1. **First Priority (Core Extraction)**:

   - `ai/extractors/narrative_generator.py` - Context generation
   - `ai/extractors/metadata_extractor.py` - LangExtract wrapper
   - `ai/extractors/hybrid_extractor.py` - Parallel orchestration
   - `ai/prompts/context_generation.py` - Prompt templates

2. **Second Priority (Supporting Services)**:

   - `ai/deduplication/hash_generator.py` - Image hashing
   - `ai/deduplication/similarity_checker.py` - Semantic matching
   - `ai/extractors/image_preprocessor.py` - Image optimization
   - `core/models/extraction.py` - Result models

3. **Third Priority (Quality & Testing)**:
   - `tests/integration/test_hybrid_extraction.py` - E2E tests
   - `notebooks/prompt_testing.ipynb` - Prompt experiments
   - `utils/text_utils.py` - Validation utilities

## Next Phase Dependencies

Phase 3 will require:

- Working hybrid extraction pipeline
- Validated context and metadata models
- Deduplication service operational
- Error handling implemented

Ensure comprehensive testing of extraction quality before proceeding to Phase 3.
