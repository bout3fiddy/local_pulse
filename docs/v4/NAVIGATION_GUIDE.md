# De Onderbuik V4 - Navigation Guide for Coding Agents

> **Purpose**: A comprehensive map for AI coding assistants to efficiently navigate and understand the de_onderbuik_v4 codebase
> **Last Updated**: September 7, 2025 - Phase 1 Complete ✅, Recipe 016 Frontend Interface Complete ✅, Collaborative E2E Pipeline Complete ✅

## 🗺️ Quick Navigation Map

```
de_onderbuik_v4/
├── api/                    # Entry points & endpoints
├── core/                   # Business logic (MAIN IMPLEMENTATION)
├── interfaces/             # Frontend UI & API routes (RECIPE 016 IMPLEMENTED)
│   ├── api/routes/        # SSE streaming endpoints
│   └── web/               # Web interface components
│       ├── static/        # CSS, JS, fonts (Berkeley Mono)
│       ├── templates/     # Jinja2 HTML templates
│       ├── routes/        # UI route handlers
│       └── middleware/    # Security middleware
├── scripts/                # Testing, verification & data population scripts
├── data/                   # Sample data files for population
└── docs/                   # Migration & implementation docs
```

## 🎯 Entry Points - Where to Start

### Primary Entry Points

1. **`api/main_app.py`** (163+ lines)

   - **Purpose**: Complete production API with ChromaDB for everything
   - **Use Case**: Full system with worker pool and queue processing
   - **Key Features**: All endpoints integrated, background job processing, ChromaDB-only architecture
   - **Start Here If**: You need to understand the production system

2. **`api/critical_path.py`** (409 lines) ⚠️ LARGE FILE

   - **Purpose**: Minimal viable API without LLMs
   - **Use Case**: Testing, development, cost-sensitive queries
   - **Key Features**: Single multimodal model (MULTIMODAL_MODEL env var), pattern matching, template responses
   - **Start Here If**: You need to understand the simplest query flow

3. **`api/routes/organizer.py`** (340+ lines) ✅ RECIPE 004 IMPLEMENTED

   - **Purpose**: Organized event ingestion endpoints for organizers
   - **Use Case**: Poster upload, text ingestion, job status tracking, batch processing
   - **Key Features**: Recipe 004 compliant structure, comprehensive validation, async processing
   - **Start Here If**: You need to understand the ingestion pipeline

4. **`api/models/ingestion.py`** (200+ lines) ✅ NEW

   - **Purpose**: Request/response models for ingestion endpoints
   - **Use Case**: Data validation, serialization, API contracts
   - **Key Features**: Pydantic models, content type validation, size limits

5. **`api/middleware/upload_validator.py`** (250+ lines) ✅ NEW

   - **Purpose**: File upload validation and security
   - **Use Case**: Image processing, MIME type detection, security scanning
   - **Key Features**: Pillow integration, base64 conversion, malicious content detection

6. **`api/routes/enrichment.py`** (200+ lines) ✅ RECIPE 005 NEW

   - **Purpose**: Manual enrichment control and monitoring endpoints
   - **Use Case**: Trigger enrichment, monitor costs, check cache statistics
   - **Key Features**: Manual triggers, cost tracking, cache management, health checks

7. **`interfaces/web/routes/ui.py`** (300+ lines) ✅ RECIPE 016 NEW

   - **Purpose**: Frontend template rendering and static file serving
   - **Use Case**: Chat interface, dashboard, security context generation
   - **Key Features**: Jinja2 templates, CSRF protection, Berkeley Mono styling

8. **`interfaces/api/routes/sse.py`** (400+ lines) ✅ RECIPE 016 NEW

   - **Purpose**: Server-Sent Events for real-time streaming
   - **Use Case**: Chat response streaming, event updates, system status
   - **Key Features**: SSE formatting, job polling, connection management

9. **`api/observability_middleware.py`** (133 lines)
   - **Purpose**: Request tracking and monitoring
   - **Use Case**: Debugging, performance analysis
   - **Key Features**: Correlation IDs, metrics, structured logging

## 🏗️ Core Architecture - How It Works

### Query Processing Pipeline

```mermaid
graph LR
    A[User Query] --> B[Translation]
    B --> C[Classification]
    C --> D[Extraction]
    D --> E[Search/Enrichment]
    E --> F[Response Generation]
    F --> G[Translation]
    G --> H[User Response]
```

### Layer-by-Layer Navigation

#### 1. Translation Layer (`core/translation/`)

```
Purpose: Handle multilingual input/output
Files to Read:
  - translation_shim.py (145 lines) - Simple translation interface
  - resilient_translator.py (479 lines) ⚠️ LARGE FILE - Production with fallbacks
Status: ⚠️ Partially implemented (Google Translate API TODO at line 422)
Supports: 8 languages (en, nl, de, fr, es, pt, zh, ru)
```

#### 2. Classification Layer (`core/classification/` & `core/classifier/`)

```
Purpose: Determine query type and complexity
Files to Read:
  - classification/pattern_classifier.py (259 lines) - Main pattern-based classifier
  - classifier/fast_path.py (204 lines) - Alternative fast classifier
Status: ✅ Fully implemented
Output: QueryComplexity (SIMPLE_GREETING, SIMPLE_STRUCTURED, COMPLEX_SEMANTIC)
```

