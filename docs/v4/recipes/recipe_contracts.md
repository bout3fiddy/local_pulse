# Recipe 0: Contracts & Core Models

## Philosophy: Build the Steel Frame First

This recipe establishes the **contracts** and **data models** that form the steel frame of our system. No implementation, no external dependencies—just the interfaces and types that define how every component will communicate.

Following the **"Build Pyramids, Not Jenga Towers"** principle, these contracts form the wide, stable foundation. Every contract is an unbreakable promise that allows internal implementations to evolve without affecting the system.

## Core Principles

### 1. Expose Intent, Hide Mechanism

Each contract describes WHAT, never HOW. Implementation details are trapped behind clear boundaries.

### 2. No Single Point of Failure

Every contract includes fallback strategies and graceful degradation paths.

### 3. Dependencies are Liabilities

External dependencies are isolated behind contracts to minimize blast radius.

### 4. Operational Clarity is a Feature

Every contract includes observability, health checks, and cost tracking.

### 5. Small Files, Clear Documentation

- **No file exceeds 300 lines** of code (excluding documentation and tests)
- **Every file starts with comprehensive documentation** that serves as a contract with maintainers
- **One file, one purpose** - when complexity grows, split into focused components
- **LLM-friendly structure** - documentation that allows AI to understand without reading all code

---

## File Documentation & Size Guidelines

### Maximum File Size: 300 Lines

When a file approaches 300 lines, it must be split. Here's how:

**BEFORE (single large file):**

```python
# search/hybrid.py - 450 lines ❌ TOO LARGE
class PineconeSearch: ...     # 150 lines
class FirestoreSearch: ...     # 120 lines
class ResultFusion: ...        # 80 lines
class HybridSearchEngine: ...  # 100 lines
```

**AFTER (multiple focused files):**

```python
# search/semantic.py - 150 lines ✅
class PineconeSearch: ...

# search/structured.py - 120 lines ✅
class FirestoreSearch: ...

# search/fusion.py - 80 lines ✅
class ResultFusion: ...

# search/hybrid.py - 100 lines ✅
class HybridSearchEngine: ...
```

### Documentation Template

Every file in this system MUST begin with comprehensive documentation:

```python
# core/contracts/search.py

"""
Search system contracts - the backbone of event discovery.

PURPOSE:
    Defines the abstract contracts for all search operations in De Onderbuik.
    This file establishes the unbreakable interface between search consumers
    and the hybrid search implementation (Pinecone + Firestore).

CRITICAL COMPONENTS:
    - SearchEngine: Abstract base for all search implementations
    - SearchQuery: Normalized input contract for all queries
    - SearchResult: Individual result with scoring and metadata
    - SearchResponse: Complete response with resilience metadata
    - SearchStatus: Enum for graceful degradation states

NAVIGATION:
    1. Start with SearchStatus enum to understand failure modes
    2. Read SearchQuery to see all possible search inputs
    3. Study SearchResult for output format
    4. Review SearchResponse for complete operation metadata
    5. Finally, examine SearchEngine for the main contract

DESIGN DECISIONS:
    - Chose dataclasses over Pydantic for search contracts (faster instantiation)
    - Score normalization (0-1) enforced to enable cross-backend fusion
    - Parallel search is implicit in contract (implementation detail)
    - Graceful degradation built into SearchStatus enum
    - Correlation IDs required for distributed tracing

DEPENDENCIES:
    - Used by: api/routes/seeker.py, response/orchestrator.py
    - Depends on: Nothing (pure contract)
    - Implemented by: search/hybrid.py

EXAMPLE:
    query = SearchQuery(
        text="jazz tonight",
        filters={"city": "Utrecht"},
        top_k=10,
        correlation_id="req-123"
    )
    response = await search_engine.search(query)
    if response.is_degraded:
        logger.warning(f"Search degraded: {response.sources_failed}")
"""

from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional, Union
from dataclasses import dataclass
from enum import Enum

class SearchStatus(Enum):
    """Search operation status for graceful degradation."""
    SUCCESS = "success"
    PARTIAL_FAILURE = "partial_failure"  # Some sources failed
    TOTAL_FAILURE = "total_failure"
    TIMEOUT = "timeout"

@dataclass
class SearchQuery:
    """Normalized search query contract."""
    text: Optional[str] = None
    filters: Optional[Dict[str, Any]] = None
    embeddings: Optional[List[float]] = None
    top_k: int = 10
    timeout_seconds: float = 5.0
    correlation_id: str = ""  # For tracing

@dataclass
class SearchResult:
    """Individual search result contract."""
    id: str
    content: str
    score: float
    metadata: Dict[str, Any]
    source: str  # Which search backend provided this

    def __post_init__(self):
        # Validate score range
        if not 0 <= self.score <= 1.0:
            raise ValueError(f"Score must be 0-1, got {self.score}")

@dataclass
class SearchResponse:
    """Complete search response with resilience metadata."""
    results: List[SearchResult]
    status: SearchStatus
    sources_used: List[str]  # Which backends succeeded
    sources_failed: List[str]  # Which backends failed
    total_latency_ms: float
    correlation_id: str

    @property
    def is_degraded(self) -> bool:
        """True if search succeeded but with reduced functionality."""
        return self.status == SearchStatus.PARTIAL_FAILURE

class SearchEngine(ABC):
    """Abstract search engine contract."""

    @abstractmethod
    async def search(self, query: SearchQuery) -> SearchResponse:
        """
        Execute search with graceful degradation.

        MUST NOT raise exceptions for individual backend failures.
        MUST return partial results if any backend succeeds.
        MUST include observability metadata.
        """
        pass

    @abstractmethod
    async def health_check(self) -> Dict[str, str]:
        """
        Check health of all search backends.

        Returns: {"backend_name": "healthy|degraded|unhealthy"}
        """
        pass
```

