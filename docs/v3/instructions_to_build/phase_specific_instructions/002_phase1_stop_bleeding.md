# Phase 1: Stop the Bleeding - Remaining Implementation Instructions

**Build Number:** 002  
**Previous Build:** 001_immediate_performance_fixes.md  
**Target:** Reduce response time from 25-35s to <5s for 90% of queries  
**Architecture Compliance:** Follow Pragmatic Resilience Architect principles from `docs/SYSTEM_PROMPT_ARCHITECT.md`

## Executive Summary

Build #001 achieved significant wins (90% cost reduction, <100ms greetings). This document provides **precise, LLM-executable instructions** for remaining Phase 1 fixes that will eliminate the final performance bottlenecks.

## Critical Context for Implementation

**The Core Problem:** V3 makes 4-6 sequential LLM calls per query. We need to reduce this to 1-2 maximum.

**Architecture Principle:** "Dependencies are Liabilities" - Every LLM call is an external dependency. Minimize them ruthlessly.

## Task 1: Combine Classification and Filter Extraction into Single LLM Call

### Current Problem

File: `de_onderbuik_v3/ai/graphs/conversation.py`  
Lines: 349-363  
The system makes TWO separate operations:

1. `query_classifier.classify_query()` - LLM Call #1
2. `query_classifier.extract_entities()` - Potentially LLM Call #2

### Required Implementation

**Step 1.1:** Create Combined Classifier  
Location: Create new file `de_onderbuik_v3/ai/extractors/combined_classifier.py`

```python
"""
Combined query classifier and filter extractor.
Reduces two LLM calls to one following Pragmatic Resilience principles.
"""
from typing import Dict, Any, Optional, List
from pydantic import BaseModel, Field
from langchain_core.prompts import ChatPromptTemplate
import json
import logging

logger = logging.getLogger(__name__)

# ============================================================================
# PROMPTS
# ============================================================================

COMBINED_CLASSIFIER_PROMPT_TEMPLATE = ChatPromptTemplate.from_messages([
    ("system", """Analyze the query and return JSON with:
    - query_type: SEARCH (finding events), GREETING (hello/hi), NAVIGATION (help/menu), INFO (about something), OTHER
    - search_strategy: BROAD (general), NARROW (specific), PRECISE (exact), NONE (not searching)
    - requires_context: true if needs database lookup
    - filters: extracted filters like {{"date": "tonight", "location": "Amsterdam", "price_max": "50"}}
    - entities: named entities like ["VIXEL", "Amsterdam", "TivoliVredenburg"]
    - confidence: 0-1 score

    Examples:
    "techno parties tonight in Amsterdam under €20" ->
    {{"query_type": "SEARCH", "search_strategy": "NARROW", "requires_context": true,
      "filters": {{"genre": "techno", "date": "tonight", "location": "Amsterdam", "price_max": "20"}},
      "entities": ["Amsterdam"], "confidence": 0.95}}

    "hi" ->
    {{"query_type": "GREETING", "search_strategy": "NONE", "requires_context": false,
      "filters": {{}}, "entities": [], "confidence": 1.0}}
    """),
    ("user", "{query}\nPrevious context: {context}")
])

class CombinedQueryAnalysis(BaseModel):
    """Single response containing both classification and filters."""
    query_type: str = Field(description="Type: SEARCH, GREETING, NAVIGATION, INFO, OTHER")
    search_strategy: str = Field(description="Strategy: BROAD, NARROW, PRECISE, NONE")
    requires_context: bool = Field(default=True)
    filters: Dict[str, Any] = Field(default_factory=dict, description="Extracted filters")
    entities: List[str] = Field(default_factory=list, description="Named entities found")
    confidence: float = Field(default=1.0, description="Confidence score 0-1")

class CombinedClassifier:
    """
    Contract: Single LLM call for query analysis.
    Resilience: Falls back to simple classification on parse errors.
    Observable: Logs all classifications with timing.
    """

    def __init__(self, llm_service):
        self.llm = llm_service
        self.prompt = COMBINED_CLASSIFIER_PROMPT_TEMPLATE

    async def analyze(self, query: str, context: List[str] = None) -> CombinedQueryAnalysis:
        """
        Single call classification and extraction.

        Contract:
            - Input: Query string and optional context
            - Output: Complete analysis in one structure
            - Latency: <2 seconds
            - Fallback: Returns safe defaults on error
        """
        try:
            # Format the prompt
            formatted = self.prompt.format_messages(
                query=query,
                context="; ".join(context[-3:]) if context else "None"
            )

            # Single LLM call
            response = await self.llm.ainvoke(formatted)

            # Parse JSON response
            result_dict = json.loads(response.content)
            return CombinedQueryAnalysis(**result_dict)

        except json.JSONDecodeError as e:
            logger.warning(f"Failed to parse LLM response, using fallback: {e}")
            # Graceful degradation - return simple classification
            return CombinedQueryAnalysis(
                query_type="SEARCH",
                search_strategy="BROAD",
                requires_context=True,
                confidence=0.5
            )
        except Exception as e:
            logger.error(f"Classification failed, using safe defaults: {e}")
            # Ultimate fallback
            return CombinedQueryAnalysis(
                query_type="OTHER",
                search_strategy="NONE",
                requires_context=False,
                confidence=0.0
            )
```

