# De Onderbuik V4 - Navigation Guide for Coding Agents

> **Purpose**: A comprehensive map for AI coding assistants to efficiently navigate and understand the de_onderbuik_v4 codebase

## 🗺️ Quick Navigation Map

```
de_onderbuik_v4/
├── api/                    # Entry points & endpoints
├── core/                   # Business logic (MAIN IMPLEMENTATION)
│   ├── orchestration/     # 🆕 LangGraph + mem0 unified conversation system
│   │   ├── conversation_orchestrator.py  # Main orchestrator
│   │   ├── state.py       # LangGraph state definitions
│   │   ├── nodes/         # Decision and execution nodes
│   │   └── tools/         # Tool wrappers with contracts
│   ├── contracts/         # Interface definitions
│   │   ├── orchestration.py  # 🆕 Agent/executor contracts
│   │   └── tools.py       # 🆕 Tool contracts
│   ├── enrichment/        # Entity enrichment pipeline
│   ├── search/            # Event search and ranking
│   ├── queue/             # Background job processing
│   └── [other services]   # Remaining core services
├── interfaces/             # Frontend UI & API routes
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

### Orchestration System (Primary)

1. **`core/orchestration/conversation_orchestrator.py`**

   - **Purpose**: Unified conversation orchestration with LangGraph + mem0
   - **Dependencies**: mem0ai, langgraph, core services
   - **Entry Points**: ConversationOrchestrator.process_message(), .stream_conversation()
   - **State Management**: Uses LangGraph state machine with mem0 memory
   - **Key Classes**: ConversationOrchestrator, GraphBuilder

2. **`core/orchestration/state.py`**

   - **Purpose**: LangGraph state definitions and schemas
   - **Key Types**: AppState, IntentType, ToolResult
   - **Used By**: All orchestration nodes and tools
   - **Dependencies**: Pydantic, typing

3. **`core/orchestration/nodes/core_agent.py`**
   - **Purpose**: Decision-making agent with intent classification
   - **Dependencies**: mem0 client, pattern classifier
   - **Key Methods**: decide(), \_get_mem0_context(), \_classify_intent()
   - **Tool Routing**: Maps intents to tool classes via TOOL_MAPPINGS

### API Entry Points

4. **`api/main_app.py`**

   - **Purpose**: Complete production API with ChromaDB architecture
   - **Dependencies**: FastAPI, orchestration system, worker pool, queue processing
   - **Key Routes**: /api/v1/orchestrate, /api/v1/orchestrate/stream
   - **Background Jobs**: Uses WorkerPool for async processing

5. **`api/critical_path.py`**

   - **Purpose**: Minimal API without LLMs for testing/development
   - **Dependencies**: Pattern matching, template responses
   - **Environment**: Uses MULTIMODAL_MODEL env var
   - **Cost**: Zero-cost query processing via templates

6. **`api/routes/organizer.py`**

   - **Purpose**: Event ingestion endpoints for organizers
   - **Dependencies**: Upload validator, queue service, ingestion models
   - **Key Routes**: POST /organizer/ingest, GET /organizer/ingest/{job_id}/status
   - **Processing**: Async via background queue

7. **`interfaces/web/routes/ui.py`**

   - **Purpose**: Frontend template rendering and static files
   - **Dependencies**: Jinja2, security middleware
   - **Styling**: Berkeley Mono font, CSRF protection
   - **Templates**: Located in interfaces/web/templates/

8. **`interfaces/api/routes/sse.py`**
   - **Purpose**: Server-Sent Events for real-time streaming
   - **Dependencies**: FastAPI streaming, job polling
   - **Format**: SSE-compliant event formatting
   - **Use Case**: Chat response streaming, system status updates

## 🏗️ Core Architecture - How It Works

### Query Processing Flow

```
User Query → Orchestration → Intent Classification → Tool Selection → Execution → Response
```

### Core Processing Layers

#### 1. Classification (`core/classification/` & `core/classifier/`)

- **Purpose**: Determine query type and complexity
- **Main File**: `classification/pattern_classifier.py` - Pattern-based classifier
- **Alternative**: `classifier/fast_path.py` - Fast classification option
- **Output**: QueryComplexity (SIMPLE_GREETING, SIMPLE_STRUCTURED, COMPLEX_SEMANTIC)
- **Used By**: Orchestration nodes for routing decisions

#### 2. Extraction (`core/extraction/`)

- **Purpose**: Extract structured data from text and images
- **Main Files**:
  - `event_extractor.py` - Event-specific extraction with proper field mapping
  - `query_interpreter.py` - Search query understanding (separated concern)
  - `unified.py` - Legacy unified extractor (being phased out)
- **Dependencies**: OpenRouterProvider, pattern matching fallbacks
- **Cost**: Pattern extraction (free), OpenRouter extraction ($0.001/call)
- **Used By**: ExtractionWorker, search components
- **Key Features**: Proper ExtractionResult field mapping, graceful fallbacks, search string generation

#### 3. Search (`core/search/`)

- **Purpose**: Retrieve relevant events from ChromaDB
- **Main File**: `unified_search.py` - ChromaDB native hybrid search
- **Dependencies**: ChromaDB, query builder, result ranker
- **Features**: Semantic + metadata hybrid search, query expansion
- **Used By**: Discovery tool for event retrieval

#### 4. Vector Store (`core/vector/`)

- **Purpose**: Semantic search capabilities
- **Main File**: `chromadb_store.py` - ChromaDB vector operations
- **Dependencies**: ChromaDB built-in embeddings
- **Used By**: Search layer for semantic queries

#### 5. Response (`core/response/`)

- **Purpose**: Generate appropriate responses
- **Main File**: `template_generator.py` - Zero-cost template responses
- **Strategy File**: `orchestrator.py` - Template vs LLM selection
- **Strategies**: Template (free), Hybrid (cheap), Full LLM (expensive)

## 🎬 Queue & Background Processing

### Queue System (`core/queue/`)

- **Architecture**: Layered design with business logic separation
- **High-Level**: `queue_service.py` - Job submission, monitoring, convenience methods
- **Low-Level**: `queue_manager.py` - Direct ChromaDB operations, job lifecycle
- **Models**: `job_models.py` - Job type definitions and serialization
- **Workers**: `worker_pool.py` - Background worker pool for job processing
- **Alternative**: `chromadb_queue.py` - Standalone implementation option

**Key Features**:

- Job persistence in ChromaDB collections (job_queue, dead_letter_queue, job_status)
- Idempotency with deduplication
- Priority-based ordering (LOW, NORMAL, HIGH, CRITICAL)
- Retry logic with exponential backoff
- Dead Letter Queue (DLQ) for failed jobs

**Usage Flow**: QueueService → QueueManager → ChromaDB
**Integration**: Used by main_app.py and ingestion endpoints

## 💾 Data & State Management

### ChromaDB Foundation (`core/database/`)

- **Main Interface**: `chromadb_manager.py` - ChromaDB operations for application data
- **Connection Management**: `connection_pool.py` - Connection pooling and health checks
- **Collection Setup**: `collection_factory.py` - Collection configuration and schemas
- **Contracts**: `core/contracts/database.py` - Database interface definitions
- **Collections**: events, users, sessions, conversations, response_cache, organizers, analytics, enrichment_queue

### Core Collections (`core/collections/`)

- **Events**: `events_collection.py` - Event CRUD and search operations
- **Users**: `users_collection.py` - User profile management
- **Organizers**: `organizers_collection.py` - Organizer and budget tracking
- **Models**: `core/models/` - Pydantic data structures (event_model.py, user_model.py, organizer_model.py)
- **Features**: Semantic search, metadata filtering, budget tracking, validation

### Memory & Conversations (mem0 + LangGraph)

- **Implementation**: `core/orchestration/conversation_orchestrator.py` with mem0 integration
- **State**: Thread-based persistence via LangGraph + mem0 run_id
- **Benefits**: Automatic memory synthesis, context preservation, cross-session continuity
- **API**: POST /api/v1/orchestrate, POST /api/v1/orchestrate/stream

### Performance Collections (`core/collections/`)

- **Caching**: `cache_collection.py` - Response caching with TTL and LRU eviction
- **Analytics**: `analytics_collection.py` - Usage tracking and cost analysis
- **Queue Monitoring**: `queue_tracker_collection.py` - Job status monitoring
- **Cache Manager**: `core/performance/cache_manager.py` - Multi-level cache orchestration

### Search Engine (`core/search/`)

- **Main Orchestrator**: `unified_search.py` - ChromaDB hybrid search with caching
- **Query Building**: `query_builder.py` - Query expansion and filter extraction
- **Result Ranking**: `result_ranker.py` - Multi-factor relevance scoring
- **Analytics**: `search_analytics.py` - Search performance monitoring
- **Models**: `models.py` - Shared data structures

### Data Population (`scripts/`)

- **Generator**: `data_generator.py` - Realistic test data generation
- **Populator**: `populate_data.py` - ChromaDB data population orchestrator
- **Sample Data**: `data/` directory - sample_events.json, sample_users.json, sample_conversations.json
- **Usage**: `python scripts/populate_data.py --events 100 --users 20`

### External Services (`core/services/`)

- **Configuration**: `service_config.py` - Environment-based API configuration
- **Registry**: `service_registry.py` - Central service management and coordination
- **Cost Management**: `cost_manager.py` - Budget tracking and optimization
- **Providers**: `providers/` - tavily_provider.py, google_kg_provider.py, google_places_provider.py
- **APIs**: Tavily (web research), Google KG (entity data), Google Places (venue details)

### LLM Providers (`core/providers/`)

- **OpenRouter Provider**: `openrouter_provider.py` - Centralized LLM API abstraction
- **Features**: Retry logic with exponential backoff, circuit breaker protection, cost tracking
- **Models**: Text, vision, and query-specific model configurations
- **Used By**: EventExtractor, QueryInterpreter
- **Resilience**: Circuit breaker prevents cascade failures, graceful degradation

### Orchestration Tools (`core/orchestration/tools/`)

- **Tool Registry**: `tool_registry.py` - Contract-compliant tool management
- **Discovery Tool**: `discovery_tool.py` - Event search with ToolContract interface
- **Enrichment Tool**: `enrichment_tool.py` - Entity enrichment wrapper
- **Queue Tool**: `queue_tool.py` - Async job management wrapper
- **Organizer Tool**: `organizer_tool.py` - Event ingestion wrapper
- **Tool Contracts**: `core/contracts/tools.py` - Tool interface definitions

### Caching Strategy

- **Multi-Level Orchestration**: `core/performance/cache_manager.py` - Strategy selection and coordination
- **L1 Memory Cache**: `core/cache/memory_cache.py` - Sub-millisecond in-memory access
- **L2 Persistent Cache**: `core/collections/cache_collection.py` - ChromaDB with TTL
- **Strategy Types**: MEMORY_ONLY (<1ms), PERSISTENT_ONLY (ChromaDB), MULTI_LEVEL (L1+L2)
- **TTL Policies**: USER_DATA (24h), QUERY_RESULTS (30min), TEMPORARY (1min)

## 🔧 Supporting Services

### Enrichment (`core/enrichment/`)

- **Cache Manager**: `cache_manager.py` - Cost-optimized enrichment caching
- **Pipeline Orchestrator**: `pipeline_orchestrator.py` - Coordinates enrichment flow with validation
- **Dual Path Strategy**: `dual_path.py` - Tiered enrichment approach
- **Query Optimizer**: `search_query_optimizer.py` - Provider-specific query selection
- **Validation**: `validation.py` - Data validation, pruning, and compilation
- **APIs**: Google Knowledge Graph (free), Google Places ($0.017), Tavily ($0.008)

### Embeddings (`core/embeddings/`)

- **OpenAI Integration**: `openai_embeddings.py` - Vector generation for semantic search
- **Service**: OpenAI text-embedding-ada-002 (optional - ChromaDB has built-in embeddings)

### Ingestion (`core/ingestion/`)

- **Semantic Processing**: `semantic_ingestion.py` - Content processing pipeline
- **Integration**: Connected via `api/ingestion_endpoint.py`

## 📋 Contracts & Interfaces (`core/contracts/`)

**Always check contracts before implementing new components**

- `orchestration.py` - Agent and executor contracts for LangGraph nodes
- `tools.py` - Tool interface definitions for orchestration tools
- `database.py` - Database interface definitions for ChromaDB operations
- `queue.py` - Queue service contracts for job processing
- `extraction.py` - Extraction contracts used by unified.py
- `cache.py` - Caching interfaces for multi-level strategies
- `classification.py` - Query classification interfaces
- `enrichment.py` - Enrichment pipeline contracts
- `search.py` - Search query/result structures
- `response.py` - Response generation interfaces
- `resilience.py` - Circuit breaker contracts
- `vector_store.py` - Vector storage contracts

## 🛡️ Resilience Patterns

### Circuit Breakers (`core/resilience/`)

- **Implementation**: `circuit_breaker.py` - Prevents cascade failures
- **Usage**: Wraps all external service calls (APIs, databases)
- **States**: CLOSED (normal) → OPEN (failing) → HALF_OPEN (testing)

### Observability (`core/observability/`)

- **Logging**: `structured_logger.py` - JSON structured logging
- **Metrics**: `metrics_implementation.py` - Prometheus metrics collection
- **Health Checks**: `health_implementation.py` - System health monitoring
- **Contracts**: `health_contract.py`, `metrics_contract.py`, `logging_contract.py`

## 🚀 Common Tasks & Where to Look

### Add Conversation Functionality

1. **New Intent**: Add to `core/orchestration/state.py` → IntentType enum
2. **Tool Wrapper**: Create in `core/orchestration/tools/` following ToolContract interface
3. **Agent Routing**: Update `core/orchestration/nodes/core_agent.py` → TOOL_MAPPINGS
4. **Tool Registry**: Register in `core/orchestration/tools/__init__.py` → TOOL_CLASSES

### Modify Conversation Behavior

- **Decision Logic**: `core/orchestration/nodes/core_agent.py`
- **Tool Execution**: `core/orchestration/nodes/tool_executor.py`
- **State Management**: `core/orchestration/state.py`
- **Memory Operations**: Automatic via mem0 (no code changes needed)

### Change Caching Strategy

- **L1 Memory Cache**: `core/cache/memory_cache.py`
- **L2 Persistent Cache**: `core/collections/cache_collection.py`
- **Cache Orchestration**: `core/performance/cache_manager.py`

### Modify Search Logic

- **Unified Search**: `core/search/unified_search.py` - Main search orchestrator
- **Query Building**: `core/search/query_builder.py` - Query expansion
- **Result Ranking**: `core/search/result_ranker.py` - Relevance scoring
- **Vector Operations**: `core/vector/chromadb_store.py`

### Add Response Templates

- **Templates**: `core/response/template_generator.py` → RESPONSE_TEMPLATES
- **Strategy Selection**: `core/response/orchestrator.py`

### Modify Extraction Logic

- **Main Extractor**: `core/extraction/unified.py`
- **Pattern Updates**: Update pattern extraction methods or OpenRouter prompts

### Add New Job Type

1. **Job Model**: `core/queue/job_models.py` - Extend Job class
2. **Submission**: `core/queue/queue_service.py` - High-level interface
3. **Processing**: `core/queue/worker_pool.py` - Worker logic
4. **Flow**: QueueService → QueueManager → ChromaDB

## 🎯 Quick Reference - Key Files

### Understanding the System

1. **`api/main_app.py`** - Complete integrated application with orchestration
2. **`core/orchestration/conversation_orchestrator.py`** - Primary conversation system
3. **`core/extraction/unified.py`** - OpenRouter-based extraction
4. **`core/queue/queue_service.py`** - High-level queue interface
5. **`core/search/unified_search.py`** - Main search orchestrator

### Making Changes

1. **`core/contracts/`** - Always check interfaces first
2. **`core/orchestration/nodes/core_agent.py`** - Decision logic and tool routing
3. **`core/orchestration/tools/`** - Tool wrappers for services
4. **`core/collections/`** - Data models and CRUD operations
5. **`core/enrichment/pipeline_orchestrator.py`** - Enrichment coordination

### Debugging & Monitoring

- **`api/observability_middleware.py`** - Request tracking with correlation_id
- **`core/observability/structured_logger.py`** - JSON logging
- **`core/resilience/circuit_breaker.py`** - Failure prevention

## 🎭 Architecture Principles

1. **Contract-First**: Check `core/contracts/` before implementing
2. **Cache-First**: Check cache before external calls
3. **Unified Database Layer**: ChromaDB for application data + LangGraph SQLite for conversation state
4. **mem0 Memory**: Automatic memory management, no custom implementation
5. **LangGraph Orchestration**: Centralized conversation management
6. **Correlation ID**: Track requests across all components

## 🧹 Code Quality & Maintenance

### Static Analysis Tools (September 2025)

- **Ruff**: Primary linter for unused imports, code style, and modernization
- **Vulture**: Dead code detection for unused classes, methods, functions
- **Autoflake**: Automated import cleanup

### Recent Cleanup (September 14, 2025)

- ✅ **Removed 147+ unused imports** across the codebase
- ✅ **Fixed 1000+ style issues** with modern Python patterns
- ✅ **Eliminated unused variables** and dead code
- ✅ **Modernized type annotations** (Dict → dict, List → list)
- ✅ **Cleaned import organization** and removed deprecated patterns
- ⚠️ **260 remaining style issues** (mostly line length, non-critical)

### Linting Commands

```bash
# Check for unused imports/variables
poetry run ruff check de_onderbuik_v4/ --select F401,F841