## 2. Classification Contracts

```python
# core/contracts/classification.py

"""
Query classification contracts - routing before expensive operations.
"""

from abc import ABC, abstractmethod
from typing import Dict, Any, Optional
from dataclasses import dataclass
from enum import Enum

class QueryComplexity(Enum):
    """Query complexity determines processing path."""
    GREETING = "greeting"          # No database needed
    SIMPLE_STRUCTURED = "simple"   # Firestore only
    COMPLEX_SEMANTIC = "complex"   # Both databases
    UNKNOWN = "unknown"            # Fallback to complex

@dataclass
class ClassificationResult:
    """Query classification with extracted parameters."""
    complexity: QueryComplexity
    extracted_params: Dict[str, Any]
    confidence: float
    cache_key: str
    requires_pinecone: bool
    requires_firestore: bool
    estimated_cost_usd: float

    def __post_init__(self):
        if not 0 <= self.confidence <= 1.0:
            raise ValueError(f"Confidence must be 0-1, got {self.confidence}")

class QueryClassifier(ABC):
    """Abstract query classifier contract."""

    @abstractmethod
    def classify(self, query: str, correlation_id: str = "") -> ClassificationResult:
        """
        Classify query complexity in microseconds.

        MUST be synchronous and fast (<1ms).
        MUST NOT make external API calls.
        MUST provide deterministic cache keys.
        """
        pass
```

## 3. Extraction Contracts

```python
# core/contracts/extraction.py

"""
Content extraction contracts - structured data from unstructured input.
"""

from abc import ABC, abstractmethod
from typing import Union, List, Dict, Any, Optional
from dataclasses import dataclass
from enum import Enum

class ExtractionMode(Enum):
    """Extraction mode determines processing strategy."""
    POSTER_VISION = "poster_vision"    # Image processing
    TEXT_SEMANTIC = "text_semantic"    # Text processing
    CHAT_CONTEXT = "chat_context"      # Conversational enrichment

class ExtractionStatus(Enum):
    """Extraction operation status."""
    SUCCESS = "success"
    PARTIAL_SUCCESS = "partial"        # Some data extracted
    FAILED = "failed"
    MODEL_UNAVAILABLE = "model_down"   # Fallback needed

@dataclass
class ExtractionResult:
    """Structured extraction result."""
    # Core event data
    event_name: Optional[str] = None
    venue_name: Optional[str] = None
    date: Optional[str] = None  # ISO format
    time: Optional[str] = None  # HH:MM format
    description: Optional[str] = None

    # Semantic data
    narrative: Optional[str] = None      # For Pinecone
    embeddings: Optional[List[float]] = None

    # Structured data
    metadata: Dict[str, Any] = None      # For Firestore
    search_filters: Dict[str, Any] = None

    # Operation metadata
    status: ExtractionStatus = ExtractionStatus.FAILED
    confidence: float = 0.0
    processing_time_ms: float = 0.0
    model_used: Optional[str] = None
    fallback_used: bool = False

    def __post_init__(self):
        if self.metadata is None:
            self.metadata = {}
        if self.search_filters is None:
            self.search_filters = {}

class ContentExtractor(ABC):
    """Abstract content extractor contract."""

    @abstractmethod
    async def extract(
        self,
        content: Union[str, bytes],
        mode: ExtractionMode,
        correlation_id: str = ""
    ) -> ExtractionResult:
        """
        Extract structured data with fallback handling.

        MUST handle model failures gracefully.
        MUST return partial results when possible.
        MUST normalize all text to English.
        """
        pass

    @abstractmethod
    async def health_check(self) -> Dict[str, str]:
        """Check health of extraction models."""
        pass
```

## 4. Response Generation Contracts

