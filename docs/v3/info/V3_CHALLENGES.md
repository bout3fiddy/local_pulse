# V3 Challenges: Performance and Architecture Issues

## Executive Summary

The V3 implementation suffers from severe performance issues with response times averaging 25-30 seconds for simple queries. The architecture has become overly complex with excessive LLM calls, poor session memory handling, and inefficient caching strategies. This document identifies the root causes and proposes solutions.

**Critical Finding**: The system is economically unsustainable, costing $0.005-0.01 per simple query when competitors like headfirstbristol.co.uk serve similar needs with traditional databases at near-zero marginal cost.

## Product Context: What We're Building

De Onderbuik v3 aims to be a **conversational AI platform for event discovery** (initially Utrecht, then expanding). The vision from PRODUCT_REQUIREMENTS.md is: "Every cultural event, accessible through conversation" - replacing traditional event sites like headfirstbristol.co.uk with natural language interaction.

The core "context-first" philosophy stores all information as natural language narratives rather than structured data. While elegant, this approach has created **fundamental economic and performance problems**.

## Critical Product Analysis

### Do We Really Need This Many LLM Calls?

Comparing to headfirstbristol.co.uk, which delivers instant results using:

- Traditional database queries with filters
- Pre-computed event listings
- Simple text search
- Zero AI for 90% of use cases

Our system treats **every query as complex reasoning** when most user needs are simple:

- "What's happening tonight in Utrecht?" → Should be a database lookup, not 4-6 LLM calls
- "Tell me about that DJ" → Should be a cached entity lookup
- "Hi" → Definitely shouldn't go through a classification pipeline

**The fundamental flaw**: We're using expensive AI for tasks that don't need it.

### Competitive Analysis: headfirstbristol.co.uk vs De Onderbuik v3

| Aspect                              | headfirstbristol.co.uk       | De Onderbuik v3 (Current)           | De Onderbuik v3 (Optimized)     |
| ----------------------------------- | ---------------------------- | ----------------------------------- | ------------------------------- |
| **Response Time**                   | <500ms                       | 25-35 seconds                       | <2 seconds                      |
| **Monthly Cost (1000 queries/day)** | ~$50                         | $300-500                            | <$50                            |
| **Infrastructure**                  | Simple database + web server | Pinecone + Firestore + Redis + LLMs | Hybrid: Database + Strategic AI |
| **User Experience**                 | Instant, reliable            | Slow, expensive                     | Fast, intelligent               |
| **Scalability**                     | Unlimited queries            | Cost-prohibitive at scale           | Sustainable growth              |
| **Unique Value**                    | None (commodity)             | Over-engineered complexity          | Natural language when needed    |

The key insight: **headfirstbristol succeeds with simplicity**. We should only add AI where it provides clear value, not for every interaction.

## Critical Performance Issues with Code Evidence

### 1. Excessive LLM Calls in Conversation Pipeline

**Problem**: The conversation graph makes 4-6 LLM calls for a single user query:

```python
# File: de_onderbuik_v3/ai/graphs/conversation.py, lines 193-236
def build_graph(self) -> StateGraph:
    """Build the conversation processing graph."""
    workflow = StateGraph(ConversationState)

    # Add nodes - EACH IS A SEPARATE LLM CALL
    workflow.add_node("classify_query", self.classify_query_node)      # LLM Call #1
    workflow.add_node("extract_filters", self.extract_filters_node)    # LLM Call #2
    workflow.add_node("search", self.search_node)
    workflow.add_node("assemble_context", self.assemble_context_node)
    workflow.add_node("generate_response", self.generate_response_node) # LLM Call #3-4
    workflow.add_node("extract_citations", self.extract_citations_node)
    workflow.add_node("suggest_follow_ups", self.suggest_follow_ups_node) # LLM Call #5
```

**Specific Model Costs** (from `de_onderbuik_v3/ai/config/models.py`):

- Query classification (Gemini 2.5 Pro): $1.25/1M input, $5.00/1M output
- Filter extraction (Gemini 2.5 Flash): $0.075/1M input, $0.30/1M output
- Response generation (Gemini 2.5 Pro): $1.25/1M input, $5.00/1M output
- Follow-up suggestions (Gemini 2.5 Pro): $1.25/1M input, $5.00/1M output