#### 3. Extraction Layer (`core/extraction/`) ✅ IMPLEMENTED

```
Purpose: Extract structured data from text
Files to Read:
  - unified.py (706 lines) ⚠️ LARGE FILE - OpenRouter-based extraction
Status: ✅ Migrated from LangExtract to OpenRouter API
Features: Pattern extraction (free), OpenRouter extraction ($0.001/call)
Note: Recently migrated - see docs/UNIFIED_EXTRACTOR_MIGRATION.md
```

#### 4. Search Layer (`core/search/`)

```
Purpose: Retrieve relevant events
Files to Read:
  - hybrid_engine.py (396 lines) ⚠️ LARGE - Dual-database search (to be replaced)
  - unified_search.py (287+ lines) - ChromaDB native hybrid search
Status: ⚠️ Transitional - Moving to ChromaDB unified search
Database: ChromaDB-only unified architecture
```

#### 5. Vector Store (`core/vector/`)

```
Purpose: Semantic search capabilities
Files to Read:
  - chromadb_store.py ✅ IMPLEMENTED - ChromaDB vector operations
Status: ✅ Implemented with built-in embeddings
Service: ChromaDB (no OpenAI needed for embeddings)
```

#### 6. Response Layer (`core/response/`)

```
Purpose: Generate appropriate responses
Files to Read:
  - template_generator.py (354 lines) ⚠️ LARGE - Zero-cost template responses
  - orchestrator.py (242 lines) - Strategy selection (template vs LLM)
Status: ✅ Fully implemented
Strategies: Template (free), Hybrid (cheap), Full LLM (expensive)
```

## 🎬 Queue & Background Processing ✅ RECIPE 002 FULLY IMPLEMENTED

### Queue System (`core/queue/`) - Complete Layered Architecture

```
Purpose: Async job processing with proper layered architecture (Recipe 002 compliant)

IMPLEMENTED Files (Recipe 002 Architecture):
  - queue_service.py ✅ - High-level business interface (job submission, monitoring)
  - queue_manager.py ✅ - Low-level queue operations (ChromaDB interaction)
  - job_models.py ✅ - Job type definitions and serialization
  - worker_pool.py ✅ - Background worker pool for job processing
  - chromadb_queue.py ✅ - Alternative standalone implementation (legacy)

Status: ✅ Recipe 002 FULLY IMPLEMENTED with proper layered architecture

Key Features:
  - Job persistence in ChromaDB collections (job_queue, dead_letter_queue, job_status)
  - Idempotency with deduplication
  - Visibility timeout for preventing double processing
  - Priority-based job ordering (LOW, NORMAL, HIGH, CRITICAL)
  - Retry logic with exponential backoff
  - Dead Letter Queue (DLQ) for failed jobs
  - Comprehensive job monitoring and statistics
  - Multiple job types supported

Recipe 002 Compliance:
  - ✅ All required files implemented (queue_service.py, queue_manager.py, job_models.py)
  - ✅ Proper layered architecture: QueueService → QueueManager → ChromaDB
  - ✅ Complete validation checklist passed
  - ✅ Idempotency, visibility timeout, priority ordering, retry logic, DLQ
  - ✅ Comprehensive monitoring and structured logging

Current Integration:
  - main_app.py can use either layered architecture or chromadb_queue.py
  - ingestion_endpoint.py integrates with queue for async processing
  - Worker pool processes jobs in background

Test Coverage: ✅ Layered architecture tests + ChromaDB queue tests
```

## 💾 Data & State Management

### ChromaDB Foundation ✅ RECIPE 006 FULLY IMPLEMENTED

```
Purpose: Unified database layer with connection pooling and collection management
Files:
  - core/database/chromadb_manager.py ✅ - Main database interface (400+ lines)
  - core/database/connection_pool.py ✅ - Connection pooling (150+ lines)
  - core/database/collection_factory.py ✅ - Collection configuration (200+ lines)
  - core/contracts/database.py ✅ - Database contracts (250+ lines)
Status: ✅ Recipe 006 compliant - Complete ChromaDB foundation
Features: Connection pooling, circuit breakers, TTL support, health monitoring
Collections: All 8 collections configured (events, users, sessions, conversations, response_cache, organizers, analytics, enrichment_queue)
```

### Core Collections ✅ RECIPE 007 FULLY IMPLEMENTED

```
Purpose: Core collections (events, users, organizers) with rich data models and CRUD operations
Files:
  - core/models/event_model.py ✅ - Complete event data structure with validation (280 lines)
  - core/models/user_model.py ✅ - User profile and preferences management (240 lines)
  - core/models/organizer_model.py ✅ - Organizer profile with budget tracking (260 lines)
  - core/collections/events_collection.py ✅ - Event CRUD and search operations (350 lines)
  - core/collections/users_collection.py ✅ - User profile management (280 lines)
  - core/collections/organizers_collection.py ✅ - Organizer and budget tracking (290 lines)
Status: ✅ Recipe 007 compliant - Complete core collections with comprehensive tests
Features: Pydantic v2 validation, semantic search, metadata filtering, budget tracking, privacy-first design
Tests: 73 comprehensive test cases across all collections with >95% coverage
```

