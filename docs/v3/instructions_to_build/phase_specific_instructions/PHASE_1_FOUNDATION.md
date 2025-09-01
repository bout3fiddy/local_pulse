# Phase 1: Foundation — Code Directives

## Objective

Establish the core infrastructure for the hybrid context-first architecture, including vector database setup, model configurations, core data models, and storage interfaces.

## Critical Decisions & Rationale

### 1. Vector Database Choice: Pinecone

**Directive**: Use Pinecone as the primary vector database with 768-dimensional embeddings.

**Implementation Requirements**:

```python
# Configure Pinecone with these exact settings:
- Dimension: Configurable (see ai/config/models.py)
- Metric: cosine (for semantic similarity)
- Pod type: s1.x1 (standard performance)
- Replicas: 2 (for high availability)
- Metadata fields: content_preview (text, 1000 chars), created_at (int64), doc_type (string)
```

**Why This Approach**:

- Pinecone offers managed infrastructure with 99.9% uptime SLA
- Native support for metadata filtering crucial for hybrid search
- Serverless option reduces operational overhead
- Built-in namespace support for environment separation

**Alternatives Considered**:

- Weaviate: More features but requires self-hosting or more expensive cloud
- Qdrant: Good performance but less mature ecosystem
- pgvector: Would couple us to PostgreSQL, limiting flexibility

**Recommendation**: Start with Pinecone serverless for development, upgrade to dedicated pods for production.

### 2. Embedding Model Configuration

**Directive**: Use configured embedding model via OpenRouter for all embedding generation.

```python
# Embedding configuration:
- Model: Configured in ai/config/models.py
- Dimensions: Configurable (768/1536 supported)
- Max input: Model-dependent
- Batch size: 100 texts per request
- Cache embeddings aggressively
```

**Why This Approach**:

- Best price/performance ratio ($0.02 per 1M tokens)
- 768 dimensions balance quality and storage costs
- Native OpenRouter support ensures consistency
- Significantly better than older models at same dimension count

**Implementation Detail**:

```python
# CRITICAL: Always normalize embeddings before storage
# Use L2 normalization for cosine similarity compatibility
# Batch process for efficiency when handling multiple documents
```

### 3. Core Models with Pydantic v2

**Directive**: Define all core models using Pydantic v2 with strict typing and validation.

```python
# ContextDocument model requirements:
class ContextDocument:
    - id: UUID (auto-generated if not provided)
    - content: str (min 50 chars, max 10000 chars)
    - content_hash: str (SHA256 of content for dedup)
    - embeddings: List[float] (exactly 768 dimensions)
    - created_at: datetime (UTC timezone aware)
    - updated_at: datetime (set in storage.update() method implementation)
    - enrichment_count: int (default 0, track iterations)
    - source_type: Enum["poster", "scrape", "manual", "enrichment"]
    - source_refs: List[str] (track data lineage)

    # Validators:
    - Ensure embeddings are normalized (L2 norm = 1)
    - Validate content is meaningful (content.strip() not empty AND len >= 50 chars)
    - Auto-compute content_hash if not provided

# MetadataDocument model requirements:
class MetadataDocument:
    - id: UUID (matches ContextDocument.id for correlation)
    - city: str (required, max 100 chars)
    - venue_name: str (required, max 200 chars)
    - event_date: datetime (required, UTC timezone aware)
    - artist_names: List[str] (required, min 1 artist, max 50 artists)
    - genre: Optional[str] (max 50 chars)
    - ticket_price: Optional[float] (min 0, max 10000)
    - event_type: Optional[Enum["concert", "festival", "dj_set", "open_mic", "other"]]
    - created_at: datetime (UTC timezone aware)
    - updated_at: datetime (auto-update on modification)
    - confidence_scores: Dict[str, float] (field-level confidence from extraction)

    # Validators:
    - Ensure event_date is not in the past (for new events)
    - Validate artist_names are non-empty strings
    - Ensure city and venue_name are properly trimmed
    - Validate confidence_scores are between 0 and 1
```