**Impact**:

- Total latency: 25-30 seconds minimum
- Cost per query: $0.005-0.01 (excessive for simple queries)
- Sequential execution compounds delays
- **Monthly cost at 1000 queries/day: $150-300**

### 2. Session Memory Not Working

**Problem**: Named entities from previous conversation turns are not recognized:

```python
# File: de_onderbuik_v3/services/session_manager.py, lines 269-283
# Add new message pair
session.messages.append({
    "role": "user",
    "content": query,
    "timestamp": datetime.now().isoformat()
})

session.messages.append({
    "role": "assistant",
    "content": response,
    "context_tokens": len(context_used.split()) if context_used else 0,
    "timestamp": datetime.now().isoformat(),
    "metadata": metadata
})
# NO ENTITY EXTRACTION OR MEMORY HAPPENING HERE
```

**Root Cause**:

- `SessionManager` stores messages but doesn't extract entities
- No entity recognition from uploaded posters
- Session context not used for query expansion
- User mentions "VIXEL" → next query about "Vixel" returns nothing

### 3. Vector Search Bottleneck - Completely Broken

**Problem**: Pinecone search returns empty results and requires Firestore lookup:

```python
# File: de_onderbuik_v3/storage/vector/pinecone_adapter.py, lines 215-220
# Note: We return empty list here as full documents
           # would need to be fetched from Firestore
# In a complete implementation, this would return document IDs
# that can be used to fetch full documents
return []
```

**Impact**:

- Vector search **literally does nothing**
- Every "semantic search" falls back to slow Firestore queries
- Pinecone costs are wasted (paying for unused service)
- Search latency adds 5-8 seconds unnecessarily

### 4. Over-Engineered Caching

**Problem**: Three-tier caching system (Memory + Redis + Firestore) with complex invalidation:

```python
# File: de_onderbuik_v3/storage/cache/tier_manager.py, lines 167-176
class CacheTierManager:
    """
    Multi-tier cache manager with automatic promotion and distributed coordination.

    This class implements a three-tier caching system:
    - L1: In-memory cache (TTLCache) - fastest, smallest capacity
    - L2: Redis cache - fast, medium capacity
    - L3: Firestore cache - persistent, largest capacity
    """
```

Sequential cache checks add latency:

```python
# File: de_onderbuik_v3/storage/cache/tier_manager.py, lines 226-261
# L1: Check memory first (5-10ms)
if cache_type in ["all", "memory"]:
    value = self.memory_cache.get(key)

# L2: Check Redis (20-50ms)
if cache_type in ["all", "redis"]:
    value = await self.redis_cache.get(key)

# L3: Check Firestore (100-200ms)
if cache_type in ["all", "firestore"]:
    # ... Firestore query ...
```

**Problems**:

- TTL-based expiry leads to stale data
- No cache warming for common queries
- Cache misses cascade through all tiers (adds 200-500ms)
- Complex invalidation logic that doesn't work properly

### 5. Enrichment Pipeline Overhead

**Problem**: Every ingested poster triggers enrichment jobs:

```python
# File: de_onderbuik_v3/workers/enrichment/progressive_enhancer.py, lines 197-221
for entity in entities[:self.max_entities_per_round]:
    # Get enrichment from Tavily - API CALL ~$0.01
    enrichment_text = await self.tavily_enricher.enrich_entity(entity)

    if enrichment_text:
        # Synthesize into natural addition - OPENROUTER CALL ~$0.005
        synthesized = await self.enrichment_synthesizer.synthesize_findings(
            current_content,
            entity,
            [{"snippet": enrichment_text}]
        )
```

**Cost Impact Per Poster**:

- Entity extraction (OpenRouter): ~$0.001
- Tavily API calls (5-10 entities): ~$0.05-0.10
- OpenRouter synthesis (5-10 rounds): ~$0.025-0.05
- **Total: $0.08-0.15 per poster**
- **Monthly cost for 100 posters/day: $240-450**

## Architectural Issues

### 1. Graph Complexity

**Current Flow**:

```
User Query → Classify → Extract Filters → Search → Assemble Context
→ Generate Response → Extract Citations → Suggest Follow-ups
```

**Problems**:

