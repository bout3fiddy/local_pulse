"""
Main Application - Complete De Onderbuik v4 with Queue and Ingestion

Purpose:
    Full production API with all Phase 1 components integrated:
    - Query processing (Event Seekers)
    - Content ingestion (Event Organizers)
    - Background job processing (Worker Pool)
    - ChromaDB with built-in embeddings

Critical Components:
    - FastAPI application with all endpoints
    - Worker pool for background processing
    - ChromaDB queue and storage
    - Ingestion endpoint for data entry

Navigation Guide:
    1. create_app(): Main application factory
    2. Worker pool initialization on startup
    3. All endpoints integrated
    4. Graceful shutdown handling

Design Decisions:
    - Single unified application vs microservices (simpler deployment)
    - ChromaDB for everything (queue, storage, cache)
    - Built-in embeddings vs OpenAI (cost savings)
    - Trade-off: Monolith simplicity vs service isolation

Dependencies:
    - Framework: FastAPI, uvicorn
    - Storage: ChromaDB (no Redis, no Firestore)
    - External: OpenRouter for LLM only (not embeddings)

Example Usage:
    # Start the complete application
    uvicorn de_onderbuik_v4.api.main_app:app --host 0.0.0.0 --port 8000
    
    # Or programmatically:
    app = create_app()
    uvicorn.run(app, host="0.0.0.0", port=8000)

Performance Notes:
    - Startup: ~2s (ChromaDB init + worker pool)
    - Memory: ~300MB with workers
    - Supports 100+ req/s
"""

import asyncio
import time
import uuid
import logging
import os
from contextlib import asynccontextmanager
from typing import Dict, Any, Optional

from dotenv import load_dotenv
from fastapi import FastAPI, Request, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from ..core.queue.chromadb_queue import ChromaDBQueueService
from ..core.queue.worker_pool import WorkerPool
from ..core.vector.chromadb_store import ChromaDBVectorStore
from ..core.classification.pattern_classifier import PatternClassifier
from ..core.response.template_generator import TemplateResponseGenerator
from ..core.observability.structured_logger import get_logger
from ..core.orchestration import ConversationOrchestrator
from ..core.database.chromadb_manager import ChromaDBManager

from .routes.organizer import router as organizer_router
from .routes.enrichment import router as enrichment_router
from .observability_middleware import observability_middleware

# Import frontend components
from ..interfaces.web.routes.ui import router as ui_router
from ..interfaces.api.routes.sse import router as sse_router
from ..interfaces.web.middleware.security import SecurityMiddleware

logger = get_logger(__name__)

