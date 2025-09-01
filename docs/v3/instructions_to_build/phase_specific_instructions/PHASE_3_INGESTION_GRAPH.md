# Phase 3: Ingestion Graph with Parallel Processing — Code Directives

## Objective

Build the LangGraph-based ingestion pipeline that orchestrates hybrid extraction, deduplication, storage, and job queuing with proper state management and error handling.

## Critical Decisions & Rationale

### 1. LangGraph State Management

**Directive**: Use TypedDict for state definition with clear transitions between nodes.

```python
# State definition approach:
from typing import TypedDict, Optional, List
from langgraph.graph import StateGraph

class IngestionState(TypedDict):
    # Input fields
    image_bytes: bytes
    source_type: str  # "poster", "scrape", "manual"
    user_id: Optional[str]

    # Processing fields
    image_hash: str  # pHash computed from image_bytes
    narrative_context: Optional[str]
    extracted_metadata: Optional[dict]
    embeddings: Optional[List[float]]

    # Deduplication results
    is_duplicate: bool
    existing_context_id: Optional[str]
    similarity_score: Optional[float]

    # Output fields
    context_document_id: Optional[str]
    enrichment_job_id: Optional[str]

    # Error handling fields
    fallback_mode: bool
    requires_manual_review: bool

    # Error tracking
    errors: List[dict]
    retry_count: int
    processing_time_ms: int  # Output metric, computed at end of pipeline
```

**Why This Approach**:

- TypedDict provides type safety with LangGraph
- Clear field ownership across nodes
- Enables conditional branching based on state
- Simplifies debugging with explicit state

**Alternatives Considered**:

- Pydantic models: Heavier, unnecessary for graph state
- Plain dict: No type checking, error-prone
- Dataclasses: Less compatible with LangGraph

**Recommendation**: Use TypedDict for all graph states, Pydantic for external APIs.

### 2. Graph Node Architecture

**Directive**: Design nodes as pure functions with dependency injection.

```python
# Node design pattern:
class IngestionNodes:
    def __init__(self,
                 extractor: HybridExtractor,
                 dedup_service: DeduplicationService,
                 storage: StorageInterface,
                 queue: JobQueue):
        """Inject all dependencies at initialization."""
        self.extractor = extractor
        self.dedup_service = dedup_service
        self.storage = storage
        self.queue = queue

    async def preprocess_node(self, state: IngestionState) -> IngestionState:
        """Compute perceptual hash from image bytes."""
        try:
            state["image_hash"] = compute_phash(state["image_bytes"])
        except Exception as e:
            state["errors"].append({
                "node": "preprocess",
                "error": str(e),
                "timestamp": datetime.now().isoformat()
            })
        return state

    async def extract_node(self, state: IngestionState) -> IngestionState:
        """Pure function: takes state, returns modified state."""
        try:
            # Hybrid extraction with internal parallelism
            # OCR and multimodal run in parallel inside extractor
            context, metadata = await self.extractor.extract_parallel(
                state["image_bytes"]
            )

            # Update state
            state["narrative_context"] = context
            state["extracted_metadata"] = metadata

        except Exception as e:
            state["errors"].append({
                "node": "extract",
                "error": str(e),
                "timestamp": datetime.now().isoformat()
            })

        return state

    # Each node follows same pattern:
    # 1. Read from state
    # 2. Perform operation
    # 3. Update state
    # 4. Handle errors
    # 5. Return state
```

**Why This Pattern**:

- Testable nodes (mock dependencies)
- Clear separation of concerns
- Reusable across different graphs
- Easy to add instrumentation

### 3. Conditional Branching Logic

**Directive**: Use explicit condition functions for graph branching.

```python
# Branching strategy:
def should_check_duplicates(state: IngestionState) -> str:
    """Determine next node based on state."""
    if state.get("errors"):
        return "error_handler"
    elif not state.get("narrative_context") or not state.get("extracted_metadata"):
        return "fallback_extraction"
    else:
        return "check_duplicates"

def duplicate_decision(state: IngestionState) -> str:
    """Branch based on duplicate detection."""
    if state["is_duplicate"]:
        if state["similarity_score"] > 0.95:
            return "return_existing"
        else:
            return "merge_contexts"
    else:
        return "store_new"

# Graph construction:
workflow = StateGraph(IngestionState)

# Add conditional edges
workflow.add_conditional_edges(
    "extract",
    should_check_duplicates,
    {
        "check_duplicates": "deduplication",
        "fallback_extraction": "simple_ocr",
        "error_handler": "handle_error"
    }
)
```