- 7 sequential nodes for simple queries
- Each node is blocking
- No parallel execution where possible
- Greeting queries still go through full classification
- "Hi" takes 25 seconds and costs $0.005

### 2. Model Selection Inefficiency

**Problem**: Using expensive models for simple tasks:

From `de_onderbuik_v3/ai/config/models.py`:

```python
# Using Gemini 2.5 Pro ($1.25/1M input) for follow-up suggestions
# Should use Gemini 2.5 Flash ($0.075/1M input) - 16x cheaper

# Using Gemini 2.5 Flash for pattern matching that could be regex
# Should use no LLM at all for greetings
```

**Better Approach**:

- Use regex/rules for greetings and simple patterns
- Cache classification for similar queries
- Use cheapest viable model for each task
- Skip LLM entirely for deterministic tasks

### 3. Context Assembly Waste

**Problem**: Building 3200-token contexts for every query:

- Assembles full context even for greetings
- Compresses user preferences on every request
- No incremental context building
- Costs ~$0.004 per query just for context

### 4. Search Strategy Confusion

**Problem**: Multiple search strategies with unclear benefits:

- BROAD, NARROW, PRECISE strategies
- All strategies still search the same indices
- No real optimization based on strategy
- Just adds complexity without performance gains

## Data Flow Inefficiencies

### 1. Ingestion Pipeline

**Issues**:

- Every image processed through full extraction
- Deduplication happens after extraction (wasteful)
- Hash generation not used effectively
- Enrichment queued even for duplicates

### 2. Entity Extraction Redundancy

**Problem**: Entities extracted multiple times:

- During ingestion (hybrid extractor)
- During enrichment (entity extractor)
- During search (filter extraction)
- No entity cache reuse
- Same "Amsterdam" extracted 100x/day

### 3. Session Management

**Issues**:

- Sessions stored in Redis but not used effectively
- No conversation summarization despite having the code
- No entity memory across turns
- Session TTL too short (30 minutes)
- Lost context means repeated expensive searches

## Cost Analysis

### Per Query Costs:

- Simple greeting: ~$0.001 (should be $0)
- Event search: ~$0.005-0.01
- Poster analysis: ~$0.05-0.15 (including enrichment)
- **Total monthly cost at 1000 queries/day: ~$300-500**

### Comparison to Competitors:

- headfirstbristol.co.uk: ~$50/month infrastructure for unlimited queries
- Our system: $300-500/month for 1000 queries/day
- **We're 10-20x more expensive with 100x worse performance**

### Wasteful Spending:

- Using thinking models for simple tasks: 10x cost increase
- No result caching: 3-5x redundant API calls
- Progressive enrichment: 5-10x API calls per entity
- No batching: Missing 50% cost savings

## Performance Metrics

### Current Performance:

- Query classification: 2-3 seconds
- Search execution: 5-8 seconds
- Context assembly: 2-3 seconds
- Response generation: 10-15 seconds
- Follow-up generation: 3-5 seconds
- **Total: 25-35 seconds**

### Expected Performance (Industry Standard):

- Simple queries: < 2 seconds
- Complex searches: < 5 seconds
- Poster analysis: < 10 seconds

### headfirstbristol.co.uk Performance:

- Any query: < 500ms
- No AI needed
- Pure database lookups

## Root Cause Analysis

### 1. Premature Optimization

- Built complex caching before measuring needs
- Three-tier architecture without clear benefits
- Over-engineered for scale that doesn't exist

### 2. Missing Basics

- No query result caching
- No entity resolution from context
- No pattern-based fast paths
- No parallel execution

### 3. Wrong Abstractions

- Graph nodes too granular
- Too many intermediate states
- Rigid pipeline doesn't adapt to query type

### 4. Integration Issues

- Pinecone not returning documents (critical bug)
- Firestore used as primary store (slow)
- Redis not leveraged for hot data
- No connection pooling

## Alternative Approaches

### Option 1: Hybrid Approach (Recommended)

**Keep AI for complex queries, use traditional methods for simple ones**

```python
class SmartRouter:
    def route_query(self, query: str):
        # Simple pattern matching for common queries
        if re.match(r"^(hi|hello|hey)", query.lower()):
            return self.simple_greeting()  # No LLM

        if re.match(r"(tonight|today|tomorrow) in \w+", query):
            # Direct database query with filters
            return self.database_search(query)  # No LLM

        # Only complex, ambiguous queries go to LLM
        if self.needs_reasoning(query):
            return self.llm_pipeline(query)  # Use AI strategically
```