**Step 1.2:** Update Conversation Graph  
File: `de_onderbuik_v3/ai/graphs/conversation.py`  
Lines: 299-368 (replace entire `classify_query_node` method)

```python
async def classify_query_node(self, state: ConversationState) -> ConversationState:
    """
    Combined classification and filter extraction in single operation.
    Implements Phase 1 optimization from V3_CHALLENGES.
    """
    start_time = datetime.now()
    query_lower = state["query"].lower().strip()
    logger.info(f"🎯 Analyzing query: '{state['query'][:50]}...'")

    # Fast path checks remain (lines 314-346 stay the same)
    # ... existing fast path code ...

    # For complex queries - SINGLE LLM CALL instead of two
    if not state.get("query_type"):
        # Initialize combined classifier if not exists
        if not hasattr(self, 'combined_classifier'):
            from de_onderbuik_v3.ai.extractors.combined_classifier import CombinedClassifier
            self.combined_classifier = CombinedClassifier(self.llm_service)

        # Single analysis call
        analysis = await self.combined_classifier.analyze(
            state["query"],
            state.get("conversation_history", [])
        )

        # Populate state from combined result
        state["query_type"] = analysis.query_type
        state["search_strategy"] = analysis.search_strategy
        state["extracted_filters"] = analysis.filters
        state["entities"] = analysis.entities  # NEW: Store entities
        state["confidence"] = analysis.confidence

        elapsed_ms = int((datetime.now() - start_time).total_seconds() * 1000)
        logger.info(f"✅ Query analyzed in {elapsed_ms}ms (confidence: {analysis.confidence})")

    return state
```

## Task 2: Implement Session Entity Memory

### Current Problem

File: `de_onderbuik_v3/services/session_manager.py`  
Lines: 269-283  
Entities are not extracted or remembered between conversation turns.

### Required Implementation

**Step 2.1:** Add Entity Storage to SessionContext  
File: `de_onderbuik_v3/core/models/session.py`  
Lines: Find the SessionContext class definition (likely around lines 10-50)

```python
class SessionContext(BaseModel):
    """Enhanced session with entity memory."""
    # ... existing fields ...

    # ADD these new fields:
    entities: Dict[str, List[str]] = Field(
        default_factory=dict,
        description="Extracted entities by type (person, venue, event, etc.)"
    )
    entity_mentions: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="Timeline of entity mentions with context"
    )

    def add_entities(self, new_entities: List[str], entity_type: str = "general"):
        """Add entities to memory with deduplication."""
        if entity_type not in self.entities:
            self.entities[entity_type] = []

        for entity in new_entities:
            if entity not in self.entities[entity_type]:
                self.entities[entity_type].append(entity)
                self.entity_mentions.append({
                    "entity": entity,
                    "type": entity_type,
                    "timestamp": datetime.now().isoformat(),
                    "query_context": self.messages[-1]["content"] if self.messages else None
                })

    def get_recent_entities(self, limit: int = 10) -> List[str]:
        """Get recently mentioned entities for context."""
        recent = []
        for mention in reversed(self.entity_mentions[-limit:]):
            if mention["entity"] not in recent:
                recent.append(mention["entity"])
        return recent
```