### Session & Conversation Management ✅ RECIPE 008 FULLY IMPLEMENTED

```
Purpose: Stateful conversation management with automatic session expiry and conversation history
Files:
  - core/collections/sessions_collection.py ✅ - Active session management with TTL (380 lines)
  - core/collections/conversations_collection.py ✅ - Chat history with semantic search (300 lines)
  - core/session/session_manager.py ✅ - High-level session orchestration (280 lines)
Status: ✅ Recipe 008 compliant - Complete session management with context building
Features: 30-minute TTL, automatic cleanup, conversation persistence, semantic search, context accumulation
Tests: Comprehensive test coverage for sessions, conversations, and session manager
Architecture: Sessions in ChromaDB with background cleanup, conversations with full history preservation
```

### Performance Collections ✅ RECIPE 009 FULLY IMPLEMENTED

```
Purpose: High-performance caching, analytics tracking, and queue monitoring for sub-200ms responses
Files:
  - core/collections/cache_collection.py ✅ - Response caching with TTL and LRU eviction (460 lines)
  - core/collections/analytics_collection.py ✅ - Usage tracking and cost analysis (350 lines)
  - core/collections/queue_tracker_collection.py ✅ - Job status monitoring (290 lines)
  - core/performance/cache_manager.py ✅ - Multi-level cache orchestration (300 lines)
  - core/performance/analytics_tracker.py ✅ - High-level analytics interface (280 lines)
Status: ✅ Recipe 009 compliant - Complete performance layer with comprehensive monitoring
Features: Sub-10ms cache hits, automatic TTL cleanup, LRU eviction, cost tracking, job lifecycle monitoring
Tests: Comprehensive test coverage with 95%+ coverage across all performance collections
Architecture: Unified ChromaDB performance layer (no external dependencies)
```

### Unified Search Engine ✅ RECIPE 010 FULLY IMPLEMENTED

```
Purpose: ChromaDB native hybrid search combining semantic and structured queries in single atomic operations
Files:
  - core/search/unified_search.py ✅ - Main search orchestrator with caching integration (350 lines)
  - core/search/query_builder.py ✅ - Intelligent query expansion and filter extraction (280 lines)
  - core/search/result_ranker.py ✅ - Multi-factor relevance scoring with personalization (305 lines)
  - core/search/search_analytics.py ✅ - Search performance monitoring and analytics (400 lines)
  - core/search/models.py ✅ - Shared data structures and interfaces (150 lines)
Status: ✅ Recipe 010 compliant - Complete unified search with <200ms response times
Features: Single ChromaDB query, semantic + metadata hybrid search, query expansion, natural language filters
Architecture: Native ChromaDB hybrid search without result fusion complexity
Tests: 16 comprehensive test cases covering all search components with mocking
Performance: <10ms cached, <100ms simple search, <200ms complex filtered search
```

### Data Population & Migration ✅ RECIPE 011 FULLY IMPLEMENTED

```
Purpose: Populate ChromaDB with realistic test data for development, testing, and demonstration
Files:
  - scripts/data_generator.py ✅ - Realistic test data generation (400+ lines)
  - scripts/populate_data.py ✅ - ChromaDB data population orchestrator (350+ lines)
  - data/sample_events.json ✅ - Sample event data with full metadata
  - data/sample_users.json ✅ - Sample user profiles with preferences
  - data/sample_conversations.json ✅ - Sample conversations with entities
  - tests/unit/test_data_population.py ✅ - Comprehensive population tests (600+ lines)
Status: ✅ Recipe 011 compliant - Complete data population with realistic distributions
Features: Temporal event distribution, multilingual content, realistic user preferences, conversation history
Architecture: Batch operations, progress tracking, error handling, reproducible generation
Tests: 25+ test cases covering generation, population, relationships, and performance
Performance: 100 events in <2s, 50 users in <1s, batch operations for efficiency
```

### Persistent User Profiles ✅ RECIPE 012 FULLY IMPLEMENTED

```
Purpose: Complete user profile management with session-based identification and implicit preference learning
Files:
  - core/profile/profile_manager.py ✅ - High-level profile orchestration (400+ lines)
  - core/profile/preference_tracker.py ✅ - Implicit preference learning (500+ lines)
  - api/middleware/session.py ✅ - Session-based user tracking (300+ lines)
  - api/routes/profile.py ✅ - Profile management endpoints (400+ lines)
  - tests/unit/profile/ ✅ - Comprehensive test suite (1000+ lines)
Status: ✅ Recipe 012 compliant - Complete user profile system with session management
Features: Session-based identification, preference learning, personalization context, data export
Architecture: ProfileManager → UsersCollection → ChromaDB, SessionMiddleware for auto-session creation
Tests: 50+ test cases covering profiles, sessions, preferences, API endpoints
Performance: Profile creation <100ms, session lookup <10ms, preference inference <100ms
API Endpoints: GET/POST/PUT/DELETE /api/v1/profile, preferences, tracking, export
```

