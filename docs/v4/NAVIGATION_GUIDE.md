# De Onderbuik V4 - Navigation Guide for Coding Agents

> **Purpose**: A comprehensive map for AI coding assistants to efficiently navigate and understand the de_onderbuik_v4 codebase

## 🗺️ Quick Navigation Map

```
de_onderbuik_v4/
├── api/                    # Entry points (START HERE)
├── core/                   # Business logic (MAIN IMPLEMENTATION)
├── extraction/            # ⚠️ UNUSED - DO NOT USE
└── search/                # ⚠️ UNUSED - DO NOT USE
```

## 🎯 Entry Points - Where to Start

### Primary Entry Points

1. **`api/critical_path.py`** (409 lines)

   - **Purpose**: Minimal viable API without LLMs
   - **Use Case**: Testing, development, cost-sensitive queries
   - **Key Features**: Pattern matching, template responses, memory cache only
   - **Start Here If**: You need to understand the simplest query flow

2. **`api/stateless_api.py`** (223 lines)

   - **Purpose**: Full production API with all features
   - **Use Case**: Production deployment with horizontal scaling
   - **Key Features**: Translation, multi-level cache, session management
   - **Start Here If**: You need to understand the complete system

3. **`api/observability_middleware.py`** (133 lines)
   - **Purpose**: Request tracking and monitoring
   - **Use Case**: Debugging, performance analysis
   - **Key Features**: Correlation IDs, metrics, structured logging

## 🏗️ Core Architecture - How It Works

### Query Processing Pipeline

```mermaid
graph LR
    A[User Query] --> B[Translation]
    B --> C[Classification]
    C --> D[Search/Enrichment]
    D --> E[Response Generation]
    E --> F[Translation]
    F --> G[User Response]
```

### Layer-by-Layer Navigation

#### 1. Translation Layer (`core/translation/`)

```
Purpose: Handle multilingual input/output
Files to Read:
  - translation_shim.py (145 lines) - Simple translation
  - resilient_translator.py (479 lines) ⚠️ LARGE FILE - Production translation with fallbacks
Supports: 8 languages (en, nl, de, fr, es, pt, zh, ru)
```

#### 2. Classification Layer (`core/classification/` & `core/classifier/`)

```
Purpose: Determine query type and complexity
Files to Read:
  - classification/pattern_classifier.py (259 lines) - Main pattern-based classifier
  - classifier/fast_path.py (204 lines) - Alternative fast classifier
Output: QueryComplexity (SIMPLE_GREETING, SIMPLE_STRUCTURED, COMPLEX_SEMANTIC)
```

#### 3. Search Layer (`core/search/`)

```
Purpose: Retrieve relevant events
Files to Read:
  - firestore_search.py (368 lines) ⚠️ LARGE - Structured database queries
  - hybrid_engine.py (396 lines) ⚠️ LARGE - Combined Firestore + Pinecone search
Databases: Firestore (structured), Pinecone (vector)
```

#### 4. Response Layer (`core/response/`)

```
Purpose: Generate appropriate responses
Files to Read:
  - template_generator.py (354 lines) ⚠️ LARGE - Zero-cost template responses
  - orchestrator.py (242 lines) - Strategy selection (template vs LLM)
Strategies: Template (free), Hybrid (cheap), Full LLM (expensive)
```

## 💾 Data & State Management

### Caching Strategy (L1 → L2 → L3)

```
L1: Memory Cache (core/cache/memory_cache.py) - <1ms
L2: Redis Cache (via core/state/) - 1-5ms
L3: Firestore Cache (core/cache/) - 10-50ms

✅ RESOLVED: Cache classes are now clearly named:
  - SimpleMultiLevelCache (multilevel_cache.py) - Basic caching without circuit breakers
  - MultiLevelCache (resilient_multilevel_cache.py) - Production caching with full resilience
```

### Session Management

```
Files:
  - core/session/session_manager.py (181 lines)
  - core/state/redis_connection.py (177 lines)
  - core/state/redis_operations.py (210 lines)
Storage: Redis (30-minute TTL)
```

## 🔧 Supporting Services

### Enrichment (`core/enrichment/`)

```
Purpose: Add venue/artist details to events
Files:
  - dual_path.py (169 lines) - Tiered enrichment strategy
  - resilient_enrichment.py (463 lines) ⚠️ LARGE - Production enrichment
APIs: Google Knowledge Graph (free), Google Places ($0.017), Tavily ($0.008)
```

### Embeddings (`core/embeddings/`)

```
Purpose: Generate vectors for semantic search
Files:
  - openai_embeddings.py (200 lines)
Service: OpenAI text-embedding-ada-002
Cost: ~$0.0001 per query
```

### Vector Store (`core/vector/`)

```
Purpose: Semantic search capabilities
Files:
  - pinecone_store.py (314 lines) ⚠️ SLIGHTLY LARGE
Service: Pinecone vector database
```

## 📋 Contracts & Interfaces (`core/contracts/`)

**IMPORTANT**: Always check contracts before implementing!

Key Contracts:

- `classification.py` - Query classification interfaces
- `search.py` - Search query/result structures
- `response.py` - Response generation interfaces
- `translation.py` - Translation interfaces
- `cache.py` - Caching interfaces
- `embeddings.py` - Embedding service contracts

## 🛡️ Resilience Patterns

### Circuit Breakers (`core/resilience/`)

```
Purpose: Prevent cascade failures
Files:
  - circuit_breaker.py (213 lines)
Usage: Wraps all external service calls
States: CLOSED (normal) → OPEN (failing) → HALF_OPEN (testing)
```

### Observability (`core/observability/`)