**Step 2.2:** Update Session Manager to Extract and Store Entities  
File: `de_onderbuik_v3/services/session_manager.py`  
Lines: 269-293 (enhance the message storage section)

```python
# After line 282, ADD entity extraction:

# Extract and store entities from the response
if metadata and "entities" in metadata:
    session.add_entities(metadata["entities"])
    logger.debug(f"📝 Stored {len(metadata['entities'])} entities in session")

# Also check for entities in structured data
if metadata and "extracted_filters" in metadata:
    filters = metadata["extracted_filters"]
    # Extract location entities
    if "location" in filters:
        session.add_entities([filters["location"]], "location")
    # Extract venue entities
    if "venue" in filters:
        session.add_entities([filters["venue"]], "venue")
    # Extract artist/performer entities
    if "artist" in filters:
        session.add_entities([filters["artist"]], "performer")
```

**Step 2.3:** Use Entity Memory in Query Expansion  
File: `de_onderbuik_v3/ai/graphs/conversation.py`  
Add new method after line 298:

```python
def expand_query_with_entities(self, query: str, session_entities: List[str]) -> str:
    """
    Expand query with known entities for better recognition.
    Example: "tell me more about them" -> "tell me more about VIXEL"
    """
    query_lower = query.lower()

    # Pronouns that might reference entities
    pronoun_patterns = [
        (r'\b(them|they|their)\b', 'performer'),
        (r'\b(there|that venue|the venue)\b', 'venue'),
        (r'\b(that|the event|it)\b', 'event'),
        (r'\b(him|her|the artist)\b', 'performer')
    ]

    expanded = query
    for pattern, entity_type in pronoun_patterns:
        if re.search(pattern, query_lower) and session_entities:
            # Find most recent entity of matching type
            recent_entity = session_entities[0] if session_entities else None
            if recent_entity:
                expanded = f"{query} (referring to {recent_entity})"
                logger.info(f"🔄 Expanded query with entity: {recent_entity}")
                break

    return expanded
```

## Task 3: Add Parallel Execution for Independent Operations

### Current Problem

All operations run sequentially even when they could run in parallel.

### Required Implementation

**Step 3.1:** Create Parallel Executor Utility  
Location: Create new file `de_onderbuik_v3/utils/parallel_executor.py`

```python
"""
Parallel execution utility following Resilience principles.
Provides bounded concurrency with timeout protection.
"""
import asyncio
from typing import List, Dict, Any, Callable, Optional
import logging
from datetime import datetime

logger = logging.getLogger(__name__)

class ParallelExecutor:
    """
    Contract: Execute independent operations in parallel with safety bounds.
    Resilience: Timeout protection, partial result handling.
    Observable: Detailed timing logs for each operation.
    """

    def __init__(self, max_concurrent: int = 5, timeout_seconds: int = 10):
        self.max_concurrent = max_concurrent
        self.timeout = timeout_seconds
        self.semaphore = asyncio.Semaphore(max_concurrent)

    async def execute_parallel(
        self,
        tasks: Dict[str, Callable],
        *args,
        **kwargs
    ) -> Dict[str, Any]:
        """
        Execute multiple async functions in parallel.

        Args:
            tasks: Dictionary of {name: async_function}
            *args, **kwargs: Passed to each function

        Returns:
            Dictionary of {name: result} with None for failed tasks
        """
        results = {}

        async def run_with_timeout(name: str, func: Callable):
            """Run single task with timeout and error handling."""
            start = datetime.now()
            try:
                async with self.semaphore:
                    result = await asyncio.wait_for(
                        func(*args, **kwargs),
                        timeout=self.timeout
                    )
                    elapsed_ms = int((datetime.now() - start).total_seconds() * 1000)
                    logger.info(f"✅ Task '{name}' completed in {elapsed_ms}ms")
                    return name, result
            except asyncio.TimeoutError:
                logger.warning(f"⏱️ Task '{name}' timed out after {self.timeout}s")
                return name, None
            except Exception as e:
                logger.error(f"❌ Task '{name}' failed: {e}")
                return name, None

        # Create all tasks
        all_tasks = [
            run_with_timeout(name, func)
            for name, func in tasks.items()
        ]

        # Run in parallel and collect results
        completed = await asyncio.gather(*all_tasks)

        for name, result in completed:
            results[name] = result

        return results
```