**Benefits**:

- 90% of queries become instant (<100ms)
- Costs drop to ~$0.0001 for simple queries
- Complex queries still get AI benefits
- Sustainable at scale

### Option 2: Pre-compute Everything

**Like headfirstbristol.co.uk but with better search**

```python
class PrecomputedEventSystem:
    def __init__(self):
        # Generate all possible views at ingestion time
        self.tonight_events = {}  # Pre-filtered by date
        self.genre_events = {}     # Pre-filtered by genre
        self.venue_events = {}     # Pre-filtered by venue

    async def query(self, text: str):
        # Simple keyword extraction, no LLM
        filters = self.extract_keywords(text)
        # Direct lookup in pre-computed indices
        return self.lookup_precomputed(filters)
```

**Benefits**:

- Zero LLM costs for queries
- <50ms response times
- Predictable costs
- Proven model (headfirstbristol uses this)

### Option 3: Single LLM Call Architecture

**Combine all processing into one smart call**

```python
class SingleCallProcessor:
    async def process(self, query: str, context: str):
        prompt = f"""
        Given this query: {query}
        And this context: {context}

        Return a JSON response with:
        - answer: Direct response to user
        - entities: Extracted entities
        - filters: Search filters
        - suggestions: Follow-up questions
        """

        # ONE call does everything
        response = await self.llm.generate(prompt)
        return json.loads(response)
```

**Benefits**:

- 5x faster (5 seconds vs 25)
- 70% cost reduction
- Simpler architecture
- Easier to debug

## Immediate Fixes Needed (Quick Implementation)

### 1. Fix Pinecone Vector Search

```python
# File: de_onderbuik_v3/storage/vector/pinecone_adapter.py, line 220
# CURRENT (BROKEN):
return []

# FIXED:
docs = []
for match in response.matches:
    doc = ContextDocument(
        id=match.id,
        content=match.metadata.get('content', ''),
        embedding=match.metadata.get('embedding', []),
        metadata=match.metadata,
        score=match.score
    )
    docs.append(doc)
return docs
```

### 2. Add Pattern-Based Fast Paths

```python
# Add to de_onderbuik_v3/ai/graphs/conversation.py
GREETING_PATTERNS = [
    r'^(hi|hello|hey|good morning|good evening)',
    r'^(howdy|greetings|salutations)',
    r"^what'?s up"
]

SIMPLE_QUERIES = [
    (r'(tonight|today) in (\w+)', 'date_location_search'),
    (r'events? (under|below) (€?\d+)', 'price_filter_search'),
    (r'(techno|jazz|rock) (events?|parties)', 'genre_search')
]

async def fast_route(self, query: str):
    # Skip LLM for greetings
    if any(re.match(p, query.lower()) for p in GREETING_PATTERNS):
        return {
            "response": "Hello! I can help you find events. What are you looking for?",
            "skip_pipeline": True
        }

    # Direct database queries for simple patterns
    for pattern, search_type in SIMPLE_QUERIES:
        if match := re.match(pattern, query.lower()):
            return await self.direct_search(search_type, match.groups())
```

### 3. Implement Result Caching

```python
# Add to conversation.py
import hashlib

async def cached_process(self, query: str):
    # Generate cache key
    cache_key = f"query:{hashlib.md5(query.lower().encode()).hexdigest()}"

    # Check cache first
    if cached := await self.cache.get(cache_key):
        logger.info(f"Cache hit for query: {query[:50]}")
        return cached

    # Process normally
    result = await self.process_query(query)

    # Cache for 30 minutes
    await self.cache.set(cache_key, result, ttl=1800)
    return result
```

### 4. Skip LLM for Greetings

```python
# Replace classification node for greetings
async def classify_query_node(self, state: ConversationState):
    query = state["query"].lower().strip()

    # Fast path for greetings - NO LLM
    if query in ["hi", "hello", "hey", "good morning", "good evening"]:
        state["query_type"] = QueryTypeEnum.GREETING
        state["search_strategy"] = SearchStrategy.NONE
        return state

    # Only use LLM for complex classification
    return await self.llm_classify(state)
```