```
Purpose: Monitoring and debugging
Key Files:
  - structured_logger.py (129 lines) - JSON logging
  - metrics_implementation.py (216 lines) - Prometheus metrics
  - health_implementation.py (210 lines) - Health checks
```

## ❌ Missing Implementations - CRITICAL

### Components That DON'T EXIST (Blocking System Functionality)

```
❌ Unified Extractor - NO FILE EXISTS
   Expected: core/extraction/unified.py
   Contract: core/contracts/extraction.py
   Impact: Cannot process complex queries or ingest posters

❌ Queue Service - NO IMPLEMENTATION
   Expected: core/queue/queue_service.py
   Contract: core/contracts/queue.py
   Impact: No async processing possible

❌ Worker Pool - NO IMPLEMENTATION
   Expected: core/queue/workers.py
   Contract: core/contracts/queue.py:Worker
   Impact: Cannot process background jobs

❌ Ingestion Endpoint - NOT CREATED
   Expected: api/routes/organizer.py with POST /ingest
   Impact: Cannot add events to system

❌ Authentication Middleware - MISSING
   Expected: api/auth_middleware.py
   Impact: API completely unsecured

❌ Rate Limiting - MISSING
   Expected: api/rate_limit_middleware.py
   Impact: No abuse protection
```

### Orphaned Code (Exists but Never Used)

```
⚠️ SemanticIngestionPipeline - NO ENDPOINT CALLS IT
   Location: core/ingestion/semantic_ingestion.py
   Problem: No /ingest endpoint exists to use it

⚠️ SessionManager - NO ENDPOINT USES IT
   Location: core/session/session_manager.py
   Problem: Initialized but never called

⚠️ Enrichment Services - NEVER EXECUTED
   Location: core/enrichment/dual_path.py
   Problem: enqueue_enrichment() goes nowhere
```

### Data Issues (System Cannot Function)

```
🚫 Firestore 'events' collection - EMPTY
   Impact: All queries return no results

🚫 Pinecone index - NO DATA
   Impact: Semantic search returns nothing

🚫 No data population scripts
   Impact: Cannot add test data
```

## ✅ Code Quality Status

### Previously Problematic Code - NOW FIXED:

```
✅ /extraction/ directory - REMOVED (was unused)
✅ /search/ directory - REMOVED (was unused)
✅ Duplicate MultiLevelCache - RESOLVED (renamed to SimpleMultiLevelCache)
```

### Files That Need Splitting (>300 lines):

1. `resilient_translator.py` (479 lines)
2. `resilient_multilevel_cache.py` (477 lines)
3. `resilient_enrichment.py` (463 lines)
4. `critical_path.py` (409 lines)
5. `semantic_ingestion.py` (397 lines)
6. `hybrid_engine.py` (396 lines)

## 🚀 Common Tasks & Where to Look

### "Add a new language"

1. Edit: `core/translation/resilient_translator.py`
2. Add patterns to: `LANGUAGE_PATTERNS` dict
3. Add indicators to: `language_indicators` in `_detect_language()`

### "Change caching behavior"

1. For L1: Edit `core/cache/memory_cache.py`
2. For L2: Edit `core/state/redis_operations.py`
3. For L3: Edit in `resilient_multilevel_cache.py`

### "Modify search logic"

1. For structured: Edit `core/search/firestore_search.py`
2. For semantic: Edit `core/vector/pinecone_store.py`
3. For combined: Edit `core/search/hybrid_engine.py`

### "Add a new response template"

1. Edit: `core/response/template_generator.py`
2. Add to: `RESPONSE_TEMPLATES` dictionary

### "Change classification patterns"

1. Edit: `core/classification/pattern_classifier.py`
2. Modify: Pattern compilation in `__init__()`

### "Add monitoring/metrics"

1. Use: `core/observability/structured_logger.py` for logging
2. Use: `core/observability/metrics_implementation.py` for metrics
3. Follow patterns in `api/observability_middleware.py`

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
Simple Query (70%)  | Pattern + Firestore | $0.00
Complex Query (10%) | Hybrid search       | $0.001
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
3. Common culprits: Uncached external API calls

## 📚 Related Documentation

- **Architecture**: `/docs/v4/ARCHITECTURE.md`
- **Style Guide**: `/docs/SYSTEM_PROMPT.md`
- **Progress Report**: `/docs/v4/progress/001_v4_implementation_progress.md`
- **Verification Report**: `/docs/v4/CODE_VERIFICATION_REPORT.md`

## 🎯 Quick Reference - Most Important Files

### For Understanding the System:

1. `api/critical_path.py` - Simplest complete flow
2. `core/classification/pattern_classifier.py` - Query routing
3. `core/response/template_generator.py` - Response generation

### For Making Changes:

1. `core/contracts/` - Check interfaces first!
2. `api/stateless_api.py` - Main integration point
3. `core/translation/resilient_translator.py` - Language support

### For Debugging:

1. `api/observability_middleware.py` - Request tracking
2. `core/observability/structured_logger.py` - Logging
3. `core/resilience/circuit_breaker.py` - Failure handling

---

## ⚡ Agent Instructions

When working in this codebase:

1. **ALWAYS** check contracts in `core/contracts/` before implementing
2. **USE** `SimpleMultiLevelCache` for basic caching, `MultiLevelCache` for production
3. **CONSIDER** splitting files over 300 lines (it's a guideline, not a hard rule)
4. **ADD** comprehensive headers to all new files
5. **USE** correlation_id in all log statements
6. **GENERATE** dates programmatically, never hardcode them
7. **TEST** with `critical_path.py` first, then `stateless_api.py`
8. **REMEMBER** 8 languages are supported (en, nl, de, fr, es, pt, zh, ru)

---

_Last Updated: December 2024_
_Next Review: When frontend is added_