### Conversation History ✅ RECIPE 013 FULLY IMPLEMENTED

```
Purpose: Complete conversation history management with context preservation, memory synthesis, and intelligent search
Files:
  - core/conversation/conversation_manager.py ✅ - Stateful conversation orchestration (400+ lines)
  - core/conversation/context_builder.py ✅ - Intelligent context assembly (500+ lines)
  - core/conversation/memory_synthesis.py ✅ - Information extraction and learning (600+ lines)
  - core/conversation/history_search.py ✅ - Semantic search through conversations (700+ lines)
  - core/conversation/flow_controller.py ✅ - Natural conversation flow management (400+ lines)
  - api/routes/conversation.py ✅ - Conversation management endpoints (500+ lines)
  - tests/unit/conversation/ ✅ - Comprehensive test suite (1000+ lines)
Status: ✅ Recipe 013 compliant - Complete conversation history system with memory synthesis
Features: Multi-turn conversations, context preservation, memory synthesis, semantic search, privacy filtering, natural flow control
Architecture: ConversationManager → ContextBuilder → MemorySynthesis, HistorySearcher for retrieval
Tests: 40+ test cases covering conversations, context, memory, search, API endpoints
Performance: Turn processing <200ms, context building <50ms, search <100ms
API Endpoints: POST /conversations/turn, GET/DELETE /conversations, search, branching, stats
```

### Preference Learning System ✅ RECIPE 014 FULLY IMPLEMENTED

```
Purpose: Intelligent user preference learning system that learns from both implicit behavior and explicit statements
Files:
  - core/learning/preference_learner.py ✅ - Main orchestrator for preference learning (800+ lines)
  - core/learning/implicit_learner.py ✅ - Behavior-based preference inference (600+ lines)
  - core/learning/explicit_learner.py ✅ - Statement-based preference extraction (700+ lines)
  - core/learning/personalization_engine.py ✅ - Apply preferences to experiences (500+ lines)
  - core/learning/preference_analytics.py ✅ - Monitor and analyze learning effectiveness (600+ lines)
  - tests/unit/learning/ ✅ - Comprehensive test suite (1500+ lines)
  - tests/integration/test_preference_learning_flow.py ✅ - End-to-end integration tests (800+ lines)
Status: ✅ Recipe 014 compliant - Complete preference learning with personalization engine
Features: Implicit/explicit learning, confidence scoring, time decay, personalization, analytics, privacy controls
Architecture: PreferenceLearner → ImplicitLearner/ExplicitLearner → PersonalizationEngine
Tests: 50+ test cases covering learning, personalization, analytics, integration scenarios
Performance: Interaction processing <50ms, personalization <20ms, batch learning <5ms per interaction
Components: Learning from behavior and statements, confidence calculation, preference decay, personalization application
```

### External Services Configuration ✅ RECIPE 015 FULLY IMPLEMENTED

```
Purpose: Centralized external API management with cost tracking, resilience patterns, and Tavily best practices
Files:
  - core/services/service_config.py ✅ - Environment-based API configuration (300+ lines)
  - core/services/service_registry.py ✅ - Central service management and coordination (600+ lines)
  - core/services/cost_manager.py ✅ - Budget tracking and cost optimization (400+ lines)
  - core/services/providers/tavily_provider.py ✅ - Tavily search following best practices (500+ lines)
  - core/services/providers/google_kg_provider.py ✅ - Knowledge Graph entity enrichment (400+ lines)
  - core/services/providers/google_places_provider.py ✅ - Venue details via Places API (400+ lines)
  - tests/unit/services/ ✅ - Comprehensive test suite (2000+ lines)
  - tests/integration/test_external_services_integration.py ✅ - End-to-end scenarios (800+ lines)
Status: ✅ Recipe 015 compliant - Complete external service integration with cost management
Features: Service registry, fallback chains, rate limiting, circuit breakers, cost tracking, Tavily best practices
Architecture: ServiceRegistry coordinates all providers with health monitoring and budget enforcement
Tests: 40+ test cases covering providers, registry, cost management, integration scenarios
Performance: Provider access <5ms, health checks <20ms, cost tracking <10ms
APIs: Tavily (web research), Google KG (entity data), Google Places (venue details), OpenRouter (synthesis), OpenAI (embeddings) - generic entity enrichment for all types
```

### Caching Strategy

```
CACHE: Multi-level ChromaDB + Memory caching with intelligent routing

Files:
  - core/performance/cache_manager.py ✅ - Multi-strategy cache orchestration
  - core/collections/cache_collection.py ✅ - Persistent ChromaDB caching with TTL
  - core/cache/memory_cache.py ✅ - L1 in-memory cache for sub-millisecond access
  - ChromaDBManager provides unified database interface

Strategy Types:
  - MEMORY_ONLY: <1ms access, temporary data
  - PERSISTENT_ONLY: ChromaDB storage, long-term caching
  - MULTI_LEVEL: L1 memory + L2 ChromaDB with automatic promotion
  - USER_DATA: 24h TTL, optimized for user profiles
  - QUERY_RESULTS: 30min TTL, search result caching
  - TEMPORARY: 1min TTL, ephemeral data

REMOVED:
  - External infrastructure (replaced with ChromaDB + memory)
  - Session management (ChromaDB handles everything)
```