**Why Pydantic v2**:

- 17x faster than v1 for validation
- Better IDE support with type hints
- Built-in JSON schema generation for API docs
- Seamless FastAPI integration

### 4. Storage Interface Pattern

**Directive**: Implement abstract base classes for all storage operations to enable provider swapping.

```python
# SearchFilterModel definition:
class SearchFilterModel:
    - city: Optional[str] (exact match)
    - venue_name: Optional[str] (exact match)
    - event_date_from: Optional[datetime] (inclusive)
    - event_date_to: Optional[datetime] (inclusive)
    - artist_names_contains: Optional[List[str]] (any match)
    - min_confidence: Optional[float] (0.0 to 1.0)
    - source_type: Optional[str] (exact match)
    - max_results: int = 100 (safety limit)

    # Validators:
    - Ensure date_from <= date_to if both provided
    - Validate min_confidence between 0 and 1
    - Ensure max_results <= 1000

# Define StorageInterface ABC with these methods:
async def store(doc: ContextDocument) -> str
async def retrieve(doc_id: str) -> Optional[ContextDocument]
async def search(embedding: List[float], top_k: int, filters: Optional[SearchFilterModel] = None) -> List[ContextDocument]
async def update(doc_id: str, content: str) -> bool
async def delete(doc_id: str) -> bool
async def bulk_upsert(docs: List[ContextDocument]) -> List[str]

# Implement connection pooling and retry logic:
- Max pool size: 10 connections
- Retry attempts: 3 with exponential backoff
- Circuit breaker: Open after 5 consecutive failures
- Health check: Every 30 seconds
```

**Why This Pattern**:

- Allows testing with mock implementations
- Enables A/B testing different providers
- Simplifies switching between providers
- Isolates provider-specific logic

### 5. LangExtract Configuration

**Directive**: Configure LangExtract for structured metadata extraction with source grounding.

```python
# LangExtract setup:
- Model Selection: Configured in ai/config/models.py based on capability requirements
- Temperature: 0.1 (high precision)
- Confidence threshold: 0.85
- Retry on low confidence: Yes (max 2 attempts)
- Include source grounding: Always
- Timeout: 10 seconds per extraction
- Schema Location: core/schemas/extraction_schema.json

# Schema definition approach:
- Use JSON Schema Draft 7 for field definitions
- Include description for each field
- Specify required vs optional fields
- Define value constraints (min/max, enum, pattern)
- Store schema at: core/schemas/extraction_schema.json
```

**Why LangExtract**:

- Purpose-built for structured extraction
- Provides source grounding out of the box
- Confidence scores enable quality control
- Schema-based approach ensures consistency

### 6. Firestore Collections Setup

**Directive**: Initialize Firestore with lean collections optimized for the hybrid approach.

```python
# Collection structure:
context_contents/
  - Store full text exceeding vector DB limits
  - Partition by month for cost optimization
  - TTL: None (permanent storage)

context_metadata/
  - Indexed fields: city, venue_name, event_date, artist_names
  - Composite indexes: (city, event_date), (venue_name, event_date)
  - Array-contains for artist_names search

cost_logs/
  - Partitioned by day
  - TTL: 90 days
  - Aggregation views for reporting
```

**Why This Structure**:

- Separates concerns (content vs metadata)
- Optimizes for query patterns
- Enables independent scaling
- Simplifies backup strategies

### 7. Configuration Management

**Directive**: Use Pydantic Settings with environment variable loading and validation.

