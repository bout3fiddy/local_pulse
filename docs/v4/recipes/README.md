# Phase 1 Implementation Recipes

## Overview

This directory contains detailed implementation recipes for Phase 1 of the De Onderbuik v4 Core Data Pipeline. Each recipe provides comprehensive instructions for building a critical component of the system, following the Pragmatic Resilience Architecture principles defined in the system prompt.

## Recipe Organization

Each recipe follows a consistent structure:

- **Overview**: What the component does
- **Location**: Where to create files
- **Contract**: Interfaces to implement
- **Architecture Context**: How it fits in the system
- **Implementation Instructions**: Step-by-step guide with code examples
- **Testing Requirements**: What to test
- **Validation Checklist**: Success criteria
- **Expected Outcomes**: What success looks like

## Phase 1 Components

### [001: Unified Extractor](001_unified_extractor.md)

**Purpose**: Single extraction pipeline for all content (text/images)

**Key Features**:

- Three-tier extraction strategy (pattern/hybrid/full)
- Pattern-first approach for cost optimization
- Graceful degradation on failures
- Narrative generation for searchability

**Critical Files**:

- `core/extraction/unified.py`

---

### [002: Pub/Sub Queue System](002_pubsub_queue_system.md)

**Purpose**: Reliable asynchronous job processing

**Key Features**:

- ChromaDB-backed queue (no new infrastructure)
- Idempotency and visibility timeouts
- Priority-based processing
- Dead letter queue for failed jobs

**Critical Files**:

- `core/queue/queue_service.py`
- `core/queue/queue_manager.py`
- `core/queue/job_models.py`

---

### [003: Worker Pool](003_worker_pool.md)

**Purpose**: Scalable background job processing

**Key Features**:

- Auto-scaling based on queue depth
- Graceful shutdown with job preservation
- Health monitoring and dead worker replacement
- Specialized workers for different job types

**Critical Files**:

- `core/queue/workers.py`
- `workers/base_worker.py`
- `workers/extraction_worker.py`
- `workers/enrichment_worker.py`

---

### [004: POST /ingest Endpoint](004_ingest_endpoint.md)

**Purpose**: Primary entry point for event data

**Key Features**:

- Multipart file upload support
- Input validation and security
- Instant preview with patterns
- Job tracking and status checking

**Critical Files**:

- `api/routes/organizer.py`
- `api/models/ingestion.py`
- `api/middleware/upload_validator.py`

---

### [005: Enrichment Pipeline](005_enrichment_pipeline.md)

**Purpose**: Enhance events with external data

**Key Features**:

- Multi-source enrichment (Google, Tavily, etc.)
- Cost-optimized caching (80% hit rate)
- Parallel API calls for speed
- Budget tracking per organizer

**Critical Files**:

- `workers/enrichment_worker.py`
- `core/enrichment/pipeline_orchestrator.py`
- `core/enrichment/cache_manager.py`

## Implementation Order

Follow this sequence for optimal development:

1. **Unified Extractor** - Core extraction logic needed by everything
2. **Queue System** - Foundation for async processing
3. **Worker Pool** - Processes jobs from queue
4. **Ingestion Endpoint** - User-facing API to submit content
5. **Enrichment Pipeline** - Enhance extracted data

## Architecture Principles Applied

### 1. Contracts First

Each recipe defines clear interfaces before implementation. Components communicate through well-defined contracts, not implementation details.

### 2. Resilience by Design

- Circuit breakers on external services
- Graceful degradation when APIs fail
- Retry logic with exponential backoff
- Dead letter queues for failed jobs

### 3. Observable by Default

- Structured logging throughout
- Metrics collection at every step
- Cost tracking for API calls
- Performance monitoring

### 4. Small, Focused Files

Each file has a single responsibility and stays under 300 lines (excluding documentation).

## Cost Optimization Strategy

The pipeline implements a tiered cost strategy:

| Operation          | Method     | Cost   |
| ------------------ | ---------- | ------ |
| Pattern extraction | Regex      | $0.00  |
| Cache lookup       | ChromaDB   | $0.00  |
| LLM extraction     | GPT-4      | $0.005 |
| Venue enrichment   | Places API | $0.017 |
| Artist enrichment  | Tavily     | $0.008 |

**Expected costs**:

- 70% of extractions use free patterns
- 80% of enrichments hit cache
- Average cost per event: $0.02-0.05

## Performance Targets

| Operation          | Target | Method              |
| ------------------ | ------ | ------------------- |
| Pattern extraction | <10ms  | Pre-compiled regex  |
| Queue operation    | <20ms  | ChromaDB operations |
| Full extraction    | <5s    | Async processing    |
| Enrichment         | <5s    | Parallel API calls  |

## Testing Strategy

Each component requires:

- **Unit tests**: Core logic validation (>80% coverage)
- **Integration tests**: Component interaction
- **Performance tests**: Latency and throughput
- **Error tests**: Failure scenarios
- **Load tests**: Scaling behavior

## Common Patterns

### Async Everything

```python
async def process(self, data):
    # All I/O operations are async
    result = await external_service.call()
```

### Circuit Breakers

```python
@circuit_breaker(failure_threshold=5)
async def call_api(self):
    # Protected external call
```

### Structured Logging

```python
logger.info(
    "Operation completed",
    extra={
        "correlation_id": correlation_id,
        "duration_ms": duration,
        "cost": cost
    }
)
```

### Graceful Degradation

```python
try:
    result = await premium_service()
except ServiceError:
    result = await fallback_service()
```

## Deployment Considerations

### Environment Variables

```bash
# Required
OPENROUTER_API_KEY=...
CHROMADB_URL=...

# Optional
MAX_WORKERS=5
QUEUE_VISIBILITY_TIMEOUT=60
ENRICHMENT_BUDGET_DEFAULT=10.00
```

### Resource Requirements

- **Memory**: 2GB minimum (4GB recommended)
- **CPU**: 2 cores minimum (4 cores for production)
- **Storage**: 10GB for ChromaDB

### Monitoring Setup

- Prometheus metrics endpoint: `/metrics`
- Health check: `/health`
- Structured logs to stdout (JSON format)

## Troubleshooting Guide

### Queue Backing Up

1. Check worker pool health
2. Verify ChromaDB connectivity
3. Look for circuit breaker trips
4. Scale up workers if needed

### High Error Rate

1. Check external API status
2. Verify API keys and limits
3. Review circuit breaker states
4. Check for malformed input

### Slow Processing

1. Monitor cache hit rates
2. Check for sequential API calls
3. Verify worker concurrency
4. Review database performance

## Success Metrics

### Phase 1 Completion Criteria

- [ ] All 5 components implemented
- [ ] Integration tests passing
- [ ] Performance targets met
- [ ] Cost per event < $0.10
- [ ] 80% cache hit rate achieved
- [ ] Zero message loss under load

### Key Performance Indicators

- **Extraction success rate**: >95%
- **Queue processing latency**: <30s p99
- **Enrichment cache hit rate**: >80%
- **API cost per event**: <$0.05
- **System availability**: >99.9%

## Next Steps (Phase 2)

After Phase 1 completion:

1. Add WebSocket support for real-time updates
2. Implement batch processing for efficiency
3. Add more enrichment sources
4. Build collaborative enhancement UI
5. Create analytics dashboard

---

## Recipe Principles

Each recipe follows these principles:

1. **Complete Context**: Everything needed to implement is included
2. **Example-Driven**: Code examples show the way
3. **Error Aware**: Common pitfalls explicitly called out
4. **Test-First Mindset**: Testing requirements defined upfront
5. **Production Ready**: Includes monitoring, logging, and error handling

---

_"Build pyramids, not Jenga towers."_
