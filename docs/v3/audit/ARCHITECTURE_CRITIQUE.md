# De Onderbuik v3 Architecture Critique & Solutions

## Overview

After rigorous analysis of the De Onderbuik v3 architecture against production scenarios, this document identifies critical flaws and provides battle-tested solutions. The core issue is an **inverted data hierarchy** where derived narratives serve as primary storage while critical metadata becomes secondary, creating systemic fragility.

## 1. Core Flaw: Metadata as an Afterthought

### Problem: Data Drift & Query Failures

**Affected Components:**

- `de_onderbuik_v3/ai/graphs/ingestion.py` - Ingestion pipeline sequence
- `de_onderbuik_v3/ai/extractors/` - Metadata extraction logic
- `de_onderbuik_v3/storage/` - Context storage implementation

**Issue Analysis:**

The ingestion pipeline generates narratives first (D1), then extracts metadata (D2) from them, which is catastrophic for precision:

- **Real-world example**: Poster says "€35-45 (early bird/sold out)". LLM narrative: "Tickets €35 early bird (sold out), €45 door"
  - LangExtract outputs: `{price_min: 35, price_max: 45}`
  - **User query "events under €40" returns this event** – but tickets are actually sold out
  - **Root cause**: Metadata extraction sees only what the LLM decided to include, not source truth

**Context merging breaks metadata** in `de_onderbuik_v3/ai/context/assembler.py`:

```python
# Source A metadata: {price_min: 35, status: "available"}
# Source B metadata: {price_min: 40, status: "sold_out"}
# Merged result? → Undefined! (Likely averages to price_min=37.5, status="available")
```

### Solution: Ground Truth Hierarchy Fix

**Implementation in `de_onderbuik_v3/ai/extractors/`:**

1. **Metadata-first ingestion pipeline**:

   ```python
   def extract_metadata(raw_input: str) -> dict:
       # Step 1: Regex for prices/dates (reliable)
       prices = regex_prices(raw_input)  # e.g., "€35-45" → {min:35, max:45, dynamic_pricing:True}

       # Step 2: LLM for complex fields with strict schema
       llm_output = openrouter.invoke(
           prompt=f"Extract ONLY fields matching schema: {SCHEMA}\nInput: {raw_input}",
           response_format=JSON_SCHEMA
       )
       return validate_with_confidence(llm_output)
   ```

2. **Conflict resolution protocol** in `de_onderbuik_v3/ai/context/assembler.py`:

   ```python
   def resolve_conflicts(new_data: dict, existing: dict) -> dict:
       if new_data["price_min"] != existing["price_min"]:
           # Prioritize: 1) Source with higher confidence 2) Most recent timestamp
           if new_data["extraction_confidence"] > existing["extraction_confidence"]:
               return new_data
           elif new_data["timestamp"] > existing["timestamp"]:
               return new_data
           else:
               queue_human_review(new_data, existing)
               return existing
   ```

3. **Narratives as rendered views** in `de_onderbuik_v3/services/`:
   ```python
   def render_narrative(metadata: dict) -> str:
       template = templates[metadata["type"]]  # e.g., "event.jinja"
       return jinja2.render(template, data=metadata)
   ```

## 2. Data Integrity Crisis: Uncontrolled Enrichment

### Problem: Narrative Corruption

**Affected Components:**

- `de_onderbuik_v3/workers/enrichment/` - Background enrichment workers
- `de_onderbuik_v3/ai/search/tavily_client.py` - External data integration
- `de_onderbuik_v3/storage/cache/` - Context storage

**Issue Analysis:**

Appending enrichment data to narratives corrupts context:

- Tavily finds "Nils Frahm released 'Tripping with Wire' in 2024" → appended to context
- But actual album is "Tripping with Wire" (2023). **Error is now permanently stored**
- No versioning: `enrichment_level: float` is useless for auditing

### Solution: Append-Only Metadata Ledger

**Implementation in `de_onderbuik_v3/workers/enrichment/`:**

1. **Enrichment as append-only events**:

   ```json
   {
     "doc_id": "event_123",
     "source": "tavily",
     "query": "Nils Frahm recent albums",
     "result": "Album: 'Tripping with Wire', 2024",
     "validation_status": "pending",
     "timestamp": "2024-03-10T12:00:00Z"
   }
   ```

2. **Context materialization at query time** in `de_onderbuik_v3/ai/context/assembler.py`:

   ```python
   def get_context(doc_id: str) -> str:
       metadata = firestore.get(f"metadata/{doc_id}")
       enrichments = firestore.query(
           "enrichment_events",
           where={"doc_id": doc_id, "validation_status": "approved"},
           order_by="timestamp DESC",
           limit=5
       )
       return render_narrative(metadata, enrichments)
   ```

3. **Automated validation hooks** in `de_onderbuik_v3/workers/enrichment/validator.py`:
   ```python
   def validate_album(event: dict) -> bool:
       artist = event["result"].split(" ")[0]
       # Cross-check with MusicBrainz API
       return musicbrainz.verify_album(artist, event["result"])
   ```

## 3. Query Reliability: Hybrid Retrieval Issues

### Problem: Stale Metadata & Context Drowning

**Affected Components:**

- `de_onderbuik_v3/ai/search/` - Query processing
- `de_onderbuik_v3/storage/vector/` - Vector database integration
- `de_onderbuik_v3/ai/graphs/conversation.py` - Response generation