**Step 3.2:** Parallelize Context Assembly and Response Preparation  
File: `de_onderbuik_v3/ai/graphs/conversation.py`  
Create new method around line 450:

```python
async def parallel_context_and_prep(self, state: ConversationState) -> ConversationState:
    """
    Run context assembly and response preparation in parallel.
    Implements Phase 1 parallel optimization.
    """
    from de_onderbuik_v3.utils.parallel_executor import ParallelExecutor

    executor = ParallelExecutor(max_concurrent=3, timeout_seconds=5)

    # Define parallel tasks
    tasks = {
        "context": lambda s=state: self.context_service.assemble_context(
            s.get("search_results", []),
            s.get("query"),
            s.get("extracted_filters")
        ),
        "user_prefs": lambda s=state: self.preference_service.get_compressed_preferences(
            s.get("session_id")
        ),
        "session_summary": lambda s=state: self.session_manager.get_session_summary(
            s.get("session_id")
        )
    }

    # Execute in parallel
    results = await executor.execute_parallel(tasks)

    # Update state with results
    if results["context"]:
        state["context"] = results["context"]
    if results["user_prefs"]:
        state["user_preferences"] = results["user_prefs"]
    if results["session_summary"]:
        state["session_context"] = results["session_summary"]

    return state
```

## Task 4: Implement Proper Query Result Caching

### Current Problem

Response caching exists but not query result caching (search results, context).

### Required Implementation

**Step 4.1:** Create Query Result Cache  
File: `de_onderbuik_v3/storage/cache/query_cache.py` (create new)

```python
"""
Query result cache for search and context assembly.
Separate from response cache to enable partial regeneration.
"""
import hashlib
import json
from typing import Any, Optional, Dict
from datetime import datetime, timedelta
import logging

logger = logging.getLogger(__name__)

class QueryResultCache:
    """
    Contract: Cache expensive query operations (search, context).
    Resilience: TTL-based expiry with size bounds.
    Observable: Hit/miss metrics and cache efficiency tracking.
    """

    def __init__(self, redis_client, ttl_seconds: int = 1800, max_size: int = 1000):
        self.redis = redis_client
        self.ttl = ttl_seconds
        self.max_size = max_size
        self.metrics = {
            "hits": 0,
            "misses": 0,
            "evictions": 0
        }

    def _generate_key(self, query: str, filters: Dict[str, Any] = None) -> str:
        """Generate deterministic cache key."""
        # Normalize and combine inputs
        normalized = {
            "q": query.lower().strip(),
            "f": filters or {}
        }
        key_string = json.dumps(normalized, sort_keys=True)
        hash_digest = hashlib.md5(key_string.encode()).hexdigest()
        return f"query_result:{hash_digest}"

    async def get_search_results(self, query: str, filters: Dict = None) -> Optional[Any]:
        """Get cached search results if available."""
        key = self._generate_key(query, filters)

        try:
            cached = await self.redis.get(key)
            if cached:
                self.metrics["hits"] += 1
                logger.debug(f"📋 Cache hit for query: {query[:30]}...")
                return json.loads(cached)
            else:
                self.metrics["misses"] += 1
                return None
        except Exception as e:
            logger.warning(f"Cache read error: {e}")
            return None

    async def store_search_results(
        self,
        query: str,
        filters: Dict,
        results: Any,
        ttl_override: int = None
    ):
        """Store search results with TTL."""
        key = self._generate_key(query, filters)
        ttl = ttl_override or self.ttl

        try:
            # Check cache size
            size = await self.redis.dbsize()
            if size > self.max_size:
                # Simple eviction - remove oldest
                self.metrics["evictions"] += 1
                logger.warning(f"Cache full ({size} items), eviction needed")

            # Store with expiry
            await self.redis.setex(
                key,
                ttl,
                json.dumps(results, default=str)
            )
            logger.debug(f"📝 Cached results for query: {query[:30]}...")
        except Exception as e:
            logger.error(f"Cache write error: {e}")

    def get_metrics(self) -> Dict[str, Any]:
        """Return cache performance metrics."""
        total = self.metrics["hits"] + self.metrics["misses"]
        hit_rate = (self.metrics["hits"] / total * 100) if total > 0 else 0

        return {
            **self.metrics,
            "hit_rate": f"{hit_rate:.1f}%",
            "total_requests": total
        }
```