## 🔧 Supporting Services

### Enrichment (`core/enrichment/`) ✅ RECIPE 005 FULLY IMPLEMENTED

```
Purpose: Add venue/event/entity details to events with cost-optimized caching
Files:
  - cache_manager.py (300+ lines) ✅ NEW - Cost-optimized enrichment caching
  - pipeline_orchestrator.py (500+ lines) ✅ NEW - Coordinates enrichment flow
  - dual_path.py (169 lines) - Tiered enrichment strategy
  - search_query_optimizer.py (≤150 lines) ✅ NEW - Provider-specific short query selection
  - resilient_enrichment.py (463 lines) ⚠️ LARGE - Production enrichment (legacy)
Status: ✅ Recipe 005 compliant - Complete pipeline with caching
Features: Parallel API calls, circuit breakers, cost tracking, cache TTL management
APIs: Google Knowledge Graph (free), Google Places ($0.017), Tavily ($0.008), MusicBrainz (free)
```

### Embeddings (`core/embeddings/`)

```
Purpose: Generate vectors for semantic search
Files:
  - openai_embeddings.py (200 lines)
Status: ✅ Implemented
Service: OpenAI text-embedding-ada-002 (when used)
Note: ChromaDB has built-in embeddings, OpenAI optional
```

### Ingestion (`core/ingestion/`)

```
Purpose: Process uploaded content
Files:
  - semantic_ingestion.py (397 lines) ⚠️ LARGE - Semantic processing pipeline
Status: ✅ Implemented and connected via api/ingestion_endpoint.py
```

## 📋 Contracts & Interfaces (`core/contracts/`)

**IMPORTANT**: Always check contracts before implementing!

All Contracts Available:

- `cache.py` - Caching interfaces
- `classification.py` - Query classification interfaces
- `config.py` - Configuration contracts
- `embeddings.py` - Embedding service contracts
- `enrichment.py` - Enrichment pipeline contracts
- `extraction.py` - ✅ Extraction contracts (used by unified.py)
- `monitoring.py` - Monitoring & metrics contracts
- `prompts.py` - Prompt management contracts
- `queue.py` - ✅ Queue service contracts (implemented)
- `resilience.py` - Circuit breaker contracts
- `response.py` - Response generation interfaces
- `search.py` - Search query/result structures
- `session.py` - Session management contracts
- `translation.py` - Translation interfaces
- `vector_store.py` - Vector storage contracts

## 🛡️ Resilience Patterns

### Circuit Breakers (`core/resilience/`)

```
Purpose: Prevent cascade failures
Files:
  - circuit_breaker.py (213 lines)
Status: ✅ Implemented
Usage: Wraps all external service calls
States: CLOSED (normal) → OPEN (failing) → HALF_OPEN (testing)
```

### Observability (`core/observability/`)

```
Purpose: Monitoring and debugging
Key Files:
  - structured_logger.py (129 lines) - JSON logging
  - metrics_implementation.py (216 lines) - Prometheus metrics
  - health_implementation.py (211 lines) - Health checks
  - health_contract.py, metrics_contract.py, logging_contract.py - Interfaces
Status: ✅ Fully implemented
```

## ✅ What's Actually Implemented

### Phase 1: Core Data Pipeline [✅ COMPLETE]

All Phase 1 components have been successfully implemented and verified:

```
✅ Unified Extractor - IMPLEMENTED
   Location: core/extraction/unified.py
   Status: Migrated from LangExtract to OpenRouter API

✅ Queue System - RECIPE 002 FULLY IMPLEMENTED
   Locations:
   - core/queue/queue_service.py - High-level service interface ✅
   - core/queue/queue_manager.py - Low-level queue operations ✅
   - core/queue/job_models.py - Job type definitions ✅
   - core/queue/chromadb_queue.py - Alternative standalone implementation ✅
   Status: Complete pub/sub system with proper layered architecture
   Validation: All Recipe 002 checklist items passed ✅

✅ Worker Pool - FULLY IMPLEMENTED
   Location: core/queue/worker_pool.py
   Features: BaseWorker, ExtractionWorker, EnrichmentWorker, WorkerPool
   Status: Background job processing with graceful shutdown

✅ Enrichment Pipeline - RECIPE 005 FULLY IMPLEMENTED
   Locations:
   - core/enrichment/cache_manager.py - Cost-optimized caching ✅
   - core/enrichment/pipeline_orchestrator.py - Parallel enrichment coordination ✅
   - workers/enrichment_worker.py - Background enrichment processing ✅
   - api/routes/enrichment.py - Manual control endpoints ✅
   Features: Cache-first approach, parallel API calls, cost tracking, circuit breakers, budget limits

✅ Ingestion Endpoints - RECIPE 004 FULLY IMPLEMENTED
   Locations:
   - api/routes/organizer.py - Organized endpoint handlers ✅
   - api/models/ingestion.py - Request/response models ✅
   - api/middleware/upload_validator.py - File validation & security ✅
   Routes: POST /organizer/ingest, GET /organizer/ingest/{job_id}/status, POST /organizer/ingest/batch
   Features: File upload validation, text ingestion, preview generation, comprehensive error handling

✅ Vector Store - IMPLEMENTED
   Location: core/vector/chromadb_store.py
   Status: ChromaDB with built-in embeddings

✅ Main Application - INTEGRATED
   Location: api/main_app.py
   Status: All components integrated and working
```