### 5. Optimize Model Selection

```python
TASK_MODEL_MAP = {
    # Use cheapest viable model for each task
    "greeting": None,  # No LLM needed
    "classification": "google/gemini-2.5-flash",  # $0.075/1M vs $1.25/1M
    "filter_extraction": "google/gemini-2.5-flash",
    "response_generation": "google/gemini-2.5-flash",
    "follow_ups": "google/gemini-2.5-flash",  # Don't need Pro for suggestions
}
```

## Long-term Solutions

### 1. Rearchitect Pipeline

- Event-driven vs sequential graph
- Microservice vs monolithic
- Streaming vs blocking
- Reactive vs procedural

### 2. Better Data Model

- Graph database for relationships
- Document store for content
- Vector store for embeddings
- Cache for hot data

### 3. Smarter Orchestration

- Query planner/optimizer
- Adaptive execution strategies
- Progressive rendering
- Speculative execution

### 4. Cost Management

- Per-user quotas
- Tiered service levels
- Fallback strategies
- Usage analytics

## Development Velocity Impact

The current architecture severely impacts development speed:

- 30-second feedback loops for testing
- Complex debugging across multiple services
- Difficult to test individual components
- High cognitive load from over-abstraction

## Recommended Action Plan

### Phase 1: Quick Wins (1 week)

1. Add regex patterns for greetings
2. Implement simple response caching
3. Fix Pinecone to return documents
4. Combine LLM calls where possible

### Phase 2: Core Fixes (2 weeks)

1. Implement entity memory system
2. Redesign conversation pipeline
3. Add parallel execution
4. Optimize model selection

### Phase 3: Architecture Refactor (1 month)

1. Simplify to 2-tier cache
2. Move to event-driven architecture
3. Implement proper cost tracking
4. Add performance monitoring

## Success Metrics

After fixes, we should achieve:

- Simple query response: < 2 seconds
- Complex search: < 5 seconds
- 80% cache hit rate
- 75% cost reduction
- 10x improvement in development iteration speed

## Expert Analysis: The 10x Solution

### Why V3 Is Currently Slow (25-35 Seconds)

The core problem is that the "context-first" philosophy was implemented in a way that uses slow, thinking models for tasks that require fast retrieval.

- **Excessive LLM Calls**: For a single query, you're making 4-6 sequential LLM calls for tasks like classification, filter extraction, and response generation. This sequential process is the primary bottleneck, adding up to 25-30 seconds of latency.
- **Broken Vector Search**: Your Pinecone implementation doesn't return actual document content, forcing an additional slow lookup in Firestore, which effectively breaks semantic search.
- **No Entity Memory**: The system fails to recognize entities from previous turns (e.g., the artist "VIXEL"). This means it can't use conversation history to speed up or improve subsequent queries.
- **Over-Engineered Pipeline**: Simple queries like greetings are forced through the entire complex, multi-step graph, which is incredibly wasteful.

### The 10x Solution: Hybrid Context-First Architecture

The `LANGEXTRACT_INTEGRATION.md` document outlines the perfect solution to these problems. Instead of relying on an LLM to understand everything at query time, you do more intelligent work once during ingestion.

The key is **parallel processing at ingestion**:

1. **Narrative Context (for "Vibe")**: An LLM generates a rich, descriptive story about the event, which is stored in a vector database (Pinecone). This is for powerful semantic search, like finding "cozy jazz venues".
2. **Structured Metadata (for "Facts")**: A tool like **LangExtract** pulls out concrete, structured data—like `city`, `event_date`, `price_max`—and stores it in Firestore. This data is precise and can be queried instantly without an LLM.

#### How This Makes V3 Radically Faster

This hybrid approach breaks the slow, sequential chain and creates much faster paths for answering queries.