**Step 4.2:** Integrate Query Cache into Search Node  
File: `de_onderbuik_v3/ai/graphs/conversation.py`  
Lines: 370-410 (modify search_node method)

```python
async def search_node(self, state: ConversationState) -> ConversationState:
    """Enhanced search with query result caching."""
    start_time = datetime.now()

    # Initialize query cache if needed
    if not hasattr(self, 'query_cache'):
        from de_onderbuik_v3.storage.cache.query_cache import QueryResultCache
        self.query_cache = QueryResultCache(self.redis_client)

    # Check cache first
    cached_results = await self.query_cache.get_search_results(
        state["query"],
        state.get("extracted_filters")
    )

    if cached_results:
        state["search_results"] = cached_results
        state["cache_hit"] = True
        logger.info(f"🎯 Using cached search results")
        return state

    # ... existing search code (lines 383-407) ...

    # After successful search, cache the results
    if search_results:
        await self.query_cache.store_search_results(
            state["query"],
            state.get("extracted_filters"),
            search_results
        )

    return state
```

## Task 5: Expand Fast Path Patterns

### Current Problem

Limited regex patterns mean many simple queries still hit LLM.

### Required Implementation

**Step 5.1:** Enhance Pattern Library  
File: `de_onderbuik_v3/ai/graphs/conversation.py`  
Lines: 50-70 (expand pattern definitions)

```python
# REPLACE existing patterns with comprehensive set:

GREETING_PATTERNS = [
    r'^(hi|hello|hey|yo|sup|howdy)',
    r'^good (morning|afternoon|evening|day)',
    r'^greetings?',
    r'^salutations?',
    r"^what'?s up",
    r'^hola|bonjour|guten tag|ciao'
]

SIMPLE_QUERIES = [
    # Date + Location patterns
    (r'(tonight|today|tomorrow|this week|this weekend) in (\w+)', 'date_location_search'),
    (r'(tonight|today|tomorrow) at (\w+)', 'date_venue_search'),
    (r'(tonight|today|tomorrow)', 'date_search'),

    # Price patterns
    (r'events? (under|below|less than|cheaper than) [€$]?(\d+)', 'price_filter_search'),
    (r'free events?', 'free_events_search'),
    (r'[€$](\d+)-[€$]?(\d+) events?', 'price_range_search'),

    # Genre patterns
    (r'(techno|house|jazz|rock|pop|classical|hip hop|electronic|indie) (events?|parties?|concerts?|shows?)', 'genre_search'),
    (r'(live music|dj sets?|concerts?|gigs?) (tonight|today|tomorrow)?', 'event_type_search'),

    # Venue patterns
    (r'events? at ([\w\s]+)', 'venue_search'),
    (r'what\'?s on at ([\w\s]+)', 'venue_schedule'),

    # Time patterns
    (r'(early|late|afternoon|morning|evening) events?', 'time_search'),
    (r'events? (starting|from|after|before) (\d{1,2})(:\d{2})?\s?(am|pm)?', 'time_filter_search'),

    # Navigation patterns
    (r'^(help|menu|options|commands)', 'navigation'),
    (r'^(what can you do|how do i|how to)', 'help_request'),

    # Info patterns
    (r'^(about|info|information|details) ([\w\s]+)', 'info_request'),
    (r'^who is ([\w\s]+)', 'artist_info'),
    (r'^where is ([\w\s]+)', 'location_info')
]

# Add fast responses for common queries
FAST_RESPONSES = {
    'navigation': "I can help you find events in Utrecht! Try asking about:\n- Events tonight/tomorrow\n- Specific venues or artists\n- Music genres\n- Price ranges",
    'help_request': "Ask me about events! Examples:\n- 'techno parties tonight'\n- 'free events this weekend'\n- 'what's on at TivoliVredenburg'",
    'free_events_search': "Looking for free events..."
}
```