```python
# Settings class requirements:
class Settings(BaseSettings):
    # Required (will fail fast if missing)
    openrouter_api_key: SecretStr
    pinecone_api_key: SecretStr
    pinecone_index_name: str
    pinecone_namespace: str  # Set to: dev, staging, or prod

    # Optional with smart defaults
    vector_dimensions: int = 768
    # Model configuration - see ai/config/models.py

    # Feature flags
    enable_enrichment: bool = True
    enable_deduplication: bool = True

    # Performance tuning
    embedding_batch_size: int = 100
    search_top_k: int = 10
    max_context_length: int = 3200

    class Config:
        env_file = ".env"
        case_sensitive = False

# Validate on startup:
- Check API keys are valid format
- Verify model names exist
- Ensure dimensions match embedding model
- Validate pinecone_namespace is one of: dev, staging, prod
```

**Why Pydantic Settings**:

- Type-safe configuration
- Automatic validation on startup
- Environment variable precedence
- Easy testing with overrides

### 8. Logging Configuration

**Directive**: Implement structured logging with correlation IDs for request tracing.

```python
# Logging setup:
- Use structlog for structured output
- Include correlation_id in every log
- Log levels: DEBUG (dev), INFO (staging), WARNING (prod)
- Rotate logs daily, keep 7 days
- Send ERROR and above to monitoring service

# Required fields in every log:
- timestamp (ISO 8601)
- correlation_id (UUID)
- service_name
- environment
- user_id (if authenticated)
- duration_ms (for operations)
```

**Why Structured Logging**:

- Enables powerful log queries
- Simplifies debugging distributed requests
- Facilitates performance analysis
- Integrates with monitoring tools

## Implementation Checklist