```python
# core/contracts/response.py

"""
Response generation contracts - from search results to user responses.
"""

from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional
from dataclasses import dataclass
from enum import Enum

class ResponseMode(Enum):
    """Response generation mode."""
    TEMPLATE = "template"      # Simple template-based
    GENERATED = "generated"    # LLM-generated
    FALLBACK = "fallback"      # Error/degraded response

@dataclass
class ResponseContext:
    """Context for response generation."""
    original_query: str
    search_results: List['SearchResult']
    classification: 'ClassificationResult'
    user_language: str = "en"
    correlation_id: str = ""

@dataclass
class GeneratedResponse:
    """Generated response with metadata."""
    text: str
    mode: ResponseMode
    sources_count: int
    confidence: float
    generation_time_ms: float
    cost_usd: float
    fallback_used: bool = False

    def __post_init__(self):
        if not self.text.strip():
            raise ValueError("Response text cannot be empty")

class ResponseGenerator(ABC):
    """Abstract response generator contract."""

    @abstractmethod
    async def generate(
        self,
        context: ResponseContext
    ) -> GeneratedResponse:
        """
        Generate user response with fallback handling.

        MUST provide fallback for model failures.
        MUST handle empty search results gracefully.
        MUST respect user language preference.
        """
        pass
```

## 5. Translation Contracts

```python
# core/contracts/translation.py

"""
Translation contracts - multilingual support with fallbacks.
"""

from abc import ABC, abstractmethod
from typing import Optional
from dataclasses import dataclass
from enum import Enum

class TranslationStatus(Enum):
    """Translation operation status."""
    SUCCESS = "success"
    CACHED = "cached"
    FALLBACK = "fallback"      # Using simpler model
    DISABLED = "disabled"      # Translation unavailable
    FAILED = "failed"

@dataclass
class TranslationResult:
    """Translation result with metadata."""
    original_text: str
    original_language: str
    translated_text: str
    target_language: str
    status: TranslationStatus
    confidence: float
    processing_time_ms: float
    needs_back_translation: bool

    def __post_init__(self):
        if not 0 <= self.confidence <= 1.0:
            raise ValueError(f"Confidence must be 0-1, got {self.confidence}")

class TranslationService(ABC):
    """Abstract translation service contract."""

    @abstractmethod
    async def translate_to_english(
        self,
        text: str,
        correlation_id: str = ""
    ) -> TranslationResult:
        """
        Translate input to English for processing.

        MUST handle model failures with graceful degradation.
        MUST cache results to reduce costs.
        MUST detect English input and pass through.
        """
        pass

    @abstractmethod
    async def translate_response(
        self,
        text: str,
        target_language: str,
        correlation_id: str = ""
    ) -> TranslationResult:
        """
        Translate response back to user language.

        MUST handle model failures by returning English.
        MUST preserve proper nouns and technical terms.
        """
        pass

    @abstractmethod
    async def health_check(self) -> Dict[str, str]:
        """Check translation service health."""
        pass
```

## 6. Core Data Models

```python
# core/models/events.py

"""
Core event data models - the single source of truth.
"""

from pydantic import BaseModel, Field, validator
from typing import List, Dict, Any, Optional
from datetime import datetime, date, time
from enum import Enum

class EventStatus(str, Enum):
    """Event lifecycle status."""
    DRAFT = "draft"
    PUBLISHED = "published"
    CANCELLED = "cancelled"
    COMPLETED = "completed"

class PriceInfo(BaseModel):
    """Event pricing information."""
    amount: float = Field(ge=0, description="Price amount")
    currency: str = Field(default="EUR", regex=r"^[A-Z]{3}$")
    description: Optional[str] = Field(None, max_length=200)

    @validator('amount')
    def validate_reasonable_price(cls, v):
        if v > 1000:  # Sanity check
            raise ValueError("Price seems unreasonably high")
        return v

class VenueInfo(BaseModel):
    """Venue information."""
    name: str = Field(..., min_length=1, max_length=200)
    address: Optional[str] = Field(None, max_length=500)
    city: Optional[str] = Field(None, max_length=100)
    coordinates: Optional[Dict[str, float]] = None
    capacity: Optional[int] = Field(None, gt=0)

    @validator('coordinates')
    def validate_coordinates(cls, v):
        if v and ('lat' not in v or 'lon' not in v):
            raise ValueError("Coordinates must have 'lat' and 'lon' keys")
        return v

class EventModel(BaseModel):
    """Complete event data model."""
    # Identity
    id: str = Field(..., min_length=1)
    event_name: str = Field(..., min_length=1, max_length=200)
    status: EventStatus = EventStatus.DRAFT

    # Timing
    date: date
    time: Optional[time] = None

    # Content
    description: Optional[str] = Field(None, max_length=2000)
    narrative: Optional[str] = Field(None, max_length=5000)  # For semantic search

    # Venue and pricing
    venue: VenueInfo
    price: Optional[PriceInfo] = None

    # Categorization
    genre: Optional[str] = Field(None, max_length=50)
    artists: List[str] = Field(default_factory=list)
    tags: List[str] = Field(default_factory=list)

    # Metadata
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)
    source: str = Field(default="unknown")  # organizer, scraper, etc.

    # Accessibility and features
    accessibility_features: List[str] = Field(default_factory=list)
    age_restriction: Optional[str] = None
    special_features: List[str] = Field(default_factory=list)

    class Config:
        """Pydantic configuration."""
        use_enum_values = True
        validate_assignment = True

    @validator('artists', 'tags', 'accessibility_features', 'special_features')
    def limit_list_size(cls, v):
        if len(v) > 20:  # Reasonable limit
            raise ValueError("Too many items in list")
        return v
```