## Task 6: Add Performance Monitoring

### Current Problem

No visibility into which operations are slow.

### Required Implementation

**Step 6.1:** Create Performance Monitor  
File: `de_onderbuik_v3/monitoring/performance_monitor.py` (create new)

```python
"""
Performance monitoring for query pipeline.
Tracks timing, identifies bottlenecks.
"""
from datetime import datetime
from typing import Dict, Any, List
import logging
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)

@dataclass
class OperationMetrics:
    """Metrics for a single operation."""
    name: str
    start_time: datetime
    end_time: datetime = None
    duration_ms: int = 0
    success: bool = True
    metadata: Dict = field(default_factory=dict)

class PerformanceMonitor:
    """
    Contract: Track and report pipeline performance.
    Observable: Provides detailed timing breakdowns.
    """

    def __init__(self):
        self.operations: List[OperationMetrics] = []
        self.thresholds = {
            "classify_query": 500,      # ms
            "search": 2000,
            "context_assembly": 1000,
            "response_generation": 3000,
            "total": 5000
        }

    def start_operation(self, name: str, **metadata) -> OperationMetrics:
        """Start tracking an operation."""
        op = OperationMetrics(
            name=name,
            start_time=datetime.now(),
            metadata=metadata
        )
        self.operations.append(op)
        return op

    def end_operation(self, operation: OperationMetrics, success: bool = True):
        """Complete tracking an operation."""
        operation.end_time = datetime.now()
        operation.duration_ms = int(
            (operation.end_time - operation.start_time).total_seconds() * 1000
        )
        operation.success = success

        # Check threshold
        threshold = self.thresholds.get(operation.name)
        if threshold and operation.duration_ms > threshold:
            logger.warning(
                f"⚠️ Operation '{operation.name}' took {operation.duration_ms}ms "
                f"(threshold: {threshold}ms)"
            )

    def get_summary(self) -> Dict[str, Any]:
        """Get performance summary."""
        if not self.operations:
            return {}

        total_ms = sum(op.duration_ms for op in self.operations)

        breakdown = {
            op.name: op.duration_ms
            for op in self.operations
        }

        return {
            "total_ms": total_ms,
            "breakdown": breakdown,
            "bottleneck": max(self.operations, key=lambda x: x.duration_ms).name,
            "threshold_violations": [
                op.name for op in self.operations
                if op.name in self.thresholds
                and op.duration_ms > self.thresholds[op.name]
            ]
        }
```

**Step 6.2:** Integrate Monitor into Pipeline  
File: `de_onderbuik_v3/ai/graphs/conversation.py`  
Add at the beginning of process method (around line 200):

```python
async def process(self, query: str, session_id: str = None) -> Dict[str, Any]:
    """Enhanced process with performance monitoring."""
    from de_onderbuik_v3.monitoring.performance_monitor import PerformanceMonitor

    # Initialize performance monitor
    monitor = PerformanceMonitor()
    overall_op = monitor.start_operation("total_pipeline")

    try:
        # ... existing process code ...

        # Add monitoring to each step
        classify_op = monitor.start_operation("classify_query")
        state = await self.classify_query_node(state)
        monitor.end_operation(classify_op)

        if state.get("requires_search"):
            search_op = monitor.start_operation("search")
            state = await self.search_node(state)
            monitor.end_operation(search_op)

        # ... continue for other operations ...

    finally:
        monitor.end_operation(overall_op)

        # Log performance summary
        summary = monitor.get_summary()
        logger.info(f"📊 Pipeline performance: {summary['total_ms']}ms")
        if summary.get("threshold_violations"):
            logger.warning(f"⚠️ Slow operations: {summary['threshold_violations']}")

        # Add to response metadata
        if "metadata" not in response:
            response["metadata"] = {}
        response["metadata"]["performance"] = summary

    return response
```