**Why Explicit Conditions**:

- Clear flow control
- Easy to test conditions independently
- Self-documenting graph logic
- Enables complex routing

### 4. Sequential Graph Flow with Internal Parallelism

**Directive**: Use a clear sequential graph flow with parallelism inside the hybrid extraction node.

```python
# Sequential graph with internal parallelism:
from langgraph.graph import END

class IngestionGraph:
    def build_graph(self) -> StateGraph:
        workflow = StateGraph(IngestionState)

        # Sequential nodes with clear data dependencies
        workflow.add_node("preprocess", self.preprocess_node)      # Compute pHash
        workflow.add_node("extract", self.extract_node)            # Hybrid extraction (internal parallelism)
        workflow.add_node("generate_embeddings", self.embedding_node)  # Generate embeddings from context
        workflow.add_node("check_duplicates", self.dedup_node)     # Check using pHash + embeddings
        workflow.add_node("store", self.storage_node)              # Store if not duplicate
        workflow.add_node("queue_enrichment", self.queue_node)     # Queue background job

        # Clear sequential flow
        workflow.set_entry_point("preprocess")
        workflow.add_edge("preprocess", "extract")
        workflow.add_edge("extract", "generate_embeddings")
        workflow.add_edge("generate_embeddings", "check_duplicates")

        # Conditional routing after deduplication
        workflow.add_conditional_edges(
            "check_duplicates",
            duplicate_decision,
            {
                "store_new": "store",
                "return_existing": END,
                "merge_contexts": "store"
            }
        )

        workflow.add_edge("store", "queue_enrichment")
        workflow.add_edge("queue_enrichment", END)

        return workflow.compile()

    async def preprocess_node(self, state: IngestionState) -> IngestionState:
        """Compute perceptual hash from image bytes."""
        state["image_hash"] = compute_phash(state["image_bytes"])
        return state

    async def extract_node(self, state: IngestionState) -> IngestionState:
        """Hybrid extraction with internal parallelism."""
        # This node internally runs OCR and multimodal in parallel
        context, metadata = await self.extractor.extract_parallel(
            state["image_bytes"]
        )
        state["narrative_context"] = context
        state["extracted_metadata"] = metadata
        return state
```

**Why This Approach**:

- Clear data dependencies between nodes
- Internal parallelism in extraction maximizes throughput
- Each node has access to required data
- No conflicting graph paths

### 5. Error Handling & Recovery

**Directive**: Implement multi-level error handling with fallback strategies.

```python
# Error handling architecture:
class ErrorHandler:
    async def handle_error_node(self, state: IngestionState) -> IngestionState:
        """Centralized error handling node."""

        error = state["errors"][-1]  # Most recent error

        # Categorize error
        if "rate_limit" in error["error"].lower():
            # Exponential backoff
            await asyncio.sleep(2 ** state["retry_count"])
            state["retry_count"] += 1
            return state  # Will retry

        elif "timeout" in error["error"].lower():
            # Try simpler extraction
            state["fallback_mode"] = True
            return state

        elif state["retry_count"] < 3:
            # Generic retry
            state["retry_count"] += 1
            return state

        else:
            # Store for manual review
            await self.store_failed_ingestion(state)
            state["requires_manual_review"] = True
            return state

    async def fallback_extraction_node(self, state: IngestionState):
        """Simpler extraction when primary fails."""
        # Use OCR + basic template
        text = await self.ocr_service.extract_text(state["image_bytes"])
        state["narrative_context"] = f"Event poster containing: {text}"
        state["extracted_metadata"] = self.parse_basic_info(text)
        return state
```

**Why Multi-Level Handling**:

- Graceful degradation
- Maximizes successful processing
- Clear escalation path
- Preserves partial results

### 6. Storage Orchestration

**Directive**: Coordinate storage across multiple backends atomically.