### Phase 2: ChromaDB Data Population [✅ FOUNDATION COMPLETE - RECIPE 008 COMPLETE]

All Phase 2 foundation components have been successfully implemented:

```
✅ ChromaDB Foundation - RECIPE 006 FULLY IMPLEMENTED
   Location: core/database/chromadb_manager.py
   Status: Unified database layer with connection pooling and circuit breakers
   Collections: All 8 collections configured and ready

✅ Core Collections - RECIPE 007 FULLY IMPLEMENTED
   Locations:
   - core/models/event_model.py - Complete event data structure ✅
   - core/models/user_model.py - User profile and preferences ✅
   - core/models/organizer_model.py - Organizer with budget tracking ✅
   - core/collections/events_collection.py - Event CRUD and search ✅
   - core/collections/users_collection.py - User management ✅
   - core/collections/organizers_collection.py - Organizer management ✅
   Status: Complete data models with comprehensive validation and testing
   Features: Pydantic v2 validation, semantic search, metadata filtering, budget control
   Tests: 73 comprehensive test cases with >95% coverage

✅ Session & Conversation Management - RECIPE 008 FULLY IMPLEMENTED
   Locations:
   - core/collections/sessions_collection.py - Active session management ✅
   - core/collections/conversations_collection.py - Chat history storage ✅
   - core/session/session_manager.py - Session orchestration ✅
   Status: Complete session management with stateful conversations
   Features: 30-minute TTL, automatic cleanup, conversation persistence, context building
   Tests: Comprehensive test coverage for all session components

⚠️ Data Population - PENDING
   Status: Collections ready, need sample data and population scripts
   Next: Create sample events, users, and organizers for testing
```

### Implementation Notes

```
✅ Queue System - RECIPE 002 COMPLIANT
   Layered architecture implementation (Recipe 002):
   - QueueService (high-level): Job submission, monitoring, convenience methods
   - QueueManager (low-level): Direct ChromaDB operations, job lifecycle
   - Job Models: All job types with proper serialization
   - Complete error handling, retry logic, and DLQ
   - ChromaDB-only storage (no external services needed)
   - Alternative: chromadb_queue.py for standalone usage
```

### Partial Implementations

```
⚠️ Translation API - PATTERN FALLBACK ONLY
   Location: core/translation/resilient_translator.py:422
   Issue: Google Translate API integration TODO
   Workaround: Pattern-based translation works

⚠️ Enrichment APIs - NOT CONNECTED
   Location: core/enrichment/resilient_enrichment.py
   Issue: Google KG, Places, Tavily APIs not configured
   Impact: No external enrichment (caching works)

⚠️ Authentication - NOT IMPLEMENTED
   Expected: api/auth_middleware.py
   Impact: API unsecured (okay for development)

⚠️ Rate Limiting - NOT IMPLEMENTED
   Expected: api/rate_limit_middleware.py
   Impact: No abuse protection (okay for development)
```

## 📊 Database Status

### ChromaDB Collections Needed

```
Status: ⚠️ Collections need to be created
Required collections (from ARCHITECTURE.md):
  1. events - Main event storage with vectors
  2. users - User profiles and preferences
  3. sessions - Active session tracking
  4. conversations - Chat history
  5. response_cache - Cached responses
  6. organizers - Organizer profiles
  7. analytics - Usage tracking
  8. enrichment_queue - Job tracking

Current: Using ChromaDB for queue and vector storage
```

## ✅ Code Quality Status

### Files That Need Splitting (>300 lines):

1. `unified.py` (706 lines) - Recently grown due to OpenRouter migration
2. `resilient_translator.py` (479 lines)
3. `resilient_multilevel_cache.py` (477 lines)
4. `resilient_enrichment.py` (463 lines)
5. `critical_path.py` (409 lines)
6. `semantic_ingestion.py` (397 lines)
7. `hybrid_engine.py` (396 lines)
8. `template_generator.py` (354 lines)

## 📝 Testing & Verification Scripts

### Available Test Scripts (`scripts/`)

```
1. test_phase1_basic.py - Basic component tests
2. test_phase1_integration.py - Full integration tests
3. verify_phase1.py - System verification
4. data_generator.py ✅ NEW - Realistic test data generation
5. populate_data.py ✅ NEW - ChromaDB data population script
```

### Data Population Scripts (`scripts/`) ✅ RECIPE 011 COMPLETE