## 7. Configuration Contracts

```python
# core/contracts/config.py

"""
Configuration contracts - centralized settings with validation.
"""

from pydantic import BaseSettings, Field, validator
from typing import Optional, Dict, Any
import os

class DatabaseConfig(BaseSettings):
    """Database configuration with fallbacks."""

    # Pinecone (semantic search)
    pinecone_api_key: str = Field(..., env="PINECONE_API_KEY")
    pinecone_index: str = Field(default="events-v4")
    pinecone_environment: str = Field(default="us-west1-gcp")
    pinecone_timeout: float = Field(default=5.0, gt=0)

    # Firestore (structured data)
    gcp_project: str = Field(..., env="GCP_PROJECT")
    firestore_timeout: float = Field(default=3.0, gt=0)

    # Redis (caching and sessions)
    redis_url: str = Field(default="redis://localhost:6379")
    redis_timeout: float = Field(default=1.0, gt=0)

class ModelConfig(BaseSettings):
    """AI model configuration with fallbacks."""

    # Primary models
    openrouter_api_key: str = Field(..., env="OPENROUTER_API_KEY")
    extraction_model: str = Field(default="google/gemini-2.5-flash")
    translation_model: str = Field(default="google/gemini-2.5-flash")
    embedding_model: str = Field(default="text-embedding-3-small")

    # Fallback models (cheaper/faster)
    fallback_extraction_model: str = Field(default="google/gemini-flash")
    fallback_translation_model: str = Field(default="google/gemini-flash")

    # Timeouts and limits
    model_timeout: float = Field(default=10.0, gt=0)
    max_tokens_per_request: int = Field(default=4000, gt=0)
    max_requests_per_minute: int = Field(default=100, gt=0)

class PerformanceConfig(BaseSettings):
    """Performance and resilience configuration."""

    # Circuit breaker settings
    failure_threshold: int = Field(default=5, gt=0)
    recovery_timeout: int = Field(default=60, gt=0)

    # Cache settings
    cache_ttl_seconds: int = Field(default=1800, gt=0)
    max_cache_size_mb: int = Field(default=100, gt=0)

    # Request limits
    max_concurrent_requests: int = Field(default=100, gt=0)
    request_timeout: float = Field(default=30.0, gt=0)

    # Cost controls
    max_cost_per_hour: float = Field(default=10.0, gt=0)
    cost_alert_threshold: float = Field(default=5.0, gt=0)

class SystemConfig(BaseSettings):
    """Complete system configuration."""

    database: DatabaseConfig = DatabaseConfig()
    models: ModelConfig = ModelConfig()
    performance: PerformanceConfig = PerformanceConfig()

    # Environment
    environment: str = Field(default="development")
    debug: bool = Field(default=False)

    class Config:
        env_file = ".env"
        case_sensitive = False
```

## 8. Cache Contracts

```python
# core/contracts/cache.py

"""
Multi-level cache contracts - speed without sacrificing consistency.
"""

from abc import ABC, abstractmethod
from typing import Any, Optional, Dict, List
from dataclasses import dataclass
from enum import Enum
from datetime import timedelta

class CacheLevel(Enum):
    """Cache hierarchy levels."""
    L1_MEMORY = "memory"      # <1ms, process-local
    L2_REDIS = "redis"        # 1-5ms, distributed
    L3_FIRESTORE = "firestore"  # 10-50ms, persistent

@dataclass
class CacheEntry:
    """Cache entry with metadata."""
    key: str
    value: Any
    level: CacheLevel
    ttl_seconds: int
    created_at: float
    access_count: int = 0
    last_accessed: float = 0
    cost_usd: float = 0.0  # Cost saved by cache hit

    @property
    def is_hot(self) -> bool:
        """Hot data should be promoted to faster cache."""
        return self.access_count > 10

class CacheStrategy(ABC):
    """Abstract cache strategy contract."""

    @abstractmethod
    async def get(
        self,
        key: str,
        correlation_id: str = ""
    ) -> Optional[CacheEntry]:
        """
        Get from cache with automatic promotion.

        MUST check all levels in order (L1 → L2 → L3).
        MUST promote hot entries to faster levels.
        MUST track access patterns for optimization.
        """
        pass

    @abstractmethod
    async def set(
        self,
        key: str,
        value: Any,
        ttl: timedelta,
        correlation_id: str = ""
    ) -> None:
        """
        Set in appropriate cache level.

        MUST determine optimal level based on data size.
        MUST handle serialization transparently.
        MUST NOT block on write (fire-and-forget).
        """
        pass

    @abstractmethod
    async def invalidate(
        self,
        pattern: str,
        correlation_id: str = ""
    ) -> int:
        """
        Invalidate entries matching pattern.

        Returns: Number of entries invalidated.
        """
        pass

    @abstractmethod
    async def get_stats(self) -> Dict[str, Any]:
        """
        Get cache statistics for monitoring.

        Returns: Hit rates, memory usage, cost savings.
        """
        pass
```

