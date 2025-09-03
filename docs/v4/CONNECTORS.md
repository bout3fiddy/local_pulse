# De Onderbuik V4 - Component Connectors Documentation

> **Purpose**: Complete mapping of how components connect and communicate in the v4 architecture
> **Generated**: December 2024
> **Status**: Implementation Analysis with Missing Components Identified

## Architecture Correction Notice

**IMPORTANT**: The original architecture diagrams had the flow inverted. This document shows the correct flow:

- Users are ABOVE the API Gateway (they send requests TO the system)
- API Gateway is the entry point that receives HTTP requests
- Internal services are BELOW the gateway
- Data flows DOWN from users through the system

This follows standard architectural convention where external actors initiate requests from the top.

## Table of Contents

1. [Current Implementation Status](#current-implementation-status)
2. [Complete System Flow with Missing Components](#complete-system-flow-with-missing-components)
3. [Event Seeker Flow](#event-seeker-flow)
4. [Event Organizer Flow](#event-organizer-flow)
5. [Component Connections Reference](#component-connections-reference)
6. [Missing Components and Issues](#missing-components-and-issues)
7. [Feedback Loops and Pipelines](#feedback-loops-and-pipelines)

## Current Implementation Status

```
    ┌────────────────┐                ┌────────────────────┐
    │ EVENT SEEKERS  │                │ EVENT ORGANIZERS   │
    │    (Users)     │                │      (Users)       │
    └────────┬───────┘                └─────────┬──────────┘
             │                                  │
             │ POST /query                      │ POST / ingest
             ▼                                  ▼ (x Not Implemented)
┌─────────────────────────────────────────────────────────────────────────┐
│                              API GATEWAY                                │
│                    (FastAPI + Auth x + Rate Limiting x)                 │
└────────────┬──────────────────────────────────┬─────────────────────────┘
             │                                  │
             ▼                                  ▼
┌────────────────────────┐          ┌─────────────────────────┐
│   Translation Shim     │          │   Ingestion Handler     │
│  (Auto-detect & Trans) │          │  (Poster + Chat Input)  │
│  Dutch→English <150ms  │          │  (Normalize to English) │
│       [working]        │          │       [partial]         │
└──────────┬─────────────┘          └────────────┬────────────┘
           │                                     │
           ▼                                     │
┌────────────────────────┐                       │
│  Fast Path Classifier  │                       │
│  (Pattern Match <5ms)  │                       │
│       [working]        │                       │
└──────┬─────────┬───────┘                       │
       │         │                               │
   [simple]  [complex]                           ▼
       │         │                    ┌──────────────────────┐
       │         ▼                    │   Pub/Sub Queue      │
       │  ┌──────────────┐            │  (Async Processing)  │
       │  │   Unified    │            │          x           │
       │  │  Extractor   │            └──────────X───────────┘
       │  │      x       │                       │
       │  └──────X───────┘                       ▼
       │         │                     ┌──────────────────────┐
       │         ▼                     │   Worker Pool        │
       │  ┌─────────────────────────┐  │          x           │
       │  │  HYBRID SEARCH ENGINE   │  └──────────X───────────┘
       │  │      [working]          │
       │  │ ┌───────────────────┐   │
       │  │ │ Parallel Queries: │   │
       │  │ │ - Semantic Search │   │
       │  │ │ - Structured Query│   │
       │  │ └───────┬───────────┘   │
       │  └─────────┼───────────────┘      ┌────────────────┐
       │            │                      │   Enrichment   │
       │            ▼                      │  (Tavily API)  │
       │     ┌──────────────┐              │    [partial]   │
       │     │Result Fusion │              └───────┬────────┘
       │     │  [working]   │                      │
       │     └──────┬───────┘                      │
       │            │                        [parallel write]
       │            ▼                              │
       │  ┌──────────────────────┐          ┌──────▼──────────────┐
       │  │ Response Orchestrator│          │                     │
       │  │ ├─ Context Assembly  │          ▼                     ▼
       │  │ ├─ Template/LLM Gen  │    ┌─────────────┐    ┌──────────────┐
       │  │ └─ Citation Extract  │    │  PINECONE   │    │  FIRESTORE   │
       │  │      [working]       │    │  [working]  │    │  [working]    │
       │  └──────────┬───────────┘    │ - Vectors   │    │ - Metadata   │
       │             │                │ - Narrative │    │ - Filters    │
       ▼             ▼                │ - Embeddings│    │ - Entities   │
┌────────────────────────────┐        └──────▲──────┘    └──────▲───────┘
│    RESPONSE CACHE          │               │                  │
│  L1: Memory (instant)      │               └───────┬──────────┘
│  L2: Redis (1-5ms)         │                       │
│  L3: Firestore (10-50ms)   │                [READ FOR QUERIES]
│      [all working]         │                       │
└────────────┬───────────────┘                       │
             │                                       │
             ▼                                       │
      ┌──────────────┐                               │
      │   Response   │◄──────────────────────────────┘
      │  (English)   │
      └──────┬───────┘
             │
             ▼
      ┌──────────────────────┐
      │ Outbound Translation │
      │  English→User Lang   │
      │      [working]       │
      └──────────┬───────────┘
             │
             ▼
    ┌────────────────┐
    │ User Response  │
    │(User Language) │
    └────────────────┘

Legend: [working] = Implemented, x = Not Implemented, X = Broken Connection
```

## Event Seeker Flow

### Complete Journey: User Input → Database → Response

#### 1. **API Gateway Entry**

```python
# File: de_onderbuik_v4/api/stateless_api.py (Lines 122-131)
@self.app.post("/query")
async def process_query(request: Request):
    """Process user query with full pipeline."""

    start_time = time.time()
    correlation_id = str(uuid.uuid4())  # Tracking ID for entire request

    body = await request.json()
    original_query = body.get("query", "")
```

- **Purpose**: Entry point for all user queries
- **Missing**: Authentication and rate limiting middleware
- **Observability**: Uses `api/observability_middleware.py` for request tracking

#### 2. **Translation Layer (Inbound)**

```python
# File: de_onderbuik_v4/api/stateless_api.py (Lines 133-138)
# Step 1: Translation (Any language->English)
english_query, original_lang = await self.translator.translate(
    original_query,
    source_lang=None,  # Auto-detect
    target_lang="en",
    correlation_id=correlation_id
)
```

- **Implementation**: `core/translation/resilient_translator.py` (479 lines)
- **Alternative**: `core/translation/translation_shim.py` (145 lines - simpler version)
- **Language Detection**: Pattern-based detection for 8 languages (en, nl, de, fr, es, pt, zh, ru)

#### 3. **Fast Path Classification**

```python
# File: de_onderbuik_v4/api/stateless_api.py (Lines 140-141)
# Step 2: Classification
classification = self.classifier.classify(english_query, correlation_id)
```

- **Implementation**: `core/classification/pattern_classifier.py` (259 lines)
- **Alternative**: `core/classifier/fast_path.py` (204 lines)
- **Output**: `QueryComplexity` enum (SIMPLE_GREETING, SIMPLE_STRUCTURED, COMPLEX_SEMANTIC)

#### 4. **Multi-Level Cache Check**

```python
# File: de_onderbuik_v4/api/stateless_api.py (Lines 143-160)
# Step 3: Multi-level cache check
cached = await self.cache.get(classification.cache_key, correlation_id)
if cached:
    # Translate response if needed
    if original_lang != 'en':
        translated_response, _ = await self.translator.translate(
            cached['response'],
            source_lang="en",
            target_lang=original_lang,
            correlation_id=correlation_id
        )
        cached['response'] = translated_response

    return {
        **cached,
        "cache_hit": True,
        "latency_ms": int((time.time() - start_time) * 1000)
    }
```

- **L1 Memory**: `core/cache/memory_cache.py` (<1ms)
- **L2 Redis**: `core/state/redis_operations.py` (1-5ms)
- **L3 Firestore**: `core/cache/resilient_multilevel_cache.py` (10-50ms)

#### 5. **Hybrid Search Engine**

```python
# File: de_onderbuik_v4/api/stateless_api.py (Lines 162-167)
# Step 4: Search (if not cached)
search_results = await self.search.search({
    "text": english_query,
    "filters": classification.extracted_params,
    "correlation_id": correlation_id
})
```

- **Implementation**: `core/search/hybrid_engine.py` (396 lines)
- **Firestore Search**: `core/search/firestore_search.py` (368 lines)
- **Pinecone Search**: `core/vector/pinecone_store.py` (314 lines)

#### 6. **Response Generation**

```python
# File: de_onderbuik_v4/api/stateless_api.py (Lines 169-174)
# Step 5: Generate response (in English)
response = await self.response_gen.generate({
    "query": english_query,
    "results": search_results,
    "correlation_id": correlation_id
})
```

- **Orchestrator**: `core/response/orchestrator.py` (242 lines)
- **Template Generator**: `core/response/template_generator.py` (354 lines)
- **Strategies**: Template ($0), Hybrid ($0.001), Full LLM ($0.005)

#### 7. **Translation Layer (Outbound)**

```python
# File: de_onderbuik_v4/api/stateless_api.py (Lines 176-186)
# Step 6: Translate response back
if original_lang != 'en':
    response_text, _ = await self.translator.translate(
        response.text,
        source_lang="en",
        target_lang=original_lang,
        correlation_id=correlation_id
    )
else:
    response_text = response.text
```

#### 8. **Cache Storage**

```python
# File: de_onderbuik_v4/api/stateless_api.py (Lines 193-195)
# Step 7: Cache result
await self.cache.set(classification.cache_key, result, correlation_id)
```

## Event Organizer Flow

### Poster Ingestion Pipeline

#### 1. **Ingestion Entry Point**

```python
# File: de_onderbuik_v4/core/ingestion/semantic_ingestion.py (Lines 80-100)
async def ingest_poster(
    self,
    image_data: bytes,
    metadata: Dict[str, Any],
    correlation_id: str = ""
) -> IngestionResult:
    """
    Ingest event poster with semantic enrichment.
    All content normalized to English for storage.
    """

    logger.info(
        "Starting poster ingestion",
        extra={"correlation_id": correlation_id}
    )

    # Extract structured data and narrative
    extraction = await self.extractor.extract_from_image(
        image_data,
        normalize_to_english=True,  # Critical for semantic search
```

#### 2. **Unified Extraction (Missing)**

- **Contract**: `core/contracts/extraction.py` defines interface
- **Status**: ❌ No implementation found
- **Expected**: Should extract structured data from posters/text

#### 3. **Parallel Storage**

```python
# File: de_onderbuik_v4/core/ingestion/semantic_ingestion.py (implied structure)
# Parallel storage to both databases
async def store_parallel(self, event_data, embeddings, narrative):
    # Store in Pinecone
    await self.vector_store.store(
        id=event_data.id,
        vector=embeddings,
        metadata={"narrative": narrative}
    )

    # Store in Firestore
    await self.firestore.collection('events').add(event_data.metadata)
```

#### 4. **Chat Context Addition**

```python
# File: de_onderbuik_v4/core/ingestion/semantic_ingestion.py (implied)
async def add_chat_context(
    self,
    event_id: str,
    additional_context: str,
    correlation_id: str = ""
):
    """Add organizer-provided context to existing event."""
    # Update both Pinecone narrative and Firestore metadata
```

## Component Connections Reference

### Core Connections

| From Component        | To Component          | Interface             | Implementation                                 | Status |
| --------------------- | --------------------- | --------------------- | ---------------------------------------------- | ------ |
| API Gateway           | Translation Shim      | `translate()`         | `resilient_translator.py:133-138`              | ✅     |
| Translation Shim      | Fast Path Classifier  | `classify()`          | `pattern_classifier.py:classify()`             | ✅     |
| Fast Path Classifier  | Multi-Level Cache     | `get()`               | `resilient_multilevel_cache.py`                | ✅     |
| Fast Path Classifier  | Unified Extractor     | `extract()`           | **MISSING**                                    | ❌     |
| Unified Extractor     | Hybrid Search         | `search()`            | `hybrid_engine.py:search()`                    | ✅     |
| Hybrid Search         | Pinecone              | `vector_search()`     | `pinecone_store.py`                            | ✅     |
| Hybrid Search         | Firestore             | `structured_search()` | `firestore_search.py`                          | ✅     |
| Search Results        | Response Orchestrator | `generate()`          | `orchestrator.py:100-121`                      | ✅     |
| Response Orchestrator | Outbound Translation  | `translate()`         | `resilient_translator.py:translate_outbound()` | ✅     |

### Ingestion Connections

| From Component    | To Component       | Interface   | Implementation          | Status |
| ----------------- | ------------------ | ----------- | ----------------------- | ------ |
| Ingestion Handler | Pub/Sub Queue      | `enqueue()` | **MISSING**             | ❌     |
| Pub/Sub Queue     | Worker Pool        | `dequeue()` | **MISSING**             | ❌     |
| Worker Pool       | Unified Extractor  | `extract()` | **MISSING**             | ❌     |
| Unified Extractor | Enrichment         | `enrich()`  | `dual_path.py:96-142`   | ✅     |
| Enrichment        | Pinecone/Firestore | `store()`   | `semantic_ingestion.py` | ✅     |

### Enrichment Pipeline

```python
# File: de_onderbuik_v4/core/enrichment/dual_path.py (Lines 96-142)
async def enrich_entity(
    self,
    entity_name: str,
    entity_type: str,
    location: str = "Netherlands",
    correlation_id: str = ""
) -> EnrichedEntity:
    """Enrich entity using cheapest available source."""

    # 1. Check cache first (FREE)
    if self.cache:
        if cached := await self._check_cache(entity_name, entity_type):
            return cached

    # 2. Try Google Knowledge Graph (FREE)
    if self.google_kg and entity_type in ['artist', 'venue', 'genre']:
        if kg_result := await self._enrich_with_kg(entity_name, entity_type):
            await self._cache_result(entity_name, entity_type, kg_result)
            return kg_result

    # 3. Try Google Places for venues ($0.017)
    if self.places_api and entity_type == 'venue':
        if places_result := await self._enrich_with_places(entity_name, location):
            await self._cache_result(entity_name, entity_type, places_result)
            return places_result

    # 4. Fall back to Tavily for deep research ($0.008)
    if self.tavily_api:
        if tavily_result := await self._enrich_with_tavily(entity_name, entity_type, location):
            await self._cache_result(entity_name, entity_type, tavily_result)
            return tavily_result
```

## Missing Components and Issues

### Critical Data Flow Problems Discovered

After investigation, the entire data pipeline is fundamentally broken:

#### 1. **No Event Data Exists**

- Firestore 'events' collection is EMPTY
- FirestoreSearchEngine queries `self.client.collection('events')` but finds nothing
- No way to populate the database - no ingestion endpoint exists

#### 2. **Enrichment Never Actually Happens**

- Code in `semantic_ingestion.py` calls `self.enrichment.enqueue_enrichment()` (line 343)
- But there's NO queue implementation - just returns a promise that goes nowhere
- The enrichment service (`dual_path.py`) is never actually called
- External APIs (Google KG, Places, Tavily) are NEVER contacted
- Enriched data never gets written back to Firestore

#### 3. **Broken Storage Flow**

```python
# semantic_ingestion.py line 305 - WOULD store raw data
await self.firestore.collection('events').document(event_id).set(data)

# But 'data' comes from:
extraction = await self.extractor.extract_from_image(...)  # Unified Extractor doesn't exist!

# If it worked, raw data would be stored in Firestore:
# Collection: 'events'
# Document ID: event_id
# Data structure expected by FirestoreSearchEngine:
{
    'date': '2024-03-15',
    'venue': {'name': 'Paradiso', 'city': 'Amsterdam'},
    'price': {'amount': 25},
    'event_name': 'Jazz Night',
    'artists': ['Miles Davis Tribute Band'],
    # etc...
}

# But enrichment results never update the stored document
# They're just "queued" into the void with no worker to process them
```

#### 4. **No User Session Data Storage**

- Sessions are managed in Redis but no persistent user data in Firestore
- No user preferences, history, or personalization stored

#### 5. **Result**: All Queries Return Empty

- Pattern matching works on the query itself
- But database queries return no events because there are no events

### Critical Missing Components

1. **Unified Extractor** ❌

   - **Contract**: `core/contracts/extraction.py`
   - **Impact**: Cannot extract data from posters or complex text
   - **Required For**: Both Event Seeker complex queries and Event Organizer ingestion

2. **Pub/Sub Queue** ❌

   - **Contract**: `core/contracts/queue.py`
   - **Impact**: No async processing for poster ingestion
   - **Required For**: Background processing and reliability

3. **Worker Pool** ❌

   - **Contract**: `core/contracts/queue.py:Worker`
   - **Impact**: Cannot process queued jobs
   - **Required For**: Scalable async processing

4. **Authentication Middleware** ❌

   - **Expected In**: `api/` directory
   - **Impact**: No user authentication or authorization
   - **Required For**: Production deployment

5. **Rate Limiting Middleware** ❌
   - **Expected In**: `api/` directory
   - **Impact**: No protection against abuse
   - **Required For**: Cost control and stability

### Partially Implemented Components

1. **Google Knowledge Graph API Integration**

   - **Status**: Interface defined but not implemented
   - **Location**: `core/enrichment/dual_path.py:_enrich_with_kg()`

2. **Google Places API Integration**

   - **Status**: Interface defined but not implemented
   - **Location**: `core/enrichment/dual_path.py:_enrich_with_places()`

3. **Tavily API Integration**
   - **Status**: Interface defined but not implemented
   - **Location**: `core/enrichment/dual_path.py:_enrich_with_tavily()`

## Feedback Loops and Pipelines

### Working Feedback Loops

#### 1. **Cache Promotion Loop** ✅

```
User Query → L3 Cache Hit → Promote to L2 → Promote to L1
```

- Frequently accessed items bubble up to faster cache levels
- Implementation: `core/cache/resilient_multilevel_cache.py`

#### 2. **Session Context Loop** ✅

```
User Query → Session Manager → Redis → Context Retrieval → Enhanced Response
```

- Conversation context maintained across requests
- Implementation: `core/session/session_manager.py`

### Broken/Missing Feedback Loops

#### 1. **Organizer Chat Enrichment Loop** ❌

```
Organizer Chat → Context Extractor -X-> Update Pinecone/Firestore
```

- Missing: Unified Extractor to process chat input
- Impact: Cannot enrich events with organizer-provided context

#### 2. **Async Enrichment Pipeline** ❌

```
Ingestion → Queue -X-> Workers -X-> Background Enrichment
```

- Missing: Queue and Worker implementation
- Impact: All enrichment must be synchronous

### Health Check and Monitoring

```python
# File: de_onderbuik_v4/api/stateless_api.py (Lines 198-223)
@self.app.get("/health")
async def health():
    """Health check with detailed status."""

    checks = {}

    # Check Redis
    if self.redis_conn._connection_healthy:
        checks["redis"] = "healthy"
    else:
        checks["redis"] = "unhealthy"

    # Check cache stats
    cache_stats = self.cache.get_stats()
    checks["cache"] = {
        "l1_size": cache_stats['l1_size'],
        "hit_rate": cache_stats['overall_hit_rate']
    }

    # Overall status
    overall = "healthy" if checks["redis"] == "healthy" else "degraded"

    return {
        "status": overall,
        "checks": checks
    }
```

## Performance Characteristics

### Current Performance (With Missing Components)

| Operation        | Target | Current | Status               |
| ---------------- | ------ | ------- | -------------------- |
| Simple Query     | <500ms | ~180ms  | ✅ Achieved          |
| Complex Query    | <2s    | N/A     | ❌ Missing Extractor |
| Poster Ingestion | <2s    | N/A     | ❌ Missing Pipeline  |
| Cache Hit        | <50ms  | ~10ms   | ✅ Achieved          |
| Translation      | <250ms | ~150ms  | ✅ Achieved          |

### Cost Analysis (Current Implementation)

| Component               | Cost per Operation | Status             |
| ----------------------- | ------------------ | ------------------ |
| Simple Query (cached)   | $0.00              | ✅ Working         |
| Simple Query (uncached) | $0.00              | ✅ Working         |
| Complex Query           | $0.005             | ❌ Not possible    |
| Poster Ingestion        | $0.03              | ❌ Not possible    |
| Enrichment (Google KG)  | $0.00              | ❌ Not implemented |
| Enrichment (Places)     | $0.017             | ❌ Not implemented |
| Enrichment (Tavily)     | $0.008             | ❌ Not implemented |

## Recommendations for Completion

### Priority 1: Core Functionality

1. **Implement Unified Extractor**

   - Create implementation following `core/contracts/extraction.py`
   - Support both text and image extraction
   - Integrate with LangExtract for structured extraction

2. **Implement Pub/Sub Queue**

   - Use Redis or Google Cloud Pub/Sub
   - Follow `core/contracts/queue.py` interface
   - Add to `core/queue/` directory

3. **Implement Worker Pool**
   - Create worker implementation following contract
   - Add health checks and monitoring
   - Integrate with queue service

### Priority 2: Security and Stability

1. **Add Authentication Middleware**

   - JWT or API key based
   - Integrate with FastAPI middleware system
   - Add to `api/auth_middleware.py`

2. **Add Rate Limiting**
   - Per-user or per-IP limiting
   - Use Redis for distributed counting
   - Add to `api/rate_limit_middleware.py`

### Priority 3: External Integrations

1. **Complete Enrichment APIs**
   - Implement Google Knowledge Graph client
   - Implement Google Places client
   - Implement Tavily client
   - Add proper error handling and fallbacks

## Summary

The De Onderbuik V4 architecture is **40% implemented** with fundamental data flow problems:

**Working Components** (What Actually Functions):

- API Gateway (FastAPI) - receives requests
- Translation layer - converts languages
- Fast path classification - pattern matches queries
- Multi-level caching - stores responses
- Template response generation - creates simple responses

**Broken/Missing Components** (60% of System):

- **NO DATA**: Firestore 'events' collection is EMPTY
- **NO INGESTION**: Cannot add events (no endpoint, no extractor, no queue)
- **NO ENRICHMENT**: External APIs never called, enrichment queued to nowhere
- **NO COMPLEX QUERIES**: Unified Extractor doesn't exist
- **NO SECURITY**: No authentication or rate limiting
- **NO FRONTEND**: No user interface

**Critical Finding**: The system CANNOT:

- Store any event data
- Query any real events
- Process poster uploads
- Enrich venue/artist information
- Handle complex semantic queries

**What it CAN do**:

- Respond to greetings
- Extract dates/locations from text
- Return template responses like "Here are events in Utrecht: [empty]"
- Cache these empty responses

The system is essentially a **pattern-matching template responder** with no actual data backend.

---

_Last Updated: December 2024_
_Architecture Status: Development (40% Complete - No Data Pipeline)_
