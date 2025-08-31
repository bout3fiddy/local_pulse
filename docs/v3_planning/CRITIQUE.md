# De Onderbuik v3 Architecture Critique

> **Note**: This critique was written on 2024-01-10 for the initial structured-data architecture.
> The architecture has since evolved to a context-first approach where all data is stored as
> natural language contexts with embeddings. This document is preserved for historical reference.

## Executive Summary

The v3 architecture represents a significant improvement over v2, addressing the core issues of maintainability, iteration speed, and over-engineering. The shift to LangGraph/LangChain is well-motivated, and the two-path architecture (ingestion vs conversation) provides clear separation of concerns. However, several architectural decisions warrant deeper examination.

## Strengths

### 1. Framework Alignment

The move to LangGraph as the primary orchestration framework is excellent. It provides:

- Built-in state management and persistence
- Clear graph visualization for debugging
- Established patterns for agent communication
- Native streaming support

### 2. Simplified Data Model

The consolidation to 5 core collections (`raw_data`, `event_posters`, `venue`, `entity`, `event_metadata`) is a massive improvement over the fragmented v2 structure. The many-to-many relationships are properly modeled.

### 3. Removal of Technical Debt

- Eliminating Replicate dependency reduces complexity and cost
- Removing multi-poster support simplifies the entire pipeline
- Single-model approach (Gemini 2.5) reduces provider management overhead

### 4. Memory Strategy

The hybrid approach (session + user memory with summarization after 10 sessions) is pragmatic and cost-effective. The 40% context window budget is conservative enough to avoid token limits.

## Critical Issues

### 1. Synchronous Firestore with ThreadPool

**Problem**: Using the sync Firestore client with threadpool offloading is a band-aid solution that will create performance bottlenecks.

**Impact**:

- Thread pool exhaustion under load
- Increased latency from context switching
- Difficult debugging of async/sync boundary issues
- Memory overhead from thread management

**Recommendation**: Invest time in properly fixing the async Firestore client issues. The async iterator problems mentioned are likely solvable with proper error handling and connection management. Consider:

- Using `google-cloud-firestore` v2.11+ which has improved async support
- Implementing proper retry logic with exponential backoff
- Using connection pooling with circuit breakers

### 2. Single Railway Service Architecture

**Problem**: Deploying both API and web UI as a single service violates separation of concerns and creates scaling challenges.

**Impact**:

- Cannot scale API independently from web UI
- SSE connections will consume worker threads
- Single point of failure for entire system
- Difficult to implement different caching strategies

**Recommendation**: Deploy as two services on Railway:

- API service (FastAPI) with auto-scaling
- Web service (lightweight nginx + static files) with SSE proxy
- This costs marginally more but provides significant operational benefits

### 3. Missing Queue/Background Processing

**Problem**: The enrichment pipeline runs synchronously within the request cycle.

**Impact**:

- Request timeouts for complex enrichments
- Poor user experience with long waits
- No retry mechanism for failed enrichments
- Cannot handle provider rate limits gracefully

**Recommendation**: Implement async background processing:

- Use Cloud Tasks or Redis Queue for enrichment jobs
- Return immediate response with job ID
- Poll or use webhooks for completion notification
- This aligns with the "background enrichment" requirement in WHY_V3.md

### 4. Graph State Management Concerns

**Problem**: The proposed `TypedDict` state objects will become unwieldy as the system grows.

**Impact**:

- Type safety issues with optional fields
- State mutation bugs
- Difficult to track state evolution
- No versioning for state schema changes

**Recommendation**:

- Use Pydantic models instead of TypedDict for state
- Implement state versioning from day one
- Consider using LangGraph's checkpointing for state recovery
- Add state validation at graph boundaries

### 5. Tool Autonomy vs Control

**Problem**: The plan suggests "fully autonomous agents" but then immediately constrains them to "specific domains."

**Contradiction**: This creates confusion about the actual level of autonomy.

**Recommendation**: Be explicit about tool boundaries:

- Define tool groups (e.g., `read_tools`, `write_tools`, `enrichment_tools`)
- Use LangChain's tool filtering to enforce boundaries
- Document which agent has access to which tools
- Consider a capability-based security model

## Missing Components

### 1. Error Recovery Strategy

The plan lacks detail on handling:

- Partial enrichment failures
- Provider outages
- Malformed poster images
- Rate limiting