## 9. Queue & Worker Contracts

```python
# core/contracts/queue.py

"""
Queue and worker contracts - reliable async processing.
"""

from abc import ABC, abstractmethod
from typing import Any, Dict, Optional, List, Callable
from dataclasses import dataclass, field
from enum import Enum
from datetime import datetime

class JobStatus(Enum):
    """Job processing status."""
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    RETRYING = "retrying"
    DEAD_LETTER = "dead_letter"

class JobPriority(Enum):
    """Job priority for queue ordering."""
    LOW = 0
    NORMAL = 1
    HIGH = 2
    CRITICAL = 3

@dataclass
class Job:
    """Queued job with metadata."""
    id: str
    type: str  # "poster_ingestion", "enrichment", etc.
    payload: Dict[str, Any]
    status: JobStatus
    priority: JobPriority
    correlation_id: str

    # Retry logic
    retry_count: int = 0
    max_retries: int = 3

    # Timing
    created_at: datetime = field(default_factory=datetime.now)
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None

    # Cost tracking
    estimated_cost_usd: float = 0.0
    actual_cost_usd: float = 0.0

    # Error handling
    error_message: Optional[str] = None

    @property
    def can_retry(self) -> bool:
        """Check if job can be retried."""
        return self.retry_count < self.max_retries

class QueueService(ABC):
    """Abstract queue service contract."""

    @abstractmethod
    async def enqueue(
        self,
        job_type: str,
        payload: Dict[str, Any],
        priority: JobPriority = JobPriority.NORMAL,
        correlation_id: str = ""
    ) -> Job:
        """
        Add job to queue.

        MUST be non-blocking.
        MUST return immediately with job ID.
        MUST handle serialization.
        """
        pass

    @abstractmethod
    async def dequeue(
        self,
        worker_id: str,
        job_types: List[str]
    ) -> Optional[Job]:
        """
        Get next job for processing.

        MUST respect priority ordering.
        MUST mark job as processing atomically.
        MUST handle worker failures (timeout-based release).
        """
        pass

    @abstractmethod
    async def complete(
        self,
        job_id: str,
        result: Any,
        actual_cost_usd: float = 0.0
    ) -> None:
        """Mark job as completed with result."""
        pass

    @abstractmethod
    async def fail(
        self,
        job_id: str,
        error: str,
        retry: bool = True
    ) -> None:
        """
        Mark job as failed.

        MUST handle retry logic if retry=True.
        MUST move to dead letter queue after max retries.
        """
        pass

class Worker(ABC):
    """Abstract worker contract."""

    @abstractmethod
    async def process(
        self,
        job: Job
    ) -> Any:
        """
        Process a single job.

        MUST be idempotent (safe to retry).
        MUST track costs.
        MUST handle partial failures gracefully.
        """
        pass

    @abstractmethod
    async def health_check(self) -> Dict[str, str]:
        """Check worker health and capacity."""
        pass
```

## 10. Enrichment Contracts

```python
# core/contracts/enrichment.py

"""
Enrichment contracts - dual-path cost-optimized enhancement.
"""

from abc import ABC, abstractmethod
from typing import Dict, Any, Optional, List
from dataclasses import dataclass, field
from enum import Enum

class EnrichmentSource(Enum):
    """Enrichment data sources by cost."""
    CACHE = "cache"              # $0
    GOOGLE_KG = "google_kg"      # $0 (free tier)
    GOOGLE_PLACES = "google_places"  # $0.017/request
    TAVILY = "tavily"            # $0.008/credit

    @property
    def cost_usd(self) -> float:
        """Cost per request."""
        costs = {
            self.CACHE: 0.0,
            self.GOOGLE_KG: 0.0,
            self.GOOGLE_PLACES: 0.017,
            self.TAVILY: 0.008
        }
        return costs[self]

@dataclass
class EnrichmentRequest:
    """Request for entity enrichment."""
    entity_name: str
    entity_type: str  # "venue", "artist", "genre"
    context: Optional[str] = None  # Additional context
    max_cost_usd: float = 0.05  # Cost limit
    required_fields: List[str] = field(default_factory=list)
    correlation_id: str = ""

@dataclass
class EnrichmentResult:
    """Enriched entity data."""
    entity_name: str
    entity_type: str
    enriched_data: Dict[str, Any]
    source: EnrichmentSource
    confidence: float
    cost_usd: float
    processing_time_ms: float
    cached: bool = False
    fallback_used: bool = False

    def __post_init__(self):
        if not 0 <= self.confidence <= 1.0:
            raise ValueError(f"Confidence must be 0-1, got {self.confidence}")

class EnrichmentService(ABC):
    """Abstract enrichment service with cost optimization."""

    @abstractmethod
    async def enrich(
        self,
        request: EnrichmentRequest
    ) -> EnrichmentResult:
        """
        Enrich entity with tiered approach.

        MUST try free sources first (cache, Google KG).
        MUST respect max_cost_usd limit.
        MUST cache results for reuse.
        MUST track costs accurately.
        """
        pass

    @abstractmethod
    async def batch_enrich(
        self,
        requests: List[EnrichmentRequest]
    ) -> List[EnrichmentResult]:
        """
        Batch enrichment for efficiency.

        MUST deduplicate requests.
        MUST use batch APIs where available.
        MUST process in parallel where possible.
        """
        pass

    @abstractmethod
    async def get_cost_report(
        self,
        time_window_hours: int = 24
    ) -> Dict[str, Any]:
        """
        Get enrichment cost report.

        Returns: Costs by source, cache hit rates, savings.
        """
        pass
```