**Issue Analysis:**

- **Metadata filtering uses stale data**: `event_date` reflects ingestion time, not current reality
- **Context assembly drowns key details**: Summarizing 10 contexts buries "Paradiso: sold out tonight"

### Solution: Query-Aware Context Pipeline

**Implementation in `de_onderbuik_v3/ai/search/`:**

1. **Query intent classification**:

   ```python
   INTENT_SCHEMA = {
       "price": ["under €40", "cheapest", "ticket cost"],
       "availability": ["sold out", "available", "get tickets"],
       "history": ["founded", "past events", "history"]
   }
   intent = classify_query(user_query, INTENT_SCHEMA)
   ```

2. **Intent-specific context assembly**:
   ```python
   if intent in ["price", "availability"]:
       # Bypass narratives - use REALTIME data
       realtime_data = venue_api.get_status(metadata["venue_id"])
       context = f"Current status: {realtime_data['tickets']}. "
       context += render_narrative(metadata, include_prices=True)
   else:
       context = get_cached_narrative(doc_id)
   ```

## 4. Performance Anti-Patterns

### Problem: Caching & Async Issues

**Affected Components:**

- `de_onderbuik_v3/storage/cache/` - Multi-tier cache system
- `de_onderbuik_v3/workers/` - Background processing
- `de_onderbuik_v3/core/jobs/` - Job management

**Issue Analysis:**

- **3-tier cache promotes stale data**: Cached narratives don't reflect metadata updates
- **Async enrichment starves critical paths**: Background jobs hammer Firestore during peak hours

### Solution: Intent-Aware Cache + Priority Queues

**Implementation in `de_onderbuik_v3/storage/cache/`:**

1. **Cache structure**:

   ```python
   # Redis keys:
   # meta:event_123:price → "€35 (sold out) | last_updated: 2024-03-10T12:01Z"
   # meta:event_123:history → "Historic church converted in 1968... | version: 2.1"
   ```

2. **Cache population** in `de_onderbuik_v3/storage/cache/specialized/`:

   ```python
   def update_cache(doc_id, metadata):
       # Generate price snippet ONLY if price changed
       if "price" in changed_fields:
           snippet = render_price_snippet(metadata)
           redis.setex(f"meta:{doc_id}:price", 300, snippet)  # 5-min TTL
   ```

3. **Async job prioritization** in `de_onderbuik_v3/workers/queue_manager.py`:

   ```python
   # High-priority (ingestion path)
   cloud_tasks.create_task(
       queue="ingestion-priority",
       task={"type": "metadata_extraction", "payload": raw_input},
       dispatch_deadline=10
   )

   # Low-priority (enrichment)
   cloud_tasks.create_task(
       queue="background-enrichment",
       task={"type": "tavily_search", "doc_id": doc_id},
       rate_limits={"max_concurrent": 5}
   )
   ```

## 5. Schema Rigidity & Vendor Lock-in

### Problem: Inflexible Metadata & Single Points of Failure

**Affected Components:**

- `de_onderbuik_v3/core/models/` - Data models
- `de_onderbuik_v3/ai/config/models.py` - AI model configuration
- `de_onderbuik_v3/storage/vector/pinecone_client.py` - Vector database client

**Issue Analysis:**

- **Firestore schema can't handle edge cases**: `price_min`/`price_max` fails for dynamic pricing
- **No fallback for embedding failures**: If OpenRouter is down, semantic search breaks completely

### Solution: Dynamic Metadata + Circuit Breakers

**Implementation in `de_onderbuik_v3/core/models/`:**

1. **Flexible metadata storage**:

   ```json
   {
     "structured": {
       "date": "2024-03-15",
       "venue": "Paradiso"
     },
     "dynamic": {
       "price_model": "dynamic",
       "price_range": [20, 50],
       "price_source": "venue_api"
     }
   }
   ```

2. **Embedding fallback strategy** in `de_onderbuik_v3/ai/config/models.py`:
   ```python
   @circuit_breaker(fail_max=5, reset_timeout=60)
   def generate_embeddings(text: str):
       try:
           return openrouter.embed(text)
       except:
           # Fallback to local miniLM
           return local_embeddings.generate(text)
   ```

## Recommended Implementation Priority

### Phase 1: Foundation Fix (2-3 weeks)

**Target:** `de_onderbuik_v3/ai/extractors/` and `de_onderbuik_v3/storage/`

1. Implement metadata-first ingestion pipeline
2. Add conflict resolution for duplicate data
3. Convert narratives to rendered views

### Phase 2: Query Reliability (1-2 weeks)

**Target:** `de_onderbuik_v3/ai/search/` and `de_onderbuik_v3/ai/graphs/`

1. Add query intent classification
2. Implement realtime status checks for critical fields
3. Create intent-specific context assembly

### Phase 3: Performance & Resilience (1-2 weeks)

**Target:** `de_onderbuik_v3/storage/cache/` and `de_onderbuik_v3/workers/`

1. Rebuild cache as snippet-based system
2. Add priority queues for async jobs
3. Implement circuit breakers and fallbacks

## Conclusion

The v3 architecture optimizes for ingestion flexibility at the cost of query reliability. In event discovery, **users forgive slow responses but never wrong prices**. The proposed fixes sacrifice some ingestion simplicity to guarantee precision where it matters most.

**Key Principle**: Metadata must anchor the system; narratives are just how we present it to LLMs.
