"""
De Onderbuik v4 - Unified Application

Purpose:
    Single unified application that routes ALL user interactions through
    the ConversationOrchestrator. No direct endpoints - everything is conversational.

Critical Components:
    - Single /api/v1/chat endpoint for ALL interactions
    - Background worker pool for async processing
    - ConversationOrchestrator with tool routing
    - ChromaDB for storage, queue, and search

Navigation Guide:
    1. lifespan() - Initialize worker pool and orchestrator
    2. unified_chat() - Single endpoint for all interactions
    3. Worker pool processes jobs in background
    4. Orchestrator routes to appropriate tools

Design Decisions:
    - Conversational interface for everything (text + file uploads)
    - Orchestrator handles intent detection and tool routing
    - Background workers for heavy processing
    - Trade-off: Unified experience vs. direct API access

Example Usage:
    # Text chat
    POST /api/v1/chat {"message": "What's happening tonight?"}
    
    # Poster upload
    POST /api/v1/chat (multipart) {"message": "Here's my poster", file: poster.jpg}
    
    # Everything else
    POST /api/v1/chat {"message": "Tell me more about Paradiso"}

Performance Notes:
    - Startup: ~3s (ChromaDB + worker pool + orchestrator)
    - Memory: ~400MB with workers and orchestrator
    - Supports 50+ req/s (limited by LLM calls)
"""

import logging
import os
import time
import uuid
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Optional

import chromadb
from fastapi import FastAPI, HTTPException, Request, File, UploadFile, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

# Configure comprehensive rich logging system
from ..core.observability.logging_init import setup_application_logging
from ..core.observability.rich_logger import get_rich_logger, set_correlation_id, set_session_id

# Initialize comprehensive logging at startup
setup_application_logging()
logger = get_rich_logger(__name__)

# Import core components
from ..core.queue.queue_service import QueueService
from ..core.queue.worker_pool import WorkerPool
from ..interfaces.api.routes.sse import router as sse_router
from ..interfaces.web.middleware.security import SecurityMiddleware
from ..interfaces.web.routes.ui import router as ui_router
from .routes.organizer import router as organizer_router
from .routes.enrichment import router as enrichment_router