1. **Environment Setup**

   - [ ] Create .env.example with all required variables:
     ```
     OPENROUTER_API_KEY=your_key_here
     PINECONE_API_KEY=your_key_here
     PINECONE_INDEX_NAME=your_index_name
     PINECONE_NAMESPACE=dev  # Options: dev, staging, prod
     ```
   - [ ] Set up development, staging, production configs
   - [ ] Configure secret management (don't commit secrets!)

2. **Pinecone Initialization**

   - [ ] Create index with correct dimensions
   - [ ] Set up namespaces for environments
   - [ ] Configure metadata fields
   - [ ] Test connection and basic operations

3. **Core Models**

   - [ ] Implement ContextDocument with validation
   - [ ] Create MetadataDocument for Firestore
   - [ ] Define extraction schema for LangExtract
   - [ ] Add model serialization methods

4. **Storage Interfaces**

   - [ ] Create abstract base classes
   - [ ] Implement Pinecone adapter
   - [ ] Implement Firestore adapter
   - [ ] Add mock adapters for testing

5. **Configuration**
   - [ ] Set up Pydantic Settings
   - [ ] Implement config validation
   - [ ] Create environment-specific overrides
   - [ ] Add feature flag system

## Testing Requirements

```python
# Minimum test coverage for Phase 1:
- Model validation: 100% coverage
- Storage interfaces: Mock implementations
- Configuration: Test all validation rules
- Connection handling: Test retry logic
- Error cases: Test all failure modes

# Performance benchmarks:
- Embedding generation: < 100ms per text
- Vector storage: < 200ms per document
- Metadata storage: < 50ms per document
```

## Common Pitfalls to Avoid

1. **Don't hardcode dimensions** - Make configurable but validate consistency
2. **Don't skip embedding normalization** - Critical for cosine similarity
3. **Don't ignore connection pooling** - Prevents resource exhaustion
4. **Don't mix environments** - Use namespaces/projects to separate
5. **Don't forget retry logic** - Networks fail, be resilient

## Success Criteria

- ✅ Can store and retrieve a ContextDocument
- ✅ Can generate embeddings for any text
- ✅ Storage interfaces are swappable
- ✅ Configuration validates on startup
- ✅ All connections have health checks
- ✅ Structured logging is operational
- ✅ Can switch between mock and real storage

## Repository Structure for Phase 1

```
de_onderbuik_v3/
│
├── core/                           # [CREATE] Core domain
│   ├── __init__.py
│   ├── models/                    # [CREATE] Data models
│   │   ├── __init__.py
│   │   ├── context.py            # ContextDocument model
│   │   ├── metadata.py           # MetadataDocument model
│   │   └── base.py              # Base model classes
│   ├── interfaces/               # [CREATE] Abstract interfaces
│   │   ├── __init__.py
│   │   ├── storage.py           # StorageInterface ABC
│   │   ├── embedding.py         # EmbeddingInterface ABC
│   │   └── cache.py            # CacheInterface ABC
│   ├── config/                  # [CREATE] Configuration
│   │   ├── __init__.py
│   │   ├── settings.py         # Pydantic Settings
│   │   ├── constants.py        # System constants
│   │   └── logging.py         # Logging configuration
│   └── schemas/                # [CREATE] JSON Schemas
│       ├── __init__.py
│       └── extraction_schema.json  # LangExtract extraction schema
│
├── storage/                     # [CREATE] Storage implementations
│   ├── __init__.py
│   ├── vector/                 # [CREATE] Vector DB adapters
│   │   ├── __init__.py
│   │   ├── pinecone_adapter.py    # Pinecone implementation
│   │   ├── base.py               # Base vector adapter
│   │   └── mock_adapter.py       # Mock for testing
│   ├── document/               # [CREATE] Document storage
│   │   ├── __init__.py
│   │   ├── firestore_adapter.py  # Firestore implementation
│   │   └── mock_adapter.py       # Mock for testing
│   └── embeddings/             # [CREATE] Embedding service
│       ├── __init__.py
│       ├── openrouter_embeddings.py  # OpenRouter implementation
│       └── mock_embeddings.py        # Mock for testing
│
├── scripts/                     # [CREATE] Setup scripts
│   ├── __init__.py
│   ├── init_pinecone.py       # Initialize Pinecone index
│   ├── init_firestore.py      # Set up Firestore collections
│   └── validate_setup.py      # Verify all connections
│
├── tests/                       # [CREATE] Test suite
│   ├── __init__.py
│   ├── unit/                   # [CREATE] Unit tests
│   │   ├── __init__.py
│   │   ├── core/
│   │   │   ├── test_context_model.py
│   │   │   └── test_settings.py
│   │   └── storage/
│   │       ├── test_pinecone_adapter.py
│   │       └── test_firestore_adapter.py
│   └── fixtures/               # [CREATE] Test fixtures
│       ├── __init__.py
│       └── models.py          # Sample model instances
│
├── .env.example                # [CREATE] Environment template
│                                # Must include: OPENROUTER_API_KEY, PINECONE_API_KEY,
│                                # PINECONE_INDEX_NAME, PINECONE_NAMESPACE
├── pyproject.toml             # [CREATE] Poetry dependencies
├── Makefile                   # [CREATE] Common commands
└── README.md                  # [CREATE] Documentation
```

### File Creation Priority

1. **First Priority (Core Foundation)**:

   - `core/models/context.py` - Define ContextDocument
   - `core/models/metadata.py` - Define MetadataDocument
   - `core/models/filters.py` - Define SearchFilterModel
   - `core/interfaces/storage.py` - Define StorageInterface
   - `core/config/settings.py` - Configuration management
   - `core/schemas/extraction_schema.json` - LangExtract schema
   - `.env.example` - Environment variables

2. **Second Priority (Storage)**:

   - `storage/vector/pinecone_adapter.py` - Vector storage
   - `storage/document/firestore_adapter.py` - Document storage
   - `storage/embeddings/openrouter_embeddings.py` - Embeddings

3. **Third Priority (Testing & Scripts)**:
   - `scripts/init_pinecone.py` - Database setup
   - `tests/unit/core/test_context_model.py` - Model tests
   - `storage/vector/mock_adapter.py` - Mock implementations

## Next Phase Dependencies

Phase 2 will require:

- Working vector storage for contexts
- Validated extraction schema
- Embedding generation pipeline
- Firestore metadata storage

Ensure all Phase 1 components are fully tested before proceeding to Phase 2.