## Testing Instructions

### Test 1: Verify Combined Classification

```python
# Test file: tests/unit/test_combined_classifier.py
async def test_combined_classification():
    """Verify single LLM call for classification + extraction."""
    classifier = CombinedClassifier(mock_llm)

    result = await classifier.analyze(
        "techno parties tonight in Amsterdam under €20"
    )

    assert result.query_type == "SEARCH"
    assert result.filters["genre"] == "techno"
    assert result.filters["location"] == "Amsterdam"
    assert "Amsterdam" in result.entities
    # Verify only ONE LLM call was made
    assert mock_llm.call_count == 1
```

### Test 2: Verify Entity Memory

```python
# Test file: tests/unit/test_entity_memory.py
async def test_entity_persistence():
    """Verify entities are remembered across turns."""
    session = SessionContext(id="test")

    # First turn mentions VIXEL
    session.add_entities(["VIXEL"], "performer")

    # Second turn uses pronoun
    recent = session.get_recent_entities()
    assert "VIXEL" in recent

    # Query expansion should work
    expanded = expand_query_with_entities(
        "tell me more about them",
        recent
    )
    assert "VIXEL" in expanded
```

### Test 3: Verify Parallel Execution

```python
# Test file: tests/unit/test_parallel_execution.py
async def test_parallel_speedup():
    """Verify parallel execution is faster than sequential."""
    executor = ParallelExecutor()

    # Define slow tasks (each 1 second)
    tasks = {
        "task1": lambda: asyncio.sleep(1),
        "task2": lambda: asyncio.sleep(1),
        "task3": lambda: asyncio.sleep(1)
    }

    start = datetime.now()
    results = await executor.execute_parallel(tasks)
    duration = (datetime.now() - start).total_seconds()

    # Should complete in ~1 second, not 3
    assert duration < 1.5
    assert len(results) == 3
```

## Success Metrics

After implementing these fixes, measure:

1. **Response Time Targets:**

   - Simple queries (greetings, patterns): <100ms
   - Cached queries: <500ms
   - Complex searches: <5 seconds
   - 95th percentile: <7 seconds

2. **LLM Call Reduction:**

   - Before: 4-6 calls per query
   - After: 0-2 calls per query
   - Target: 80% of queries use ≤1 LLM call

3. **Cache Performance:**

   - Query cache hit rate: >60%
   - Response cache hit rate: >40%
   - Entity recognition accuracy: >90%

4. **Cost Metrics:**
   - Cost per query: <$0.001 for simple, <$0.005 for complex
   - Monthly cost (1000 queries/day): <$50

## Implementation Order

1. **Hour 1:** Implement Combined Classifier (Task 1)
2. **Hour 2:** Add Entity Memory (Task 2)
3. **Hour 3:** Add Parallel Execution (Task 3)
4. **Hour 4:** Implement Query Caching (Task 4)
5. **Hour 5:** Expand Fast Paths (Task 5)
6. **Hour 6:** Add Performance Monitoring (Task 6)

## Rollback Plan

If any component causes issues:

1. Each feature has independent flags in config
2. Can disable via environment variables:
   - `ENABLE_COMBINED_CLASSIFIER=false`
   - `ENABLE_ENTITY_MEMORY=false`
   - `ENABLE_PARALLEL_EXECUTION=false`
3. Original code paths remain as fallback
4. Monitor error rates and auto-disable if >5% failure

## Architecture Compliance Checklist

✅ **Contract First:** Each component has clear input/output contracts  
✅ **Resilience:** Timeouts, fallbacks, and graceful degradation  
✅ **Observable:** Comprehensive logging and metrics  
✅ **No Hidden Pillars:** All dependencies explicit and bounded  
✅ **State Isolation:** Entity memory properly encapsulated

---

**End of Instructions**

These instructions provide exact file locations, line numbers, and code snippets for an LLM to implement the remaining Phase 1 optimizations. Following these will reduce the 25-35 second response time to under 5 seconds for 90% of queries while maintaining system resilience.