## 11. Circuit Breaker & Resilience Contracts

```python
# core/contracts/resilience.py

"""
Resilience contracts - circuit breakers and fallback strategies.
"""

from abc import ABC, abstractmethod
from typing import Callable, Any, Optional, Dict, TypeVar, Awaitable
from dataclasses import dataclass
from enum import Enum
from datetime import datetime, timedelta

T = TypeVar('T')

class CircuitState(Enum):
    """Circuit breaker states."""
    CLOSED = "closed"      # Normal operation
    OPEN = "open"          # Failing, reject requests
    HALF_OPEN = "half_open"  # Testing recovery

@dataclass
class CircuitBreakerConfig:
    """Circuit breaker configuration."""
    failure_threshold: int = 5  # Failures before opening
    recovery_timeout: int = 60  # Seconds before half-open
    success_threshold: int = 3  # Successes to close from half-open

@dataclass
class CircuitBreakerStatus:
    """Current circuit breaker state."""
    state: CircuitState
    failure_count: int
    success_count: int
    last_failure_time: Optional[datetime]
    last_state_change: datetime
    total_requests: int
    total_failures: int

    @property
    def error_rate(self) -> float:
        """Calculate error rate."""
        if self.total_requests == 0:
            return 0.0
        return self.total_failures / self.total_requests

class CircuitBreaker(ABC):
    """Abstract circuit breaker contract."""

    @abstractmethod
    async def call(
        self,
        func: Callable[..., Awaitable[T]],
        fallback: Optional[Callable[..., Awaitable[T]]] = None,
        correlation_id: str = "",
        *args,
        **kwargs
    ) -> T:
        """
        Execute function with circuit breaker protection.

        MUST check circuit state before execution.
        MUST track failures and successes.
        MUST use fallback when circuit is open.
        MUST transition states according to thresholds.
        """
        pass

    @abstractmethod
    def get_status(self) -> CircuitBreakerStatus:
        """Get current circuit state for monitoring."""
        pass

    @abstractmethod
    def reset(self) -> None:
        """Manually reset circuit breaker."""
        pass

class RateLimiter(ABC):
    """Abstract rate limiter contract."""

    @abstractmethod
    async def check_and_consume(
        self,
        key: str,  # User ID, IP, or session
        cost: int = 1,
        correlation_id: str = ""
    ) -> bool:
        """
        Check if request is allowed and consume tokens.

        MUST be atomic (check and consume in one operation).
        MUST handle distributed environments (Redis-based).
        MUST track by multiple keys (user, IP, global).

        Returns: True if allowed, False if rate limited.
        """
        pass

    @abstractmethod
    async def get_remaining(
        self,
        key: str
    ) -> Dict[str, Any]:
        """
        Get remaining quota.

        Returns: {
            "remaining": int,
            "reset_at": datetime,
            "limit": int
        }
        """
        pass
```

## 12. Monitoring & Observability Contracts