```python
# Storage coordination:
class StorageOrchestrator:
    async def store_node(self, state: IngestionState) -> IngestionState:
        """Atomic storage across all backends."""

        # Prepare documents
        context_doc = ContextDocument(
            content=state["narrative_context"],
            embeddings=state["embeddings"],
            source_type=state["source_type"]
        )

        metadata_doc = {
            "doc_id": context_doc.id,
            "phash": state["image_hash"],
            **state["extracted_metadata"],
            "extraction_groundings": state["extracted_metadata"].get("groundings"),
            "processing_status": "completed"
        }

        try:
            # Store in parallel with transaction semantics
            async with self.storage.transaction() as txn:
                # Vector storage
                vector_task = txn.vector.store(context_doc)

                # Firestore metadata
                metadata_task = txn.firestore.store(metadata_doc)

                # Full content if exceeds vector DB limit
                if len(context_doc.content) > 10000:
                    content_task = txn.firestore.store_content(
                        context_doc.id,
                        context_doc.content
                    )
                else:
                    content_task = None

                # Execute all storage operations
                results = await asyncio.gather(
                    vector_task,
                    metadata_task,
                    content_task
                )

                await txn.commit()

            state["context_document_id"] = context_doc.id

        except Exception as e:
            await txn.rollback()
            state["errors"].append({"node": "storage", "error": str(e)})

        return state
```

**Why Transactional Storage**:

- Maintains consistency across stores
- Enables rollback on failure
- Prevents partial writes
- Simplifies error recovery

### 7. Job Queue Integration

**Directive**: Queue enrichment jobs asynchronously after successful storage.

```python
# Job queueing pattern:
class JobQueueIntegration:
    async def queue_enrichment_node(self, state: IngestionState) -> IngestionState:
        """Queue background enrichment job."""

        if not state.get("context_document_id"):
            return state  # Skip if storage failed

        job = EnrichmentJob(
            context_id=state["context_document_id"],
            priority=self.calculate_priority(state),
            metadata={
                "source_type": state["source_type"],
                "user_id": state.get("user_id"),
                "has_venue": bool(state["extracted_metadata"].get("venue_name")),
                "has_artists": bool(state["extracted_metadata"].get("artist_names"))
            }
        )

        # Queue with delay for rate limiting
        job_id = await self.queue.enqueue(
            job,
            delay_seconds=30,  # Allow time for initial queries to settle
            retry_policy={
                "max_attempts": 3,
                "backoff_multiplier": 2
            }
        )

        state["enrichment_job_id"] = job_id
        return state

    def calculate_priority(self, state: IngestionState) -> int:
        """Determine job priority based on content."""
        priority = 5  # Default medium

        # Higher priority for authenticated users
        if state.get("user_id"):
            priority -= 2

        # Higher priority for venues we haven't seen
        if state["extracted_metadata"].get("venue_name"):
            if not self.venue_cache.exists(state["extracted_metadata"]["venue_name"]):
                priority -= 1

        return max(1, priority)  # 1 is highest
```

**Why Async Job Queueing**:

- Decouples enrichment from ingestion
- Enables batch processing
- Manages API rate limits
- Prioritizes important content

### 8. Graph Compilation & Execution

**Directive**: Compile graph once, execute many times with different inputs.

