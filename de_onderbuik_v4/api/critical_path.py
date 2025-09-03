"""
Critical Path API - Minimal Viable System

Purpose:
    Integrate all critical path components to prove the architecture works
    with zero external LLM dependencies and minimal complexity.

Critical Components:
    - CriticalPathAPI: Main API class
    - Query processing pipeline
    - Health check aggregation
    - Cache integration
    - Metrics collection

Navigation Guide:
    1. __init__: Component initialization
    2. _setup_routes(): API endpoint configuration
    3. process_query(): Main query processing pipeline
    4. health_check(): Component health aggregation

Design Decisions:
    - Single API class for simplicity (will be split in production)
    - Correlation IDs for request tracing
    - Cache all successful responses
    - Return detailed metrics in responses for debugging
    - Never let exceptions escape to user

Dependencies:
    - Uses: PatternClassifier, FirestoreSearchEngine, TemplateResponseGenerator, MemoryCache
    - Framework: FastAPI

Example Usage:
    api = CriticalPathAPI("gcp-project-id")
    app = api.app  # FastAPI instance
    # Run with: uvicorn api.critical_path:app
"""

import time
import uuid
import logging
from typing import Dict, Any

from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import JSONResponse
import prometheus_client

from core.classification.pattern_classifier import PatternClassifier
from core.search.firestore_search import FirestoreSearchEngine
from core.response.template_generator import TemplateResponseGenerator
from core.cache.memory_cache import MemoryCache
from core.contracts.search import SearchQuery
from core.contracts.response import ResponseContext

# Structured logging
logger = logging.getLogger(__name__)

# Prometheus metrics
query_counter = prometheus_client.Counter(
    'queries_total', 'Total queries processed',
    ['complexity', 'status']
)
query_latency = prometheus_client.Histogram(
    'query_latency_seconds', 'Query processing latency',
    ['complexity']
)
cache_hit_counter = prometheus_client.Counter(
    'cache_hits_total', 'Cache hits',
    ['cache_level']
)