```python
# core/contracts/monitoring.py

"""
Monitoring contracts - operational clarity as a feature.
"""

from abc import ABC, abstractmethod
from typing import Dict, Any, Optional, List
from dataclasses import dataclass, field
from enum import Enum
from datetime import datetime

class MetricType(Enum):
    """Types of metrics to track."""
    COUNTER = "counter"      # Monotonic increase
    GAUGE = "gauge"          # Point-in-time value
    HISTOGRAM = "histogram"  # Distribution of values
    SUMMARY = "summary"      # Statistical summary

@dataclass
class Metric:
    """Individual metric data point."""
    name: str
    type: MetricType
    value: float
    labels: Dict[str, str]  # e.g., {"service": "search", "status": "success"}
    timestamp: datetime = field(default_factory=datetime.now)

@dataclass
class HealthStatus:
    """Component health status."""
    component: str
    status: str  # "healthy", "degraded", "unhealthy"
    latency_ms: float
    error_rate: float
    details: Dict[str, Any]
    checked_at: datetime = field(default_factory=datetime.now)

    @property
    def is_healthy(self) -> bool:
        return self.status == "healthy"

class MetricsCollector(ABC):
    """Abstract metrics collection contract."""

    @abstractmethod
    def record(
        self,
        metric: Metric
    ) -> None:
        """
        Record a metric.

        MUST be non-blocking.
        MUST handle high volume (10k+ per second).
        MUST support Prometheus format.
        """
        pass

    @abstractmethod
    def increment(
        self,
        name: str,
        labels: Dict[str, str] = None,
        value: float = 1.0
    ) -> None:
        """Increment a counter metric."""
        pass

    @abstractmethod
    def observe(
        self,
        name: str,
        value: float,
        labels: Dict[str, str] = None
    ) -> None:
        """Observe a value for histogram/summary."""
        pass

class CostTracker(ABC):
    """Abstract cost tracking contract."""

    @abstractmethod
    def track_operation(
        self,
        operation: str,
        cost_usd: float,
        correlation_id: str = "",
        metadata: Dict[str, Any] = None
    ) -> None:
        """
        Track cost of an operation.

        MUST aggregate by operation type.
        MUST support real-time alerting.
        MUST maintain hourly/daily rollups.
        """
        pass

    @abstractmethod
    async def get_cost_summary(
        self,
        time_window_hours: int = 24
    ) -> Dict[str, Any]:
        """
        Get cost summary.

        Returns: {
            "total": float,
            "by_operation": Dict[str, float],
            "by_hour": List[float],
            "projection_daily": float
        }
        """
        pass

    @abstractmethod
    async def check_budget(
        self,
        operation: str,
        estimated_cost: float
    ) -> bool:
        """
        Check if operation is within budget.

        MUST check hourly and daily limits.
        MUST consider current burn rate.

        Returns: True if within budget.
        """
        pass
```

## 13. Session Management Contracts

```python
# core/contracts/session.py

"""
Session management contracts - stateful user interactions.
"""

from abc import ABC, abstractmethod
from typing import Dict, Any, Optional, List
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum

class SessionState(Enum):
    """Session lifecycle states."""
    ACTIVE = "active"
    IDLE = "idle"
    EXPIRED = "expired"
    TERMINATED = "terminated"

@dataclass
class SessionContext:
    """User session context."""
    session_id: str
    user_id: Optional[str]  # May be anonymous
    state: SessionState

    # Language preference
    detected_language: str = "en"
    preferred_language: str = "en"

    # Conversation history
    message_count: int = 0
    query_history: List[str] = field(default_factory=list)

    # Cost tracking
    total_cost_usd: float = 0.0
    remaining_budget_usd: float = 10.0  # Daily limit

    # Timing
    created_at: datetime = field(default_factory=datetime.now)
    last_activity: datetime = field(default_factory=datetime.now)
    ttl_seconds: int = 1800  # 30 minutes

    @property
    def is_expired(self) -> bool:
        """Check if session has expired."""
        elapsed = (datetime.now() - self.last_activity).seconds
        return elapsed > self.ttl_seconds

    @property
    def can_process(self) -> bool:
        """Check if session can process more requests."""
        return (
            self.state == SessionState.ACTIVE and
            self.remaining_budget_usd > 0 and
            not self.is_expired
        )

class SessionManager(ABC):
    """Abstract session management contract."""

    @abstractmethod
    async def create_session(
        self,
        user_id: Optional[str] = None,
        detected_language: str = "en"
    ) -> SessionContext:
        """
        Create new session.

        MUST generate secure session ID.
        MUST initialize with appropriate defaults.
        MUST store in fast cache (Redis).
        """
        pass

    @abstractmethod
    async def get_session(
        self,
        session_id: str
    ) -> Optional[SessionContext]:
        """
        Retrieve session by ID.

        MUST check expiration.
        MUST update last_activity on access.
        MUST handle missing sessions gracefully.
        """
        pass

    @abstractmethod
    async def update_session(
        self,
        session_id: str,
        updates: Dict[str, Any]
    ) -> SessionContext:
        """
        Update session state.

        MUST be atomic.
        MUST validate budget constraints.
        MUST track costs accurately.
        """
        pass

    @abstractmethod
    async def terminate_session(
        self,
        session_id: str,
        reason: str = "user_logout"
    ) -> None:
        """
        Terminate session explicitly.

        MUST clean up resources.
        MUST preserve audit log.
        """
        pass
```

## 14. Prompt Contracts