# Find dead code
poetry run vulture de_onderbuik_v4/ --min-confidence 80

# Auto-fix safe issues
poetry run ruff check de_onderbuik_v4/ --fix

# Full lint check
poetry run ruff check de_onderbuik_v4/
```

## 📚 Recipe Documentation

See `docs/v4/recipes/` for implementation recipes and `docs/v4/progress/` for status reports:

- **RECIPE_018_LANGGRAPH_ORCHESTRATION.md** - Complete LangGraph implementation guide with mem0 integration
- **RECIPE_019_REAL_INTEGRATION_TESTING.md** - Real poster-based integration testing with ambiguity resolution
  - Tests actual poster images from `tests/example/`
  - Includes challenging ambiguous poster test case (LOOSE ENDS concert)
  - Demonstrates organizer data override capabilities
  - Validates enrichment pipeline's ability to resolve conflicts
- **RECIPE_020_FIX_EXTRACTION_PIPELINE.md** - ✅ **COMPLETED & TESTED** - Critical fix for broken extraction and worker architecture
  - ✅ Separated event extraction from query interpretation
  - ✅ Fixed ExtractionResult field mapping issue (dual format compatibility)
  - ✅ Added proper OpenRouter provider abstraction with retry logic
  - ✅ Fixed ChromaDB metadata format (list of dicts)
  - ✅ Ensured jobs complete successfully with proper error handling
  - ✅ **Integration tests: 87.5% success rate** (14/16 core tests passing)
  - ✅ **Production ready**: Extraction pipeline deployed and validated
  - 📊 **Status Report**: `docs/v4/progress/INTEGRATION_TEST_STATUS.md`

## ⚡ Agent Instructions

1. **Check contracts** in `core/contracts/` before implementing
2. **Use orchestration** for conversation features via `core/orchestration/`
3. **Use mem0** for memory operations (automatic)
4. **Follow ToolContract** for new tools in `core/orchestration/tools/`
5. **Use correlation_id** in all log statements
6. **Generate dates** programmatically, never hardcode
7. **Test with** `/api/v1/orchestrate` endpoints
8. **Run linters** before committing: `poetry run ruff check de_onderbuik_v4/`
9. **Refer to Recipe 019** for integration testing patterns with real posters