```python
# Graph lifecycle management:
class IngestionGraphManager:
    def __init__(self):
        self.graph = None
        self.compiled_graph = None

    def build_and_compile(self):
        """Build and compile graph once at startup."""
        workflow = StateGraph(IngestionState)

        # Add all nodes
        nodes = IngestionNodes(
            extractor=self.extractor,
            dedup_service=self.dedup_service,
            storage=self.storage,
            queue=self.queue
        )

        # Sequential graph nodes with clear data flow
        workflow.add_node("preprocess", nodes.preprocess_node)
        workflow.add_node("extract", nodes.extract_node)
        workflow.add_node("generate_embeddings", nodes.embedding_node)
        workflow.add_node("check_duplicates", nodes.dedup_node)
        workflow.add_node("store", nodes.store_node)
        workflow.add_node("queue_enrichment", nodes.queue_node)
        workflow.add_node("error_handler", nodes.error_handler_node)
        workflow.add_node("fallback_extraction", nodes.fallback_extraction_node)

        # Set entry point and sequential flow
        workflow.set_entry_point("preprocess")
        workflow.add_edge("preprocess", "extract")

        # Conditional routing after extraction
        workflow.add_conditional_edges(
            "extract",
            should_check_duplicates,
            {
                "check_duplicates": "generate_embeddings",
                "fallback_extraction": "fallback_extraction",
                "error_handler": "error_handler"
            }
        )

        # Continue flow after embeddings
        workflow.add_edge("generate_embeddings", "check_duplicates")

        # Conditional routing after deduplication
        workflow.add_conditional_edges(
            "check_duplicates",
            duplicate_decision,
            {
                "store_new": "store",
                "return_existing": END,
                "merge_contexts": "store"
            }
        )

        # Fallback extraction can retry main flow
        workflow.add_edge("fallback_extraction", "generate_embeddings")

        # Complete the flow
        workflow.add_edge("store", "queue_enrichment")
        workflow.add_edge("queue_enrichment", END)

        # Compile once
        self.compiled_graph = workflow.compile()

    async def process(self, image_bytes: bytes, **kwargs) -> IngestionResult:
        """Execute compiled graph with input."""

        # Initialize state (note: image_hash is computed in preprocess node)
        initial_state = IngestionState(
            image_bytes=image_bytes,
            source_type=kwargs.get("source_type", "poster"),
            user_id=kwargs.get("user_id"),
            # Processing fields initialized as None/empty
            image_hash="",  # Will be computed in preprocess node
            narrative_context=None,
            extracted_metadata=None,
            embeddings=None,
            # Deduplication fields
            is_duplicate=False,
            existing_context_id=None,
            similarity_score=None,
            # Output fields
            context_document_id=None,
            enrichment_job_id=None,
            # Error handling
            fallback_mode=False,
            requires_manual_review=False,
            errors=[],
            retry_count=0,
            processing_time_ms=0
        )

        # Execute graph
        start_time = time.time()
        final_state = await self.compiled_graph.ainvoke(initial_state)
        final_state["processing_time_ms"] = int((time.time() - start_time) * 1000)

        # Convert to result
        return IngestionResult(
            success=not final_state.get("errors") and not final_state.get("requires_manual_review"),
            context_id=final_state.get("context_document_id"),
            enrichment_job_id=final_state.get("enrichment_job_id"),
            processing_time_ms=final_state["processing_time_ms"],
            errors=final_state.get("errors"),
            requires_review=final_state.get("requires_manual_review", False)
        )
```

**Why Compile Once**:

- Better performance (graph optimization)
- Validates graph structure at startup
- Reusable across requests
- Enables graph versioning

## Repository Structure for Phase 3

```
de_onderbuik_v3/
│
├── ai/
│   └── graphs/                  # [CREATE] LangGraph workflows
│       ├── __init__.py
│       ├── ingestion.py        # Main ingestion graph with sequential flow
│       ├── nodes/              # [CREATE] Graph nodes
│       │   ├── __init__.py
│       │   ├── preprocessing_nodes.py  # pHash computation
│       │   ├── extraction_nodes.py     # Hybrid extraction
│       │   ├── embedding_nodes.py      # Embedding generation
│       │   ├── deduplication_nodes.py  # Duplicate detection
│       │   ├── storage_nodes.py        # Storage coordination
│       │   ├── validation_nodes.py     # Input validation
│       │   └── error_nodes.py          # Error and fallback handling
│       ├── conditions/         # [CREATE] Branching logic
│       │   ├── __init__.py
│       │   └── ingestion_conditions.py
│       └── states/             # [CREATE] State definitions
│           ├── __init__.py
│           └── ingestion_state.py
│
├── workers/                     # [CREATE] Background workers
│   ├── __init__.py
│   ├── queue_manager.py        # Job queue interface
│   ├── job_models.py           # Job definitions
│   └── priorities.py           # Priority calculation
│
├── api/                        # [CREATE] API layer
│   ├── __init__.py
│   ├── routes/                 # [CREATE] API endpoints
│   │   ├── __init__.py
│   │   └── ingestion.py       # Upload endpoint
│   └── dependencies/           # [CREATE] DI setup
│       ├── __init__.py
│       └── graph_factory.py   # Graph initialization
│
├── monitoring/                  # [CREATE] Observability
│   ├── __init__.py
│   ├── graph_tracing.py       # LangSmith integration
│   ├── metrics.py              # Prometheus metrics
│   └── logging.py              # Structured logging
│
├── tests/
│   ├── unit/                   # [EXTEND]
│   │   └── graphs/
│   │       ├── test_ingestion_nodes.py
│   │       └── test_conditions.py
│   └── integration/            # [EXTEND]
│       └── test_ingestion_graph.py
│
└── scripts/                    # [EXTEND]
    └── test_graph.py          # Graph testing utility
```