```python
# core/contracts/prompts.py

"""
Prompt contracts - prompts as public interface contracts.

Following the principle that "Prompts are Public Contracts",
all LLM prompts are defined here as the critical interface
between our system and AI models.
"""

from abc import ABC, abstractmethod
from typing import Dict, Any, Optional, List
from dataclasses import dataclass
from enum import Enum

class PromptPurpose(Enum):
    """Purpose of the prompt in the system."""
    EXTRACTION = "extraction"          # Extract structured data
    CLASSIFICATION = "classification"  # Classify queries
    GENERATION = "generation"          # Generate responses
    TRANSLATION = "translation"        # Translate text
    ENRICHMENT = "enrichment"         # Enrich entities

@dataclass
class PromptTemplate:
    """
    Prompt template as a contract.

    Prompts MUST be at file top in implementation.
    Prompts MUST be auditable and versioned.
    Prompts MUST include expected input/output format.
    """
    name: str
    purpose: PromptPurpose
    template: str
    input_schema: Dict[str, Any]  # Expected input format
    output_schema: Dict[str, Any]  # Expected output format
    model_requirements: Dict[str, Any]  # Min model capabilities
    version: str = "1.0.0"

    def format(self, **kwargs) -> str:
        """Format template with provided values."""
        return self.template.format(**kwargs)

class PromptRegistry(ABC):
    """Registry for all system prompts."""

    @abstractmethod
    def register(
        self,
        prompt: PromptTemplate
    ) -> None:
        """Register a prompt template."""
        pass

    @abstractmethod
    def get(
        self,
        name: str,
        version: Optional[str] = None
    ) -> PromptTemplate:
        """Get prompt by name and optional version."""
        pass

    @abstractmethod
    def list_prompts(
        self,
        purpose: Optional[PromptPurpose] = None
    ) -> List[PromptTemplate]:
        """List all prompts, optionally filtered by purpose."""
        pass

# Example prompt definitions (would be in separate files)

QUERY_CLASSIFIER_PROMPT = PromptTemplate(
    name="query_classifier",
    purpose=PromptPurpose.CLASSIFICATION,
    template="""
    Classify the following query into one of these categories:
    - GREETING: Simple greeting or small talk
    - SIMPLE_STRUCTURED: Query with clear date/location/venue
    - COMPLEX_SEMANTIC: Abstract query about vibes/feelings

    Query: {query}

    Respond with only the category name.
    """,
    input_schema={"query": "string"},
    output_schema={"category": "enum[GREETING,SIMPLE_STRUCTURED,COMPLEX_SEMANTIC]"},
    model_requirements={"min_context": 4000, "function_calling": False}
)

EVENT_EXTRACTOR_PROMPT = PromptTemplate(
    name="event_extractor",
    purpose=PromptPurpose.EXTRACTION,
    template="""
    Extract event information from this poster text.

    Text: {poster_text}

    Extract:
    - Event name
    - Venue
    - Date (ISO format)
    - Time (HH:MM format)
    - Price (number or 'free')
    - Description (1-2 sentences)

    Respond in JSON format.
    """,
    input_schema={"poster_text": "string"},
    output_schema={
        "event_name": "string",
        "venue": "string",
        "date": "string (ISO)",
        "time": "string (HH:MM)",
        "price": "number|string",
        "description": "string"
    },
    model_requirements={"min_context": 8000, "function_calling": True}
)
```

---

## Success Criteria

### Core Contract Coverage

✅ **All interfaces defined** - 14 contract modules covering every system component  
✅ **No missing pieces** - Search, Classification, Extraction, Response, Translation, Core Models, Configuration, Cache, Queue, Enrichment, Resilience, Monitoring, Session, and Prompts

### Resilience Built-In

✅ **Error conditions explicit** - Every failure mode has a defined response  
✅ **Fallback strategies** - No single point of failure in any contract  
✅ **Circuit breakers** - Protection against cascade failures  
✅ **Graceful degradation** - System continues with reduced functionality

### Operational Excellence

✅ **Observability required** - Every contract includes correlation IDs and health checks  
✅ **Cost tracking** - Every operation tracks and reports costs  
✅ **Performance expectations** - Timeouts and limits defined upfront  
✅ **Metrics collection** - Prometheus-compatible metrics built-in

### Data Integrity

✅ **Validation built-in** - Pydantic models prevent invalid data at boundaries  
✅ **Type safety** - Strong typing throughout all contracts  
✅ **Idempotency** - Queue workers designed for safe retries

### Architecture Principles Applied

✅ **Pyramid not Jenga** - Wide stable base of simple, well-defined contracts  
✅ **Intent not mechanism** - Contracts describe WHAT, never HOW  
✅ **Dependencies isolated** - External services wrapped in contracts  
✅ **Prompts as contracts** - LLM prompts treated as public interfaces  
✅ **Small focused files** - No file exceeds 300 lines of code  
✅ **LLM-ready documentation** - Every file self-documents its purpose, components, and decisions

## Next Recipe

With the steel frame in place, we can now build the **Critical Path** - the simplest possible end-to-end flow with zero external LLM dependencies. This stable foundation will prove our contracts work before we add complexity.

**→ [Recipe 1: Critical Path (Unenriched)](recipe_critical_path.md)**