**Needed**: Circuit breakers, fallback strategies, and graceful degradation paths.

### 2. Caching Layer

No mention of caching strategy for:

- Enriched entities (to avoid re-enrichment)
- User sessions
- Firestore query results
- Model responses

**Impact**: Unnecessary API calls and increased costs.

### 3. Observability Beyond Logging

The plan mentions structured logging but lacks:

- Distributed tracing (critical for graph debugging)
- Metrics aggregation
- Performance profiling
- A/B testing infrastructure

**Recommendation**: Integrate OpenTelemetry from the start.

### 4. Security Considerations

Limited discussion of:

- Input validation for uploaded images
- Prompt injection prevention (mentioned in old docs but not in v3)
- Rate limiting per user
- API key rotation strategy
- CORS configuration details

### 5. Development Workflow

No mention of:

- Local development setup
- Graph testing strategies
- Mock LLM for development
- Database migration strategy

## Architectural Inconsistencies

### 1. CLI as "Thin Client"

The plan states the CLI should be a "thin client" but also needs to handle SSE streaming and display rich formatting. This is contradictory.

**Resolution**: Either:

- Make CLI truly thin (just API calls, basic output)
- Or acknowledge it needs client-side logic for streaming/formatting

### 2. Firebase Auth vs Simple JWT

Using Firebase Auth for a single provider (Google) is overkill.

**Alternative**: Direct Google OAuth2 with self-managed JWTs would be simpler and more portable.

### 3. HTMX for Complex Interactions

HTMX is great for simple interactions, but streaming chat with rich formatting might push its limits.

**Consider**: A hybrid approach where critical UX components use minimal vanilla JS.

## Performance Concerns

### 1. Enrichment Latency

Running Tavily searches + LLM synthesis sequentially will be slow.

**Solution**: Parallelize enrichment tasks within the subgraph.

### 2. Memory Assembly

Loading 10 sessions of memory on every request is expensive.

**Solution**: Implement lazy loading and memory indexing.

### 3. SSE Connection Management

No discussion of connection limits or keepalive strategy.

**Needed**: Connection pooling and client reconnection logic.

## Cost Optimization Gaps

### 1. Duplicate Work

The plan doesn't address avoiding re-enrichment of already-enriched entities.

**Solution**: Entity-level caching with TTL.

### 2. Model Selection

Using Gemini 2.5 Flash for everything might not be cost-optimal.

**Consider**: Cheaper models for simple tasks (classification, validation).

### 3. Token Optimization

No mention of prompt optimization or response streaming strategies.

## Positive Design Decisions

### 1. Perceptual Hash + Text Fingerprint

The dual deduplication strategy is robust and well-thought-out.

### 2. Reference-Based Relationships

Using Firestore document references maintains data integrity.

### 3. Cost Tracking Middleware

Building this in from the start is excellent foresight.

### 4. SSE for Streaming

Better choice than WebSockets for this use case.

## Recommendations Priority

### High Priority (Address Before Implementation)

1. Fix async Firestore properly instead of threadpool hack
2. Add background job processing for enrichment
3. Design error recovery strategy
4. Implement caching layer design

### Medium Priority (Can Iterate)

1. Split to two Railway services
2. Add distributed tracing
3. Improve state management with Pydantic
4. Design security model

### Low Priority (Post-MVP)

1. Optimize model selection
2. Add A/B testing
3. Implement advanced memory indexing

## Conclusion

The v3 architecture is a significant step forward and addresses the core pain points identified in WHY_V3.md. The shift to LangGraph/LangChain is the right direction, and the simplified data model is excellent.

However, the plan needs refinement in:

1. **Async handling**: Properly solve the Firestore async issues
2. **Background processing**: Don't run enrichment synchronously
3. **Error handling**: Define failure modes and recovery
4. **Caching**: Reduce unnecessary API calls
5. **Observability**: Go beyond basic logging

The architecture will work as specified but may face scaling and reliability challenges in production. Addressing the high-priority issues before implementation will save significant refactoring later.

The strongest aspect is the clear separation between ingestion and conversation paths. This provides a solid foundation for iteration. The weakest aspect is the operational infrastructure (deployment, scaling, monitoring) which feels under-designed.

Overall assessment: **7/10** - Good foundation with fixable issues. The core concepts are sound, but operational details need work before this is production-ready.