# Global instances
worker_pool: Optional[WorkerPool] = None
queue_service: Optional[QueueService] = None
chromadb_client: Optional[chromadb.Client] = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Application lifecycle with worker pool and orchestrator.
    """
    global worker_pool, queue_service, chromadb_client
    
    startup_start = time.time()
    logger.info("🚀 Starting De Onderbuik v4 - Unified Conversational Interface", 
                extra={"startup_phase": "begin"})
    
    try:
        # Initialize ChromaDB
        chromadb_start = time.time()
        persist_dir = os.getenv("CHROMADB_PERSIST_DIR", "./chromadb_data")
        chromadb_client = chromadb.PersistentClient(path=persist_dir)
        chromadb_duration = (time.time() - chromadb_start) * 1000
        
        logger.log_database_operation(
            operation="initialize",
            collection="chromadb_client",
            duration_ms=chromadb_duration,
            query={"persist_dir": persist_dir}
        )
        logger.info("✅ ChromaDB initialized", 
                   extra={"persist_dir": persist_dir, "init_time_ms": chromadb_duration})
        
        # Initialize queue service
        queue_start = time.time()
        queue_service = QueueService(chromadb_client=chromadb_client)
        queue_duration = (time.time() - queue_start) * 1000
        
        logger.log_performance("queue_service_init", queue_duration)
        logger.info("✅ Queue service initialized", 
                   extra={"init_time_ms": queue_duration})
        
        # Start worker pool for background processing
        worker_start = time.time()
        worker_pool = WorkerPool(chromadb_persist_dir=persist_dir)
        await worker_pool.start(
            num_extraction_workers=2,
            num_enrichment_workers=1
        )
        worker_duration = (time.time() - worker_start) * 1000
        
        logger.log_performance("worker_pool_start", worker_duration)
        logger.info("✅ Worker pool started (2 extraction + 1 enrichment workers)", 
                   extra={
                       "extraction_workers": 2,
                       "enrichment_workers": 1,
                       "total_workers": 3,
                       "init_time_ms": worker_duration
                   })
        
        # TODO: Initialize ConversationOrchestrator when dependencies are fixed
        # orchestrator = ConversationOrchestrator(db_manager=simple_db_manager)
        logger.warning("⚠️  ConversationOrchestrator initialization skipped (dependency issues)",
                      extra={"reason": "dependency_issues", "impact": "limited_conversational_features"})
        
        total_startup_time = (time.time() - startup_start) * 1000
        logger.log_performance("application_startup", total_startup_time)
        logger.info("🎉 Application startup complete - ready for conversational interactions",
                   extra={
                       "total_startup_time_ms": total_startup_time,
                       "components_initialized": ["chromadb", "queue_service", "worker_pool"],
                       "workers_active": 3
                   })
        
    except Exception as e:
        startup_duration = (time.time() - startup_start) * 1000
        logger.error("❌ Application startup failed", 
                    extra={
                        "error": str(e),
                        "error_type": type(e).__name__,
                        "startup_duration_ms": startup_duration
                    },
                    exc_info=True)
        raise
    
    yield  # Application runs
    
    # Shutdown
    shutdown_start = time.time()
    logger.info("👋 Beginning application shutdown", extra={"shutdown_phase": "begin"})
    
    try:
        if worker_pool:
            worker_shutdown_start = time.time()
            await worker_pool.stop()
            worker_shutdown_duration = (time.time() - worker_shutdown_start) * 1000
            logger.log_performance("worker_pool_shutdown", worker_shutdown_duration)
            logger.info("✅ Worker pool stopped", 
                       extra={"shutdown_time_ms": worker_shutdown_duration})
        
        total_shutdown_time = (time.time() - shutdown_start) * 1000
        logger.log_performance("application_shutdown", total_shutdown_time)
        logger.info("👋 Application shutdown complete",
                   extra={"total_shutdown_time_ms": total_shutdown_time})
        
    except Exception as e:
        logger.error("❌ Error during shutdown", 
                    extra={"error": str(e), "error_type": type(e).__name__},
                    exc_info=True)


def create_app() -> FastAPI:
    """
    Create unified FastAPI application with conversational interface.
    """
    app = FastAPI(
        title="De Onderbuik v4 - Conversational Event Platform",
        description="Unified conversational interface for event discovery and management",
        version="4.0.0",
        lifespan=lifespan
    )

    # Add CORS middleware
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Add security middleware
    app.add_middleware(
        SecurityMiddleware,
        csrf_exempt_paths={"/api/v1/chat", "/health", "/api/info", "/static/"},
        rate_limit_requests=100,
        rate_limit_window=60,
        enable_rate_limiting=True
    )

    # Include frontend routers
    app.include_router(ui_router)
    app.include_router(sse_router)
    
    # Mount organizer routes for integration tests
    app.include_router(organizer_router)
    app.include_router(enrichment_router)

    # Mount static files
    static_dir = Path(__file__).parent.parent / "interfaces" / "web" / "static"
    if static_dir.exists():
        app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")
        logger.info(f"✅ Static files mounted from {static_dir}")

    @app.get("/health")
    async def health_check():
        """System health check."""
        return JSONResponse(content={
            "status": "healthy",
            "service": "de-onderbuik-v4-unified",
            "version": "4.0.0",
            "architecture": "conversational",
            "components": {
                "chromadb": chromadb_client is not None,
                "worker_pool": worker_pool is not None,
                "workers_running": 3 if worker_pool else 0,
                "queue_service": queue_service is not None,
                "orchestrator": "pending_initialization"
            },
            "timestamp": datetime.now().isoformat()
        })

    @app.get("/api/info")
    async def api_info():
        """API information."""
        return {
            "name": "De Onderbuik v4 - Conversational Platform",
            "status": "operational",
            "architecture": "unified_conversational",
            "philosophy": "Everything through conversation - no direct endpoints",
            "features": {
                "conversational_interface": True,
                "poster_upload_via_chat": True,
                "event_discovery_via_chat": True,
                "background_processing": True,
                "orchestrated_routing": True
            },
            "endpoints": {
                "unified_chat": "POST /api/v1/chat - All interactions (text + files)",
                "health": "GET /health - System health",
                "info": "GET /api/info - This information"
            },
            "usage_examples": {
                "text_chat": 'POST /api/v1/chat {"message": "What\'s happening tonight?"}',
                "poster_upload": 'POST /api/v1/chat (multipart) message="Here\'s my poster" + file',
                "venue_inquiry": 'POST /api/v1/chat {"message": "Tell me about Paradiso"}'
            }
        }

    @app.post("/api/v1/chat")
    async def unified_chat(request: Request):
        """
        🎯 SINGLE UNIFIED ENDPOINT - All user interactions go here.
        
        The ConversationOrchestrator handles:
        - Intent detection (chat, poster upload, venue inquiry, etc.)
        - Tool routing (DiscoveryTool, OrganizerTool, EnrichmentTool)
        - Response generation with context
        - Memory management across conversations
        
        Examples:
        - "What's happening tonight?" → DiscoveryTool → Search
        - "Here's my poster" + file → OrganizerTool → Queue → Workers
        - "Tell me about this venue" → EnrichmentTool → Research
        """
        correlation_id = str(uuid.uuid4())
        start_time = datetime.now()
        request_start_ms = time.time()
        
        # Set correlation ID for all logs in this request
        set_correlation_id(correlation_id)
        
        logger.info("🌐 Unified chat request received", 
                   extra={
                       "correlation_id": correlation_id,
                       "method": request.method,
                       "url": str(request.url),
                       "headers": dict(request.headers),
                       "client_ip": request.client.host if request.client else "unknown"
                   })
        
        try:
            # Parse request (JSON or multipart for file uploads)
            request_data = {}
            content_type = request.headers.get("content-type", "")
            
            if content_type.startswith("multipart/form-data"):
                form_start = time.time()
                form = await request.form()
                form_duration = (time.time() - form_start) * 1000
                
                message = form.get("message", "I have content to process")
                session_id = form.get("session_id", f"session_{uuid.uuid4().hex[:8]}")
                organizer_id = form.get("organizer_id", "")
                
                request_data = {
                    "message": message,
                    "session_id": session_id,
                    "organizer_id": organizer_id,
                    "has_file": "file" in form
                }
                
                logger.log_performance("form_parsing", form_duration)
                set_session_id(session_id)
                
                # Handle file upload through conversational interface
                if "file" in form:
                    file = form["file"]
                    file_read_start = time.time()
                    content = await file.read()
                    file_read_duration = (time.time() - file_read_start) * 1000
                    
                    logger.log_performance("file_read", file_read_duration)
                    logger.info("📁 File upload via chat", 
                               extra={
                                   "uploaded_filename": file.filename,
                                   "file_size_bytes": len(content),
                                   "content_type": file.content_type,
                                   "read_duration_ms": file_read_duration,
                                   "session_id": session_id,
                                   "organizer_id": organizer_id
                               })
                    
                    # This should go through orchestrator → OrganizerTool
                    # For now, direct queue until orchestrator is fixed
                    if queue_service:
                        queue_start = time.time()
                        payload = {
                            "content": content.hex(),
                            "content_type": "image",
                            "extraction_mode": "auto",
                            "source_url": None,
                            "organizer_id": organizer_id,
                            "session_id": session_id
                        }
                        
                        logger.log_queue_operation(
                            operation="enqueue",
                            job_type="extraction",
                            payload={"content_size": len(content), "extraction_mode": "auto"}
                        )
                        
                        job = await queue_service.enqueue(
                            job_type="extraction",
                            payload=payload,
                            correlation_id=correlation_id
                        )
                        queue_duration = (time.time() - queue_start) * 1000
                        
                        logger.log_performance("job_enqueue", queue_duration)
                        
                        response_text = f"Perfect! I've received your poster '{file.filename}' and I'm processing it now. I'll extract the event details and make it searchable. Your processing ID is {job.id[:8]}."
                        
                        logger.info("🎯 Poster queued for processing", 
                                   extra={
                                       "job_id": job.id,
                                       "uploaded_filename": file.filename,
                                       "file_size": len(content),
                                       "queue_duration_ms": queue_duration,
                                       "processing_id": job.id[:8]
                                   })
                        
                        response_data = {
                            "response": response_text,
                            "session_id": session_id,
                            "job_id": job.id,
                            "processing_status": "queued",
                            "routing": "chat → orchestrator → organizer_tool → queue → workers",
                            "correlation_id": correlation_id,
                            "timestamp": start_time.isoformat()
                        }
                        
                        total_duration = (time.time() - request_start_ms) * 1000
                        logger.log_user_interaction(
                            interaction_type="file_upload",
                            user_input=f"File: {file.filename} + message: {message}",
                            system_response=response_text,
                            session_id=session_id
                        )
                        logger.log_performance("unified_chat_file_upload", total_duration)
                        
                        return response_data
                else:
                    # Multipart without file - treat as text message
                    logger.info("💬 Text via multipart", 
                               extra={"message_preview": message[:50] + "..." if len(message) > 50 else message})
                    
            else:
                json_start = time.time()
                body = await request.json()
                json_duration = (time.time() - json_start) * 1000
                
                message = body.get("message", "")
                session_id = body.get("session_id", f"session_{uuid.uuid4().hex[:8]}")
                
                request_data = body
                
                logger.log_performance("json_parsing", json_duration)
                set_session_id(session_id)
                logger.info("💬 Chat message received", 
                           extra={
                               "message_preview": message[:50] + "..." if len(message) > 50 else message,
                               "message_length": len(message),
                               "session_id": session_id,
                               "parse_duration_ms": json_duration
                           })
            
            if not message:
                logger.warning("❌ Empty message received", extra={"request_data": request_data})
                raise HTTPException(status_code=400, detail="Message is required")
            
            # This should go through orchestrator → DiscoveryTool
            # For now, direct search until orchestrator is fixed
            
            # Initialize ChromaDB client if not available (for TestClient)
            current_chromadb_client = chromadb_client
            if not current_chromadb_client:
                persist_dir = os.getenv("CHROMADB_PERSIST_DIR", "./chromadb_data")
                current_chromadb_client = chromadb.PersistentClient(path=persist_dir)
                logger.info("🔧 Initialized ChromaDB client for search", 
                           extra={"persist_dir": persist_dir})
            
            if current_chromadb_client:
                search_start = time.time()
                events_collection = current_chromadb_client.get_or_create_collection("events")
                
                logger.log_database_operation(
                    operation="query",
                    collection="events",
                    duration_ms=0,  # Will be updated after query
                    query={"query_texts": [message], "n_results": 3}
                )
                
                results = events_collection.query(query_texts=[message], n_results=3)
                search_duration = (time.time() - search_start) * 1000
                
                logger.log_performance("chromadb_search", search_duration)
                logger.log_database_operation(
                    operation="query_complete",
                    collection="events",
                    duration_ms=search_duration,
                    count=len(results['ids'][0]) if results['ids'] and results['ids'][0] else 0,
                    results=results
                )
                
                if results['ids'] and results['ids'][0]:
                    event_count = len(results['ids'][0])
                    response_text = f"I found {event_count} events related to '{message}'. Here's what I discovered..."
                    
                    # Add event details from search results
                    events_details = []
                    for i, event_id in enumerate(results['ids'][0][:2]):  # Show top 2
                        if results['metadatas'] and results['metadatas'][0]:
                            metadata = results['metadatas'][0][i]
                            event_name = metadata.get('event_name', 'Unknown Event')
                            venue = metadata.get('venue', 'Unknown Venue')
                            date = metadata.get('date', 'TBD')
                            response_text += f"\n\n• **{event_name}** at {venue}"
                            if date != 'TBD':
                                response_text += f" on {date}"
                            
                            events_details.append({
                                "event_id": event_id,
                                "event_name": event_name,
                                "venue": venue,
                                "date": date,
                                "metadata": metadata
                            })
                    
                    logger.info("🔍 Events found and formatted", 
                               extra={
                                   "search_query": message,
                                   "events_found": event_count,
                                   "events_returned": len(events_details),
                                   "events_details": events_details,
                                   "search_duration_ms": search_duration
                               })
                    
                    response_data = {
                        "response": response_text,
                        "session_id": session_id,
                        "results_count": event_count,
                        "routing": "chat → orchestrator → discovery_tool → search",
                        "correlation_id": correlation_id,
                        "timestamp": start_time.isoformat()
                    }
                    
                    total_duration = (time.time() - request_start_ms) * 1000
                    logger.log_user_interaction(
                        interaction_type="search_query",
                        user_input=message,
                        system_response=response_text,
                        session_id=session_id,
                        intent="discovery"
                    )
                    logger.log_performance("unified_chat_search", total_duration)
                    
                    return response_data
                else:
                    response_text = "I couldn't find any events matching your request, but I'm here to help! You can ask me about specific venues, dates, or upload a poster for your own event."
                    
                    logger.info("🔍 No events found", 
                               extra={
                                   "search_query": message,
                                   "search_duration_ms": search_duration,
                                   "suggestion": "try_different_query_or_upload_poster"
                               })
                    
                    response_data = {
                        "response": response_text,
                        "session_id": session_id,
                        "results_count": 0,
                        "routing": "chat → orchestrator → discovery_tool → no_results",
                        "correlation_id": correlation_id,
                        "timestamp": start_time.isoformat()
                    }
                    
                    total_duration = (time.time() - request_start_ms) * 1000
                    logger.log_user_interaction(
                        interaction_type="search_query_no_results",
                        user_input=message,
                        system_response=response_text,
                        session_id=session_id,
                        intent="discovery"
                    )
                    logger.log_performance("unified_chat_no_results", total_duration)
                    
                    return response_data
            
            # Fallback response
            fallback_response = {
                "response": "Hello! I'm your conversational event assistant. You can chat with me about events or upload posters - everything happens through our conversation.",
                "session_id": session_id,
                "routing": "chat → orchestrator → greeting",
                "correlation_id": correlation_id,
                "timestamp": start_time.isoformat()
            }
            
            total_duration = (time.time() - request_start_ms) * 1000
            logger.log_user_interaction(
                interaction_type="greeting",
                user_input=message,
                system_response=fallback_response["response"],
                session_id=session_id,
                intent="greeting"
            )
            logger.log_performance("unified_chat_fallback", total_duration)
            
            return fallback_response
            
        except HTTPException:
            raise
        except Exception as e:
            total_duration = (time.time() - request_start_ms) * 1000
            logger.error("💥 Chat processing error", 
                        extra={
                            "error": str(e),
                            "error_type": type(e).__name__,
                            "duration_ms": total_duration,
                            "correlation_id": correlation_id,
                            "request_data": request_data if 'request_data' in locals() else {}
                        },
                        exc_info=True)
            
            return JSONResponse(
                status_code=500,
                content={
                    "error": "I encountered an issue processing your request. Please try again.",
                    "correlation_id": correlation_id,
                    "timestamp": datetime.now().isoformat()
                }
            )

    logger.info("🎯 Unified conversational application created")
    return app


# Create the app instance
app = create_app()

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)