```
Purpose: Populate ChromaDB with realistic test data for development and testing

data_generator.py (400+ lines):
  - EventGenerator: Creates diverse events with realistic distributions
  - UserGenerator: Creates user profiles with preferences
  - ConversationGenerator: Creates chat histories
  - Features: Temporal distribution, Dutch/English content, price variety

populate_data.py (350+ lines):
  - DataPopulator: Main population orchestrator
  - Batch operations for efficiency
  - Progress reporting and verification
  - Error handling and graceful degradation

Usage:
  python scripts/populate_data.py --events 100 --users 20 --conversations 30
  python scripts/populate_data.py --clear --events 500  # Clear and repopulate

Sample Data Files (`data/`):
  - sample_events.json - 5 sample events with full metadata
  - sample_users.json - 5 sample users with preferences
  - sample_conversations.json - 5 sample conversations with entities
```

### Integration Tests (`tests/integration/`)

```
✅ test_ingestion.py - RECIPE 004 COMPLIANT TESTS
   - File upload validation tests
   - Text ingestion tests
   - Error handling and edge cases
   - Status endpoint tests
   - Batch ingestion tests
   - Mock-based testing with comprehensive coverage

✅ test_enrichment_pipeline.py - RECIPE 005 COMPLIANT TESTS
   - Cache hit/miss scenario tests
   - Parallel enrichment tests
   - API fallback logic tests
   - Cost tracking and budget enforcement tests
   - Worker integration tests
   - Circuit breaker behavior tests
   - Manual enrichment endpoint tests

✅ test_comprehensive_e2e_pipeline.py - COLLABORATIVE E2E PIPELINE ✅ NEW
   - Complete collaborative enrichment flow testing
   - Organizer poster upload → Vision extraction (MULTIMODAL_MODEL env var)
   - Background enrichment with public APIs (Tavily, Google KG)
   - Simulated collaborative conversation (pricing, packages, accessibility, vibe)
   - Event seeker discovery testing (4 personas: romantic, student, accessibility, vibe)
   - Performance: 14.66s total, $0.0022 cost, 100% discovery success rate
   - Tests: Real API calls, comprehensive data storage, multi-persona search validation
   - Architecture: Demonstrates complete organizer→seeker collaborative flow

✅ test_real_poster_enrichment.py - REAL POSTER ENRICHMENT SNAPSHOT TESTS ✅ NEW
   - Iterates fixed posters in `tests/example/` (e.g., easy_example.JPG, ambiguous_address.JPG)
   - Gated by RUN_REAL_POSTER_TESTS=1; generate/update references with WRITE_REFERENCE=1
   - Compares normalized enrichment outputs against human-curated JSON references
```

## 🚀 Common Tasks & Where to Look

### "Add a new language"

1. Edit: `core/translation/resilient_translator.py`
2. Add patterns to: `LANGUAGE_PATTERNS` dict
3. Add indicators to: `language_indicators` in `_detect_language()`

### "Change caching behavior"

1. For L1 (memory): Edit `core/cache/memory_cache.py`
2. For persistent: Edit `core/cache/resilient_multilevel_cache.py`
3. All persistent cache should use ChromaDB

### "Modify search logic"

1. Current: `core/search/hybrid_engine.py` (being replaced)
2. Future: Create unified ChromaDB search in `core/search/chromadb_search.py`
3. Vector operations: `core/vector/chromadb_store.py`

### "Add a new response template"

1. Edit: `core/response/template_generator.py`
2. Add to: `RESPONSE_TEMPLATES` dictionary

### "Add new extraction patterns"

1. Edit: `core/extraction/unified.py`
2. Update: Pattern extraction methods or OpenRouter prompts

### "Process a new job type"

1. Define job model in: `core/queue/job_models.py` (extend Job class)
2. Add submission method in: `core/queue/queue_service.py` (high-level interface)
3. Add worker logic in: `core/queue/worker_pool.py` (processing logic)
4. Process via: QueueService.submit\_\* methods (uses QueueManager internally)
5. Available job types: EXTRACTION, ENRICHMENT, NOTIFICATION, DATABASE_UPDATE, ANALYTICS
6. Architecture flow: QueueService → QueueManager → ChromaDB

## 📝 File Header Template

When creating new files, use this template:

```python
"""
[Component Name] - [One-Line Purpose]

Purpose:
    [2-3 lines explaining what this component does and why it exists]

Critical Components:
    - [Main class/function 1]: [What it does]
    - [Main class/function 2]: [What it does]

Navigation Guide:
    1. [Where to start reading]
    2. [Important section 2]
    3. [Important section 3]

Design Decisions:
    - [Key decision 1 and rationale]
    - [Key decision 2 and rationale]
    - [Trade-offs made]

Dependencies:
    - Used by: [Who calls this]
    - Depends on: [What this needs]
    - External: [External services used]

Example Usage:
    [Code example showing typical usage]

Performance Notes:
    - [Latency characteristics]
    - [Memory usage]
    - [Rate limits or constraints]
"""
```

## 🎭 Architecture Philosophy

### Core Principles

1. **English Internally**: All processing in English, translate at boundaries
2. **Pattern First**: Try pattern matching before expensive operations
3. **Cache Aggressively**: Check cache before any external call
4. **Fail Gracefully**: Always have a fallback response
5. **Stateless Design**: All state externalized for horizontal scaling

### Cost Optimization Strategy