class CriticalPathAPI:
    """
    Minimal viable API that proves our architecture works.
    No LLM dependencies, no complex features - just the core flow.

    Pipeline:
    1. Classify query (microseconds)
    2. Check cache (<1ms)
    3. Search if needed (<500ms)
    4. Generate response (<10ms)
    5. Cache results

    Performance targets:
    - Greetings: <10ms
    - Cached queries: <50ms
    - Database queries: <2s
    """

    def __init__(self, project_id: str):
        """
        Initialize critical path components.

        Args:
            project_id: GCP project ID for Firestore
        """

        logger.info(f"Initializing CriticalPathAPI for project: {project_id}")

        # Initialize components
        self.classifier = PatternClassifier()
        self.search_engine = FirestoreSearchEngine(project_id)
        self.response_generator = TemplateResponseGenerator()
        self.cache = MemoryCache()

        # Create FastAPI app
        self.app = FastAPI(
            title="De Onderbuik v4 - Critical Path",
            version="1.0.0",
            description="Minimal viable system with zero LLM dependencies"
        )

        self._setup_routes()
        self._setup_middleware()

        logger.info("CriticalPathAPI initialized successfully")

    def _setup_middleware(self):
        """Setup request middleware for logging and metrics."""

        @self.app.middleware("http")
        async def log_requests(request: Request, call_next):
            """Log all requests with correlation ID."""

            correlation_id = request.headers.get('X-Correlation-Id', str(uuid.uuid4()))
            request.state.correlation_id = correlation_id

            start_time = time.time()

            # Add correlation ID to logs
            logger.info(
                f"Request: {request.method} {request.url.path}",
                extra={"correlation_id": correlation_id}
            )

            response = await call_next(request)

            # Log response time
            duration = time.time() - start_time
            logger.info(
                f"Response: {response.status_code} in {duration:.3f}s",
                extra={"correlation_id": correlation_id}
            )

            # Add correlation ID to response
            response.headers["X-Correlation-Id"] = correlation_id

            return response

    def _setup_routes(self):
        """Setup API routes."""

        @self.app.post("/query")
        async def process_query(request: Request) -> JSONResponse:
            """
            Process query through critical path.

            Request body:
                {
                    "query": "tonight in Utrecht"
                }

            Response:
                {
                    "response": "I found 5 events tonight in Utrecht...",
                    "mode": "template",
                    "confidence": 0.95,
                    "cost_usd": 0.001,
                    "results_count": 5,
                    "databases_used": ["firestore"],
                    "search_status": "success",
                    "cache_hit": false,
                    "correlation_id": "uuid",
                    "latency_ms": 250
                }
            """

            start_time = time.time()
            correlation_id = request.state.correlation_id

            try:
                # Parse request
                body = await request.json()
                query = body.get("query", "").strip()

                if not query:
                    raise HTTPException(status_code=400, detail="Query is required")

                logger.info(
                    f"Processing query: {query}",
                    extra={"correlation_id": correlation_id}
                )

                # Step 1: Classify query (microseconds)
                classification = self.classifier.classify(query, correlation_id)

                # Record metrics
                query_counter.labels(
                    complexity=classification.complexity.value,
                    status="processing"
                ).inc()

                # Step 2: Check cache
                cached_response = await self.cache.get(classification.cache_key)
                if cached_response:
                    cache_hit_counter.labels(cache_level="L1").inc()

                    # Update latency and return
                    cached_response["cache_hit"] = True
                    cached_response["correlation_id"] = correlation_id
                    cached_response["latency_ms"] = int((time.time() - start_time) * 1000)

                    logger.info(
                        f"Returning cached response",
                        extra={"correlation_id": correlation_id}
                    )

                    return JSONResponse(cached_response)

                # Step 3: Handle greetings (no search needed)
                if classification.complexity.value == "greeting":
                    context = ResponseContext(
                        original_query=query,
                        search_results=[],
                        classification=classification,
                        correlation_id=correlation_id
                    )

                    response = await self.response_generator.generate(context)

                    result = {
                        "response": response.text,
                        "mode": response.mode.value,
                        "confidence": response.confidence,
                        "cost_usd": response.cost_usd,
                        "databases_used": [],
                        "cache_hit": False,
                        "correlation_id": correlation_id,
                        "latency_ms": int((time.time() - start_time) * 1000)
                    }

                    # Cache the response
                    await self.cache.set(classification.cache_key, result, ttl=3600)

                    # Record success
                    query_counter.labels(
                        complexity=classification.complexity.value,
                        status="success"
                    ).inc()

                    return JSONResponse(result)

                # Step 4: Execute search (only Firestore for now)
                search_query = SearchQuery(
                    filters=classification.extracted_params,
                    top_k=10,
                    timeout_seconds=5.0,
                    correlation_id=correlation_id
                )

                logger.info(
                    f"Executing search with filters: {classification.extracted_params}",
                    extra={"correlation_id": correlation_id}
                )

                search_response = await self.search_engine.search(search_query)

                # Step 5: Generate response
                context = ResponseContext(
                    original_query=query,
                    search_results=search_response.results,
                    classification=classification,
                    correlation_id=correlation_id
                )

                response = await self.response_generator.generate(context)

                # Step 6: Build final response
                result = {
                    "response": response.text,
                    "mode": response.mode.value,
                    "confidence": response.confidence,
                    "cost_usd": response.cost_usd + classification.estimated_cost_usd,
                    "results_count": len(search_response.results),
                    "databases_used": search_response.sources_used,
                    "search_status": search_response.status.value,
                    "cache_hit": False,
                    "correlation_id": correlation_id,
                    "latency_ms": int((time.time() - start_time) * 1000)
                }

                # Cache successful responses
                if search_response.status.value != "total_failure":
                    await self.cache.set(classification.cache_key, result, ttl=1800)

                # Record metrics
                query_counter.labels(
                    complexity=classification.complexity.value,
                    status="success" if search_response.status.value != "total_failure" else "failure"
                ).inc()

                query_latency.labels(
                    complexity=classification.complexity.value
                ).observe(time.time() - start_time)

                logger.info(
                    f"Query processed successfully",
                    extra={
                        "correlation_id": correlation_id,
                        "latency_ms": result["latency_ms"],
                        "results_count": result.get("results_count", 0)
                    }
                )

                return JSONResponse(result)

            except HTTPException:
                raise
            except Exception as e:
                logger.error(
                    f"Query processing error: {e}",
                    extra={"correlation_id": correlation_id},
                    exc_info=True
                )

                # Record failure
                query_counter.labels(
                    complexity="unknown",
                    status="error"
                ).inc()

                return JSONResponse(
                    status_code=500,
                    content={
                        "error": "Internal server error",
                        "correlation_id": correlation_id,
                        "latency_ms": int((time.time() - start_time) * 1000)
                    }
                )

        @self.app.get("/health")
        async def health_check():
            """
            Health check endpoint.

            Returns:
                {
                    "status": "healthy|degraded",
                    "checks": {
                        "classifier": "healthy",
                        "response_generator": "healthy",
                        "firestore": "healthy|unhealthy",
                        "memory_cache": "healthy"
                    },
                    "cache_stats": {
                        "hits": 100,
                        "misses": 20,
                        "hit_rate": 0.83,
                        "cache_size": 50
                    }
                }
            """

            logger.debug("Performing health check")

            checks = {
                "classifier": "healthy",  # No dependencies
                "response_generator": "healthy",  # No dependencies
            }

            # Check search engine
            search_health = await self.search_engine.health_check()
            checks.update(search_health)

            # Check cache
            cache_health = await self.cache.health_check()
            checks.update(cache_health)

            # Determine overall status
            overall = "healthy" if all(
                v == "healthy" for v in checks.values()
            ) else "degraded"

            return {
                "status": overall,
                "checks": checks,
                "cache_stats": self.cache.get_stats()
            }

        @self.app.get("/metrics")
        async def metrics():
            """
            Prometheus metrics endpoint.

            Returns metrics in Prometheus text format.
            """
            return prometheus_client.generate_latest()


# For running with uvicorn
def create_app():
    """Factory function for creating the app."""
    import os
    project_id = os.getenv("GCP_PROJECT_ID", "de-onderbuik-v4")
    api = CriticalPathAPI(project_id)
    return api.app

# Create app instance
app = create_app()