# Global instances
worker_pool: Optional[WorkerPool] = None
queue_service: Optional[ChromaDBQueueService] = None
vector_store: Optional[ChromaDBVectorStore] = None
conversation_orchestrator: Optional[ConversationOrchestrator] = None
db_manager: Optional[ChromaDBManager] = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Manage application lifecycle.
    
    Starts worker pool on startup, stops on shutdown.
    """
    global worker_pool, queue_service, vector_store, conversation_orchestrator, db_manager
    
    logger.info("Starting De Onderbuik v4 application with LangGraph Orchestration")
    
    # Initialize core services
    persist_dir = os.getenv("CHROMADB_PERSIST_DIR", "./chromadb_data")
    
    # Initialize ChromaDB manager
    db_manager = ChromaDBManager()
    await db_manager.connect()
    
    # Initialize legacy services for compatibility
    queue_service = ChromaDBQueueService(persist_directory=persist_dir)
    vector_store = ChromaDBVectorStore(persist_directory=persist_dir)
    
    # Initialize new conversation orchestrator
    conversation_orchestrator = ConversationOrchestrator(
        db_manager=db_manager,
        enable_persistence=True
    )
    
    # Start worker pool
    worker_pool = WorkerPool(chromadb_persist_dir=persist_dir)
    await worker_pool.start(
        num_extraction_workers=2,
        num_enrichment_workers=1
    )
    
    logger.info("Application started successfully")
    
    yield  # Application runs
    
    # Shutdown
    logger.info("Shutting down application")
    
    if worker_pool:
        await worker_pool.stop()
    
    logger.info("Application shutdown complete")


def create_app() -> FastAPI:
    """
    Create and configure the FastAPI application.
    
    @return: Configured FastAPI app
    """
    # Load environment variables from .env file
    load_dotenv()
    
    app = FastAPI(
        title="De Onderbuik v4",
        description="AI-powered event discovery platform",
        version="4.0.0",
        lifespan=lifespan
    )
    
    # Add security middleware (must be first)
    app.add_middleware(
        SecurityMiddleware,
        csrf_exempt_paths={
            "/api/v1/sse/",
            "/health",
            "/metrics",
            "/static/",
            "/organizer/",
            "/enrichment/",
            "/api/",
        },
        rate_limit_requests=100,
        rate_limit_window=60,
        enable_rate_limiting=True
    )
    
    # Add CORS middleware
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],  # Configure appropriately for production
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    
    # Add observability middleware
    app.middleware("http")(observability_middleware)
    
    # Initialize components
    classifier = PatternClassifier()
    template_generator = TemplateResponseGenerator()
    
    # Include API routers
    app.include_router(organizer_router)
    app.include_router(enrichment_router)
    app.include_router(sse_router)
    
    # Include frontend UI router
    app.include_router(ui_router)
    
    # Mount static files
    from pathlib import Path
    static_dir = Path(__file__).parent.parent / "interfaces" / "web" / "static"
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")
    
    # Root endpoint now serves the chat interface (handled by ui_router)
    # API information moved to /api/info
    
    @app.get("/api/info")
    async def api_info():
        """API information endpoint."""
        return {
            "name": "De Onderbuik v4",
            "status": "operational",
            "endpoints": {
                "orchestrate": "POST /api/v1/orchestrate - Advanced conversation with LangGraph + mem0",
                "orchestrate_stream": "POST /api/v1/orchestrate/stream - Streaming conversation with real-time updates",
                "chat": "POST /api/v1/chat - Legacy chat with AI",
                "query": "POST /query - Process event queries",
                "organizer_ingest": "POST /organizer/ingest - Ingest event content",
                "organizer_status": "GET /organizer/ingest/{job_id}/status - Check job status",
                "organizer_batch": "POST /organizer/ingest/batch - Batch content ingestion",
                "enrichment_trigger": "POST /enrichment/enrich/{event_id} - Manual enrichment",
                "enrichment_cache": "GET /enrichment/cache/stats - Cache statistics",
                "enrichment_costs": "GET /enrichment/costs - Cost tracking",
                "enrichment_health": "GET /enrichment/health - Enrichment system health",
                "health": "GET /health - System health check",
                "metrics": "GET /metrics - System metrics"
            }
        }
    
    @app.post("/api/v1/orchestrate")
    async def orchestrated_chat_endpoint(request: Request) -> JSONResponse:
        """
        New orchestrated chat endpoint using LangGraph with mem0.
        
        Provides advanced conversation management with memory and context.
        """
        start_time = time.time()
        correlation_id = str(uuid.uuid4())
        
        try:
            # Parse request
            if request.headers.get("content-type", "").startswith("multipart/form-data"):
                form = await request.form()
                message = form.get("message", "")
                user_id = form.get("user_id")
                session_id = form.get("session_id")
                organizer_id = form.get("organizer_id")
            else:
                body = await request.json()
                message = body.get("message", "")
                user_id = body.get("user_id")
                session_id = body.get("session_id")
                organizer_id = body.get("organizer_id")
            
            if not message:
                raise HTTPException(status_code=400, detail="Message is required")
            
            logger.info(
                "Processing orchestrated chat message",
                extra={
                    "message": message[:100],
                    "user_id": user_id,
                    "session_id": session_id,
                    "correlation_id": correlation_id
                }
            )
            
            # Use conversation orchestrator
            if conversation_orchestrator:
                result = await conversation_orchestrator.invoke({
                    "query": message,
                    "user_id": user_id,
                    "session_id": session_id,
                    "organizer_id": organizer_id
                })
                
                # Add processing metadata
                result["processing_time_ms"] = int((time.time() - start_time) * 1000)
                result["correlation_id"] = correlation_id
                result["orchestrated"] = True
                
                return JSONResponse(content=result)
            else:
                # Fallback to legacy endpoint
                return await chat_endpoint_legacy(request, correlation_id, start_time)
                
        except HTTPException:
            raise
        except Exception as e:
            logger.error(
                f"Orchestrated chat failed: {e}",
                extra={"correlation_id": correlation_id},
                exc_info=True
            )
            return JSONResponse(
                status_code=500,
                content={
                    "error": "Internal server error",
                    "correlation_id": correlation_id,
                    "orchestrated": True
                }
            )

    @app.post("/api/v1/orchestrate/stream")
    async def orchestrated_stream_endpoint(request: Request):
        """
        Streaming orchestrated chat endpoint using LangGraph.
        
        Returns Server-Sent Events for real-time conversation updates.
        """
        correlation_id = str(uuid.uuid4())
        
        try:
            # Parse request
            body = await request.json()
            message = body.get("message", "")
            user_id = body.get("user_id")
            session_id = body.get("session_id")
            organizer_id = body.get("organizer_id")
            
            if not message:
                raise HTTPException(status_code=400, detail="Message is required")
            
            logger.info(
                "Processing orchestrated streaming chat",
                extra={
                    "message": message[:100],
                    "user_id": user_id,
                    "correlation_id": correlation_id
                }
            )
            
            async def generate_stream():
                """Generate Server-Sent Events stream."""
                if conversation_orchestrator:
                    try:
                        async for chunk in conversation_orchestrator.stream({
                            "query": message,
                            "user_id": user_id,
                            "session_id": session_id,
                            "organizer_id": organizer_id
                        }):
                            # Format as Server-Sent Events
                            import json
                            yield f"data: {json.dumps(chunk)}\n\n"
                        
                        # Send completion event
                        yield f"data: {json.dumps({'event': 'complete', 'correlation_id': correlation_id})}\n\n"
                        
                    except Exception as e:
                        logger.error(f"Streaming failed: {e}", exc_info=True)
                        yield f"data: {json.dumps({'error': str(e), 'correlation_id': correlation_id})}\n\n"
                else:
                    yield f"data: {json.dumps({'error': 'Orchestrator not available', 'correlation_id': correlation_id})}\n\n"
            
            return StreamingResponse(
                generate_stream(),
                media_type="text/event-stream",
                headers={
                    "Cache-Control": "no-cache",
                    "Connection": "keep-alive",
                    "Access-Control-Allow-Origin": "*",
                    "Access-Control-Allow-Headers": "Cache-Control"
                }
            )
            
        except HTTPException:
            raise
        except Exception as e:
            logger.error(
                f"Stream setup failed: {e}",
                extra={"correlation_id": correlation_id},
                exc_info=True
            )
            raise HTTPException(status_code=500, detail="Stream setup failed")

    async def chat_endpoint_legacy(request: Request, correlation_id: str, start_time: float) -> JSONResponse:
        """
        Legacy chat endpoint for backwards compatibility.
        
        Processes user messages and returns responses, optionally via job queue.
        """
        # Use passed parameters
        
        try:
            # Handle form data (for file uploads) or JSON
            if request.headers.get("content-type", "").startswith("multipart/form-data"):
                form = await request.form()
                message = form.get("message", "")
                context_id = form.get("context_id")
                language = form.get("language", "en")
                uploaded_file = form.get("file")
            else:
                body = await request.json()
                message = body.get("message", "")
                context_id = body.get("context_id")
                language = body.get("language", "en")
                uploaded_file = None
            
            if not message:
                raise HTTPException(status_code=400, detail="Message is required")
            
            logger.info(
                "Processing chat message",
                extra={
                    "message": message[:100],
                    "context_id": context_id,
                    "language": language,
                    "has_file": uploaded_file is not None,
                    "correlation_id": correlation_id
                }
            )
            
            # For now, use the same query processing logic
            # In a full implementation, this would integrate with conversation management
            
            # Classify query
            classification = classifier.classify(message, correlation_id)
            
            # Check cache first
            cached_response = vector_store.get_from_cache(classification.cache_key)
            if cached_response:
                return JSONResponse(content={
                    "response": cached_response,
                    "context_id": context_id or str(uuid.uuid4()),
                    "cache_hit": True,
                    "processing_time_ms": int((time.time() - start_time) * 1000),
                    "correlation_id": correlation_id
                })
            
            # Search events using ChromaDB
            results = vector_store.search(
                query=message,
                filters=_extract_filters(message),
                limit=5  # Fewer for chat interface
            )
            
            # Generate chat response
            if results:
                response = template_generator.generate_response(
                    classification.complexity,
                    len(results),
                    results[:3]
                )
            else:
                response = "I couldn't find any events matching your request. Try asking about different types of events or locations in Amsterdam."
            
            # Cache response
            vector_store.add_to_cache(classification.cache_key, response, ttl=1800)
            
            # Return chat response
            chat_response = {
                "response": response,
                "context_id": context_id or str(uuid.uuid4()),
                "cache_hit": False,
                "processing_time_ms": int((time.time() - start_time) * 1000),
                "correlation_id": correlation_id,
                "results_count": len(results),
                "language": language
            }
            
            return JSONResponse(content=chat_response)
            
        except HTTPException:
            raise
        except Exception as e:
            logger.exception(
                f"Chat endpoint error: {e}",
                extra={"correlation_id": correlation_id}
            )
            return JSONResponse(
                status_code=500,
                content={
                    "error": "Sorry, I encountered an error processing your message. Please try again.",
                    "correlation_id": correlation_id
                }
            )
    
    @app.post("/query")
    async def process_query(request: Request) -> JSONResponse:
        """
        Process event search query.
        
        Uses ChromaDB for semantic search with built-in embeddings.
        """
        start_time = time.time()
        correlation_id = str(uuid.uuid4())
        
        try:
            body = await request.json()
            query = body.get("query", "")
            
            if not query:
                raise HTTPException(status_code=400, detail="Query is required")
            
            logger.info(
                "Processing query",
                extra={
                    "query": query[:100],
                    "correlation_id": correlation_id
                }
            )
            
            # Classify query
            classification = classifier.classify(query, correlation_id)
            
            # Check cache first
            cached_response = vector_store.get_from_cache(classification.cache_key)
            if cached_response:
                return JSONResponse(content={
                    "response": cached_response,
                    "cache_hit": True,
                    "latency_ms": (time.time() - start_time) * 1000,
                    "correlation_id": correlation_id
                })
            
            # Search events using ChromaDB
            results = vector_store.search(
                query=query,
                filters=_extract_filters(query),
                limit=10
            )
            
            # Generate response
            if results:
                response = template_generator.generate_response(
                    classification.complexity,
                    len(results),
                    results[:3]  # Top 3 for response
                )
            else:
                response = "I couldn't find any events matching your query. Try different search terms or check back later for new events."
            
            # Cache response
            vector_store.add_to_cache(
                classification.cache_key,
                response,
                {"query": query, "result_count": len(results)}
            )
            
            latency_ms = (time.time() - start_time) * 1000
            
            logger.info(
                "Query processed",
                extra={
                    "latency_ms": latency_ms,
                    "result_count": len(results),
                    "cache_hit": False
                }
            )
            
            return JSONResponse(content={
                "response": response,
                "results": results[:5],  # Return top 5 results
                "total_results": len(results),
                "cache_hit": False,
                "latency_ms": latency_ms,
                "correlation_id": correlation_id
            })
            
        except HTTPException:
            raise
        except Exception as e:
            logger.error(
                f"Query processing failed: {e}",
                extra={"correlation_id": correlation_id, "error": str(e)}
            )
            raise HTTPException(status_code=500, detail=str(e))
    
    @app.get("/health")
    async def health_check():
        """
        System health check.
        
        Checks all critical components.
        """
        health = {
            "status": "healthy",
            "timestamp": datetime.now().isoformat(),
            "components": {}
        }
        
        # Check ChromaDB
        try:
            stats = vector_store.get_stats()
            health["components"]["chromadb"] = {
                "status": "healthy",
                "events": stats.get("events_count", 0)
            }
        except Exception as e:
            health["components"]["chromadb"] = {
                "status": "unhealthy",
                "error": str(e)
            }
            health["status"] = "degraded"
        
        # Check worker pool
        if worker_pool:
            worker_health = await worker_pool.get_health()
            health["components"]["workers"] = {
                "status": "healthy",
                "active_workers": worker_health["total_workers"],
                "queue_stats": worker_health["queue"]
            }
        else:
            health["components"]["workers"] = {"status": "not_initialized"}
            health["status"] = "degraded"
        
        # Check queue
        if queue_service:
            queue_stats = await queue_service.get_queue_stats()
            health["components"]["queue"] = {
                "status": "healthy",
                "pending_jobs": queue_stats.get("pending", 0),
                "processing_jobs": queue_stats.get("processing", 0)
            }
        else:
            health["components"]["queue"] = {"status": "not_initialized"}
            health["status"] = "degraded"
        
        return health
    
    @app.get("/metrics")
    async def get_metrics():
        """
        Get system metrics.
        
        Returns performance and usage metrics.
        """
        metrics = {}
        
        # Get ChromaDB stats
        if vector_store:
            db_stats = vector_store.get_stats()
            metrics["database"] = db_stats
        
        # Get queue stats
        if queue_service:
            queue_stats = await queue_service.get_queue_stats()
            metrics["queue"] = queue_stats
        
        # Get worker stats
        if worker_pool:
            worker_health = await worker_pool.get_health()
            metrics["workers"] = {
                "total": worker_health["total_workers"],
                "stats": [w["stats"] for w in worker_health["workers"]]
            }
        
        return metrics
    
    @app.post("/admin/cleanup")
    async def cleanup_old_jobs():
        """
        Admin endpoint to clean up old completed jobs.
        """
        if not queue_service:
            raise HTTPException(status_code=503, detail="Queue service not initialized")
        
        removed_count = await queue_service.cleanup_completed_jobs(older_than_hours=24)
        
        return {
            "message": f"Cleaned up {removed_count} completed jobs",
            "removed_count": removed_count
        }
    
    logger.info("Application created successfully")
    return app


def _extract_filters(query: str) -> Dict[str, Any]:
    """
    Extract metadata filters from query.
    
    Simple implementation - can be enhanced with NLP.
    """
    filters = {}
    
    # Extract date filters
    import re
    from datetime import datetime, timedelta
    
    # Today/tonight
    if any(word in query.lower() for word in ["today", "tonight"]):
        filters["date"] = datetime.now().strftime("%Y-%m-%d")
    
    # Tomorrow
    elif "tomorrow" in query.lower():
        filters["date"] = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d")
    
    # This weekend
    elif "weekend" in query.lower():
        # Get next Friday to Sunday
        today = datetime.now()
        days_ahead = 4 - today.weekday()  # Friday
        if days_ahead <= 0:
            days_ahead += 7
        friday = today + timedelta(days=days_ahead)
        sunday = friday + timedelta(days=2)
        
        filters["date"] = {
            "$gte": friday.strftime("%Y-%m-%d"),
            "$lte": sunday.strftime("%Y-%m-%d")
        }
    
    # Extract venue if mentioned
    # Simple pattern matching - can be improved
    venue_pattern = r"(?:at|in|venue:)\s+([A-Z][a-zA-Z\s]+)"
    venue_match = re.search(venue_pattern, query)
    if venue_match:
        filters["venue"] = venue_match.group(1).strip()
    
    return filters


# Import datetime for health check
from datetime import datetime
from typing import Optional

# Create app instance
app = create_app()