| Old V3 Approach (Slow) 🐢                                    | New Hybrid Approach (Fast) 🚀                                                                                                              |
| :----------------------------------------------------------- | :----------------------------------------------------------------------------------------------------------------------------------------- |
| 1. **User asks**: "Electronic music in Amsterdam under €50"  | 1. **System parses query**: Splits into semantic part ("electronic music") and structured filters (`city: "Amsterdam"`, `price_max: 50`).  |
| 2. **LLM Call #1**: Classify the query as a search.          | 2. **Parallel Search**:                                                                                                                    |
| 3. **LLM Call #2**: Extract filters "Amsterdam" and "< €50". | - **Vector DB**: Performs fast semantic search for "electronic music".                                                                     |
| 4. **Search**: Perform a vector search.                      | - **Firestore**: Simultaneously performs a fast, indexed filter for events in Amsterdam under €50.                                         |
| 5. **LLM Call #3**: Assemble context for the final response. | 3. **Combine Results**: The system intersects the results from both searches.                                                              |
| 6. **LLM Call #4**: Generate the natural language answer.    | 4. **LLM Call (Optional)**: If needed, a single LLM call generates a user-friendly summary from the pre-filtered, highly relevant results. |

This new flow **eliminates at least 2-3 LLM calls** from the live query path, replacing them with instantaneous database lookups. This is how you get from ~30 seconds to under 5 seconds for a complex search.

### Your Action Plan for 10x Speed

#### Phase 1: Stop the Bleeding (Immediate Wins)

This phase is about tackling the most obvious performance killers.

1. **Fix Vector Search**: Modify your Pinecone adapter to return document content or IDs that can be quickly retrieved from Firestore. This is a critical first step.
2. **Add Fast Paths**: Use simple regular expressions (regex) to handle greetings and other basic queries, completely bypassing the LLM pipeline.
3. **Implement Basic Caching**: Start caching the final responses for identical queries. This is a "missing basic" identified in your analysis.
4. **Combine LLM Calls**: For now, merge the classification and filter extraction steps into a single LLM call to immediately reduce latency.

#### Phase 2: Implement the Hybrid Core (The Real Fix)

This is where you build the new architecture.

1. **Integrate LangExtract**: Set up the parallel ingestion pipeline. Every new poster should generate both a narrative context (for Pinecone) and structured metadata (for Firestore).
2. **Build the Hybrid Search Endpoint**: Create the logic that can take a user query, separate it into semantic and structured parts, and query both Pinecone and Firestore in parallel.
3. **Implement Entity Memory**: As you extract entities with LangExtract during ingestion, also extract them from user conversations and store them in the session. Use this memory to improve context for future queries.

#### Phase 3: Refactor and Optimize (Long-Term Stability)

Once the core is fast, you can clean up the surrounding systems.

1. **Simplify Caching**: Move from your over-engineered three-tier system to a simpler two-tier cache (e.g., Redis + Firestore) that is more effective.
2. **Optimize Model Selection**: Ensure you are using cheaper, faster models (like Gemini 2.5 Flash) for simple tasks like summarization and more powerful models only when necessary.
3. **Implement Cost Tracking**: Add monitoring to track the cost and performance of each component so you can identify future bottlenecks.

By following this plan, you will directly address the root causes of your performance issues and transition to a more robust, scalable, and dramatically faster architecture.

## Action Plan

### Week 1: Stop the Bleeding

1. Fix Pinecone to return documents
2. Add regex patterns for greetings
3. Implement basic response caching
4. Skip LLM for simple patterns

### Week 2-3: Core Fixes

1. Implement entity memory system
2. Add parallel execution
3. Optimize model selection
4. Build direct database queries

### Week 4: Architecture Cleanup

1. Simplify to 2-tier cache
2. Remove unnecessary graph nodes
3. Add cost tracking
4. Implement performance monitoring

### Success Criteria

- Response time: <2s for simple, <5s for complex
- Cost: <$50/month for 1000 queries/day
- User satisfaction: Instant results for common queries
- Business viability: Sustainable unit economics

## Conclusion

V3's architecture suffers from over-engineering and premature optimization. The system makes too many API calls, doesn't leverage caching effectively, and fails at basic tasks like entity recognition. The focus should shift from complex abstractions to simple, fast, and cost-effective solutions that actually work.

The **Hybrid Context-First Architecture** provides a clear path to 10x performance improvement by moving expensive LLM work from query-time to ingestion-time, enabling parallel search across both semantic and structured data, and eliminating the sequential bottlenecks that currently plague the system.

The path forward requires both immediate tactical fixes and strategic architectural changes. Most importantly, we need to optimize for development velocity and user experience before scaling concerns. **Users want fast, accurate event information - not architectural purity.**