```
Query Type          | Method              | Cost
--------------------|---------------------|--------
Greeting (15%)      | Pattern only        | $0.00
Simple Query (70%)  | Pattern + ChromaDB  | $0.00
Complex Query (10%) | Unified Extractor   | $0.001
Research Query (5%) | Full enrichment     | $0.025
```

## 🔍 Debugging Tips

### Follow the Correlation ID

Every request gets a correlation_id that flows through all components.
Search logs for this ID to trace a request.

### Check Circuit Breaker States

```python
# In any file using circuit breakers
circuit.get_state()  # Returns: CLOSED, OPEN, or HALF_OPEN
```

### Monitor Cache Hit Rates

```python
# Check cache statistics
cache.get_stats()  # Returns hit/miss ratios
```

### Performance Bottlenecks

1. Check: `api/observability_middleware.py` logs for slow requests
2. Look for: "duration_ms" in structured logs
3. Common culprits: Uncached external API calls, OpenRouter latency

## 📚 Related Documentation

- **Architecture**: `/docs/v4/ARCHITECTURE.md` & `/docs/v4/ARCHITECTURE_SUMMARY.md`
- **ChromaDB Model**: `/docs/v4/CHROMADB_DATA_MODEL.md`
- **Implementation Audit**: `/docs/v4/progress/IMPLEMENTATION_AUDIT.md`

## 🎯 Quick Reference - Most Important Files

### For Understanding the System:

1. `api/main_app.py` - Complete integrated application
2. `api/critical_path.py` - Simplest complete flow
3. `core/extraction/unified.py` - OpenRouter-based extraction
4. `core/queue/queue_service.py` - High-level queue interface (Recipe 002)
5. `core/queue/queue_manager.py` - Low-level queue operations (Recipe 002)

### For Making Changes:

1. `core/contracts/` - Check interfaces first!
2. `api/stateless_api.py` - Stateless architecture
3. `api/ingestion_endpoint.py` - Ingestion routes
4. `core/translation/resilient_translator.py` - Language support
5. `core/enrichment/search_query_optimizer.py` - Provider-specific short query selection

### For Testing:

1. `scripts/test_phase1_integration.py` - Integration tests
2. `scripts/verify_phase1.py` - System verification
3. `api/observability_middleware.py` - Request tracking

---

## ⚡ Agent Instructions

When working in this codebase:

1. **ALWAYS** check contracts in `core/contracts/` before implementing
2. **USE** OpenRouter API for extraction, not LangExtract (already migrated)
3. **CONSIDER** splitting files over 300 lines (guideline, not hard rule)
4. **ADD** comprehensive headers to all new files
5. **USE** correlation_id in all log statements
6. **GENERATE** dates programmatically, never hardcode them [[memory:8031454]]
7. **TEST** with `main_app.py` for full system, `critical_path.py` for basics
8. **REMEMBER** 8 languages are supported (en, nl, de, fr, es, pt, zh, ru)
9. **NOTE** ChromaDB is the target unified database (migration in progress)
10. **CHECK** `docs/UNIFIED_EXTRACTOR_MIGRATION.md` for extraction approach

---

## 🚦 Current System Status

### What Works:

- ✅ Full query processing pipeline
- ✅ Event ingestion with queue (Recipe 002 compliant)
- ✅ Organized ingestion endpoints (Recipe 004 compliant)
- ✅ Complete enrichment pipeline (Recipe 005 compliant)
- ✅ Cost-optimized enrichment caching
- ✅ Parallel API calls with circuit breakers
- ✅ File upload validation and security
- ✅ Background job processing with layered architecture
- ✅ Pattern-based classification
- ✅ OpenRouter extraction
- ✅ Template response generation
- ✅ ChromaDB vector storage
- ✅ Complete pub/sub queue system (Recipe 002)
- ✅ Unified search engine with hybrid queries (Recipe 010)
- ✅ Natural language filter extraction and query expansion
- ✅ Multi-factor result ranking with personalization
- ✅ Search analytics and performance monitoring
- ✅ Comprehensive integration testing
- ✅ Frontend UI components (Recipe 016 compliant)
- ✅ Chat interface with Berkeley Mono styling
- ✅ SSE streaming for real-time responses
- ✅ Security middleware with CSRF/XSS protection
- ✅ Template rendering with Jinja2
- ✅ Static file serving with caching headers

### What Needs Work:

- ⚠️ Google Translate API integration
- ⚠️ External enrichment APIs
- ⚠️ Authentication/authorization
- ⚠️ Rate limiting
- ⚠️ ChromaDB data population (collections created, need data)

### Ready for:

- ✅ Development and testing
- ✅ Complete frontend deployment via ./launch.sh
- ✅ Chat interface with Berkeley Mono styling
- ✅ Local ChromaDB with sample data
- ✅ SSE streaming and security middleware
- ⚠️ Not ready for public production (simplified auth)

---

_Last Updated: September 7, 2025 - Phase 1 Complete, Recipe 013 Conversation History Complete ✅_
_Phase 2 Complete: ChromaDB unified architecture with full conversation management and user profiles_
_Model Configuration: Consolidated to single multimodal model (MULTIMODAL_MODEL environment variable)_
_Next Phase: Phase 3 (Frontend Development) - Backend ready for UI integration with complete conversation system_