### File Creation Priority

1. **First Priority (Core Graph)**:

   - `ai/graphs/states/ingestion_state.py` - State definition with all fields
   - `ai/graphs/nodes/preprocessing_nodes.py` - pHash computation node
   - `ai/graphs/nodes/extraction_nodes.py` - Hybrid extraction with internal parallelism
   - `ai/graphs/conditions/ingestion_conditions.py` - Branching logic
   - `ai/graphs/ingestion.py` - Graph assembly with sequential flow

2. **Second Priority (Supporting)**:

   - `ai/graphs/nodes/embedding_nodes.py` - Embedding generation
   - `ai/graphs/nodes/deduplication_nodes.py` - Duplicate detection
   - `ai/graphs/nodes/storage_nodes.py` - Storage coordination
   - `ai/graphs/nodes/error_nodes.py` - Error and fallback handling
   - `workers/queue_manager.py` - Job queueing
   - `api/routes/ingestion.py` - HTTP endpoint

3. **Third Priority (Operations)**:
   - `monitoring/graph_tracing.py` - Observability
   - `tests/integration/test_ingestion_graph.py` - E2E tests
   - `scripts/test_graph.py` - Manual testing

## Implementation Checklist

1. **Graph Construction**

   - [ ] Define IngestionState TypedDict with all required fields
   - [ ] Implement all node functions in sequence
   - [ ] Create condition functions (should_check_duplicates, duplicate_decision)
   - [ ] Assemble and compile graph with correct flow

2. **Node Implementation**

   - [ ] Preprocessing node for pHash computation
   - [ ] Extraction node with internal parallel processing
   - [ ] Embedding generation node
   - [ ] Deduplication node with similarity check
   - [ ] Storage node with transactions
   - [ ] Error handling and fallback nodes

3. **Integration**

   - [ ] Connect to Phase 2 hybrid extractors
   - [ ] Wire up storage adapters
   - [ ] Implement job queue
   - [ ] Add monitoring and tracing

4. **Testing**
   - [ ] Unit test each node independently
   - [ ] Test condition functions with various states
   - [ ] Integration test full graph flow
   - [ ] Load test with concurrent requests
   - [ ] Test error handling and fallback paths

## Testing Requirements

```python
# Critical test scenarios:
- Process 100 images concurrently
- Handle extraction failures gracefully
- Detect duplicates with 95% accuracy
- Complete ingestion in < 3s average
- Rollback storage on partial failure
- Queue enrichment jobs correctly
- Track metrics accurately
```

## Common Pitfalls to Avoid

1. **Don't mutate state outside nodes** - Each node returns new state
2. **Don't skip state validation** - Validate at entry and exit
3. **Don't ignore streaming** - Support SSE for progress updates
4. **Don't forget idempotency** - Same input should produce same result
5. **Don't block on enrichment** - Queue and return immediately
6. **Don't create conflicting graph paths** - Maintain clear sequential flow
7. **Don't compute data in wrong nodes** - Each node should have access to its dependencies

## Success Criteria

- ✅ Graph processes images in < 3 seconds
- ✅ Internal parallel extraction reduces latency by 40%
- ✅ Sequential flow ensures data dependencies are met
- ✅ Deduplication catches 95% of duplicates
- ✅ Storage is transactional and consistent
- ✅ Enrichment jobs are queued asynchronously
- ✅ Errors are handled gracefully with fallback paths
- ✅ Graph can process 100+ images/minute

## Next Phase Dependencies

Phase 4 will require:

- Working ingestion graph
- Job queue operational
- Storage coordination working
- Monitoring in place

Ensure the ingestion graph is stable and well-tested before proceeding to Phase 4.
