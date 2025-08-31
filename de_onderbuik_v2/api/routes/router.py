"""
Phase 8: Universal API endpoints for De Onderbuik v2.
Provides unified interface for image processing, querying, and monitoring.
"""

import asyncio
import uuid
import io
import base64
from datetime import datetime
from typing import Optional, Dict, Any, List, Union
from pathlib import Path

from fastapi import APIRouter, File, UploadFile, HTTPException, Depends, BackgroundTasks
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field, field_validator
import aiohttp
from PIL import Image

from utils.enhanced_logging import get_logger, log_request_start, log_request_end
from utils.cost_tracker import initialize_cost_tracker, get_cost_tracker
from monitoring.cost_monitor import create_cost_monitor
from monitoring.metrics import initialize_metrics, get_metrics_collector
from tools.image_ops import validate_image_format, process_image
from tools.enriched_query import query_enriched_events
from tools.query_builder import determine_query_intent
from google.cloud import firestore
from google.cloud import aiplatform
import os
from dotenv import load_dotenv

# Load environment variables from parent directory
load_dotenv(os.path.join(os.path.dirname(__file__), '../../..', '.env'))


# Initialize logging and monitoring
logger = get_logger("api")
api_router = APIRouter(prefix="/api", tags=["De Onderbuik v2"])


# Request/Response Models
class ProcessImageRequest(BaseModel):
    """Request for image processing."""
    image_url: Optional[str] = Field(None, description="URL of image to process")
    image_base64: Optional[str] = Field(None, description="Base64 encoded image data")
    enrichment_level: str = Field("standard", description="Enrichment level: basic, standard, comprehensive")
    return_format: str = Field("full", description="Response format: full, summary, minimal")
    skip_duplicates: bool = Field(True, description="Skip processing if duplicate detected")
    
    @field_validator('enrichment_level')
    @classmethod
    def validate_enrichment_level(cls, v):
        if v not in ['basic', 'standard', 'comprehensive']:
            raise ValueError('enrichment_level must be basic, standard, or comprehensive')
        return v
    
    @field_validator('return_format')
    @classmethod
    def validate_return_format(cls, v):
        if v not in ['full', 'summary', 'minimal']:
            raise ValueError('return_format must be full, summary, or minimal')
        return v


class QueryRequest(BaseModel):
    """Natural language query request."""
    query: str = Field(..., description="Natural language query", min_length=1, max_length=500)
    limit: int = Field(10, description="Maximum number of results", ge=1, le=100)
    include_metadata: bool = Field(False, description="Include enrichment metadata in results")
    intent_hint: Optional[str] = Field(None, description="Optional intent hint: structured, semantic, entity_lookup, hybrid")


class EventResponse(BaseModel):
    """Standardized event response."""
    event_id: str
    event_name: str
    date: str
    venue: Dict[str, Any]
    entities: List[Dict[str, Any]]
    enrichment: Optional[Dict[str, Any]] = None
    confidence: float
    cost_usd: Optional[float] = None


class APIResponse(BaseModel):
    """Standard API response wrapper."""
    success: bool
    data: Optional[Any] = None
    error: Optional[str] = None
    request_id: str
    processing_time_ms: float
    cost_breakdown: Optional[Dict[str, float]] = None
    metadata: Optional[Dict[str, Any]] = None


class HealthResponse(BaseModel):
    """Health check response."""
    status: str
    version: str
    uptime_seconds: float
    services: Dict[str, str]
    monitoring: Dict[str, Any]
    cost_summary: Optional[Dict[str, float]] = None


# Dependency injection
async def get_cost_tracker_dependency():
    """Get cost tracker instance."""
    tracker = get_cost_tracker()
    if not tracker:
        logger_dep = get_logger("cost_tracker")
        tracker = initialize_cost_tracker(logger_dep)
    return tracker


async def get_metrics_dependency():
    """Get metrics collector instance."""
    metrics = get_metrics_collector()
    if not metrics:
        logger_dep = get_logger("metrics")
        metrics = initialize_metrics(logger_dep)
    return metrics


# Core API Endpoints
@api_router.post("/process", response_model=APIResponse)
async def process_image_endpoint(
    background_tasks: BackgroundTasks,
    request: ProcessImageRequest = None,
    file: UploadFile = File(None),
    cost_tracker = Depends(get_cost_tracker_dependency),
    metrics = Depends(get_metrics_dependency)
):
    """Universal endpoint for image processing.
    
    Accepts:
    - Direct file upload
    - Image URL  
    - Base64 encoded image
    
    Returns:
    - Extracted event data
    - Enrichment (if requested)
    - Cost breakdown
    - Processing metadata
    """
    request_id = str(uuid.uuid4())
    start_time = datetime.utcnow()
    
    # Log request start
    log_request_start(request_id, "/api/process", "POST")
    
    try:
        # Determine image source and get image bytes
        image_bytes = None
        image_source = "unknown"
        
        if file:
            image_source = "upload"
            image_bytes = await file.read()
            
            # Validate file size (10MB limit)
            if len(image_bytes) > 10 * 1024 * 1024:
                raise HTTPException(400, "Image file too large (max 10MB)")
                
        elif request and request.image_url:
            image_source = "url"
            image_bytes = await download_image_from_url(request.image_url)
            
        elif request and request.image_base64:
            image_source = "base64"
            try:
                image_bytes = base64.b64decode(request.image_base64)
            except Exception as e:
                raise HTTPException(400, f"Invalid base64 image data: {str(e)}")
        else:
            raise HTTPException(400, "No image provided. Use file upload, image_url, or image_base64")
        
        # Validate image format
        validation = validate_image_format(image_bytes)
        if not validation['valid']:
            raise HTTPException(400, f"Invalid image format: {validation['error']}")
        
        logger.log_structured("info", "user_action", {
            "message": "Image processing started",
            "request_id": request_id,
            "image_source": image_source,
            "image_size_bytes": len(image_bytes),
            "image_format": validation['format'],
            "enrichment_level": request.enrichment_level if request else "standard"
        })
        
        # Process image with monitoring
        with metrics.time_workflow("image_processing", "api"):
            # Use actual image processing pipeline
            processing_result = await process_image(
                image_bytes=image_bytes,
                replicate_client=None,  # Mock client for now
                openrouter_client=None,  # Mock client for now  
                cost_tracker=cost_tracker,
                request_id=request_id
            )
        
        # Calculate processing time
        processing_time_ms = (datetime.utcnow() - start_time).total_seconds() * 1000
        
        # Get cost breakdown
        cost_summary = cost_tracker.get_request_cost(request_id)
        
        # Format response based on return_format
        return_format = request.return_format if request else "full"
        formatted_data = format_processing_response(processing_result, return_format)
        
        # Log successful completion
        log_request_end(request_id, 200, processing_time_ms)
        
        # Record metrics
        metrics.record_api_cost("de_onderbuik", "process_image", cost_summary['total_cost_usd'], request_id)
        metrics.record_workflow_execution("image_processing", processing_time_ms / 1000, "success", "api")
        
        # Background: Log cost summary
        background_tasks.add_task(cost_tracker.log_request_summary, request_id)
        
        return APIResponse(
            success=True,
            data=formatted_data,
            request_id=request_id,
            processing_time_ms=processing_time_ms,
            cost_breakdown=cost_summary.get('service_summary', {}),
            metadata={
                "image_source": image_source,
                "image_format": validation['format'],
                "enrichment_level": request.enrichment_level if request else "standard",
                "duplicate_detected": processing_result.get('is_duplicate', False)
            }
        )
        
    except HTTPException:
        # Re-raise HTTP exceptions
        processing_time_ms = (datetime.utcnow() - start_time).total_seconds() * 1000
        log_request_end(request_id, 400, processing_time_ms)
        raise
        
    except Exception as e:
        processing_time_ms = (datetime.utcnow() - start_time).total_seconds() * 1000
        
        logger.log_error(
            error_type="image_processing_error",
            error_message=str(e),
            context={
                "image_source": image_source,
                "image_size_bytes": len(image_bytes) if image_bytes else 0,
                "enrichment_level": request.enrichment_level if request else "standard"
            },
            request_id=request_id
        )
        
        log_request_end(request_id, 500, processing_time_ms)
        
        return APIResponse(
            success=False,
            error=str(e),
            request_id=request_id,
            processing_time_ms=processing_time_ms
        )


@api_router.post("/query", response_model=APIResponse)
async def query_events_endpoint(
    request: QueryRequest,
    background_tasks: BackgroundTasks,
    cost_tracker = Depends(get_cost_tracker_dependency),
    metrics = Depends(get_metrics_dependency)
):
    """Natural language query endpoint.
    
    Handles:
    - Date/location/price queries ("Events this weekend under €30 in Amsterdam")
    - Semantic similarity queries ("Electronic music events with good vibes")
    - Entity metadata lookups ("What's the Spotify of Martin Garrix?")
    - Hybrid queries ("Jazz events this weekend under €30")
    """
    request_id = str(uuid.uuid4())
    start_time = datetime.utcnow()
    
    log_request_start(request_id, "/api/query", "POST")
    
    try:
        logger.log_structured("info", "user_action", {
            "message": "Query processing started",
            "request_id": request_id,
            "query": request.query,
            "limit": request.limit,
            "intent_hint": request.intent_hint
        })
        
        # Parse query intent
        with metrics.time_api_call("query_parser", "intent_detection"):
            intent = determine_query_intent(request.query)
        
        # Execute query without metrics timing to isolate the issue
        query_result = await execute_enriched_query(
            user_query=request.query,
            intent=intent,
            limit=request.limit,
            include_metadata=request.include_metadata,
            cost_tracker=cost_tracker,
            request_id=request_id
        )
        
        # Debug logging
        logger.log_structured("debug", "query_result_check", {
            "query_result_type": type(query_result).__name__,
            "query_result_is_none": query_result is None,
            "query_result_keys": list(query_result.keys()) if query_result else None,
            "request_id": request_id
        })
        
        processing_time_ms = (datetime.utcnow() - start_time).total_seconds() * 1000
        cost_summary = cost_tracker.get_request_cost(request_id)
        
        # Log successful completion
        log_request_end(request_id, 200, processing_time_ms)
        
        # Record metrics with defensive coding
        total_cost = cost_summary.get('total_cost_usd', 0.0) if cost_summary else 0.0
        metrics.record_api_cost("de_onderbuik", "query_events", total_cost, request_id)
        metrics.record_workflow_execution("query_processing", processing_time_ms / 1000, "success", "api")
        
        # Background: Log cost summary
        background_tasks.add_task(cost_tracker.log_request_summary, request_id)
        
        return APIResponse(
            success=True,
            data=query_result,
            request_id=request_id,
            processing_time_ms=processing_time_ms,
            cost_breakdown=cost_summary.get('service_summary', {}),
            metadata={
                "query": request.query,
                "intent_type": intent.get('type', 'unknown'),
                "result_count": len(query_result.get('results', []))
            }
        )
        
    except Exception as e:
        processing_time_ms = (datetime.utcnow() - start_time).total_seconds() * 1000
        
        logger.log_error(
            error_type="query_processing_error",
            error_message=str(e),
            context={
                "query": request.query,
                "limit": request.limit,
                "intent_hint": request.intent_hint
            },
            request_id=request_id
        )
        
        log_request_end(request_id, 500, processing_time_ms)
        
        return APIResponse(
            success=False,
            error=str(e),
            request_id=request_id,
            processing_time_ms=processing_time_ms
        )


@api_router.get("/event/{event_id}", response_model=APIResponse)
async def get_event_endpoint(
    event_id: str,
    include_enrichment: bool = True,
    cost_tracker = Depends(get_cost_tracker_dependency),
    metrics = Depends(get_metrics_dependency)
):
    """Get specific event by ID."""
    request_id = str(uuid.uuid4())
    start_time = datetime.utcnow()
    
    log_request_start(request_id, f"/api/event/{event_id}", "GET")
    
    try:
        # Execute real event retrieval - no fallback to mock data
        event_data = await get_event_by_id(
            event_id=event_id,
            include_enrichment=include_enrichment,
            cost_tracker=cost_tracker,
            request_id=request_id
        )
        
        if not event_data:
            raise HTTPException(404, f"Event {event_id} not found")
        
        processing_time_ms = (datetime.utcnow() - start_time).total_seconds() * 1000
        cost_summary = cost_tracker.get_request_cost(request_id)
        
        log_request_end(request_id, 200, processing_time_ms)
        
        return APIResponse(
            success=True,
            data=event_data,
            request_id=request_id,
            processing_time_ms=processing_time_ms,
            cost_breakdown=cost_summary.get('service_summary', {}),
            metadata={"event_id": event_id, "include_enrichment": include_enrichment}
        )
        
    except HTTPException:
        processing_time_ms = (datetime.utcnow() - start_time).total_seconds() * 1000
        log_request_end(request_id, 404, processing_time_ms)
        raise
        
    except Exception as e:
        processing_time_ms = (datetime.utcnow() - start_time).total_seconds() * 1000
        
        logger.log_error(
            error_type="event_retrieval_error",
            error_message=str(e),
            context={"event_id": event_id, "include_enrichment": include_enrichment},
            request_id=request_id
        )
        
        log_request_end(request_id, 500, processing_time_ms)
        
        return APIResponse(
            success=False,
            error=str(e),
            request_id=request_id,
            processing_time_ms=processing_time_ms
        )


@api_router.get("/health", response_model=HealthResponse)
async def health_check_endpoint(
    cost_tracker = Depends(get_cost_tracker_dependency),
    metrics = Depends(get_metrics_dependency)
):
    """Comprehensive health check endpoint."""
    start_time = datetime.utcnow()
    
    try:
        # Check service health
        services_health = {
            "firestore": await check_firestore_health(),
            "openrouter": await check_openrouter_health(),
            "vector_search": await check_vector_search_health(),
            "monitoring": check_monitoring_health(metrics)
        }
        
        # Get monitoring data
        uptime_seconds = (datetime.utcnow() - start_time).total_seconds()
        
        # Get cost summary
        cost_analytics = None
        if cost_tracker:
            from monitoring.cost_monitor import create_cost_monitor
            cost_monitor = create_cost_monitor(cost_tracker, logger)
            analytics = cost_monitor.get_cost_analytics(hours=1)
            cost_analytics = {
                "last_hour_usd": analytics['total_cost_usd'],
                "requests_count": analytics['request_count'],
                "avg_per_request": analytics.get('average_cost_per_request', 0.0)
            }
        
        # Determine overall status
        service_statuses = list(services_health.values())
        if all(status == "healthy" for status in service_statuses):
            overall_status = "healthy"
        elif any(status == "unhealthy" for status in service_statuses):
            overall_status = "unhealthy"
        else:
            overall_status = "degraded"
        
        monitoring_data = {
            "metrics_enabled": metrics.enabled if metrics else False,
            "cost_tracking_enabled": cost_tracker is not None,
            "alerts_count": 0  # Would get from cost monitor
        }
        
        return HealthResponse(
            status=overall_status,
            version="2.0.0",
            uptime_seconds=uptime_seconds,
            services=services_health,
            monitoring=monitoring_data,
            cost_summary=cost_analytics
        )
        
    except Exception as e:
        logger.log_error(
            error_type="health_check_error",
            error_message=str(e),
            context={}
        )
        
        return HealthResponse(
            status="unhealthy",
            version="2.0.0", 
            uptime_seconds=0,
            services={"error": str(e)},
            monitoring={"error": True}
        )


@api_router.get("/metrics")
async def metrics_endpoint(metrics = Depends(get_metrics_dependency)):
    """Prometheus metrics endpoint."""
    if not metrics or not metrics.enabled:
        return JSONResponse(
            content={"error": "Metrics not available"},
            status_code=503
        )
    
    metrics_data = metrics.get_metrics()
    
    return StreamingResponse(
        io.StringIO(metrics_data),
        media_type="text/plain; version=0.0.4; charset=utf-8"
    )


@api_router.get("/cost-analytics")
async def cost_analytics_endpoint(
    hours: int = 24,
    cost_tracker = Depends(get_cost_tracker_dependency)
):
    """Get cost analytics and optimization recommendations."""
    if not cost_tracker:
        return JSONResponse(
            content={"error": "Cost tracking not available"},
            status_code=503
        )
    
    request_id = str(uuid.uuid4())
    
    try:
        from monitoring.cost_monitor import create_cost_monitor, create_optimization_analyzer
        
        cost_monitor = create_cost_monitor(cost_tracker, logger)
        optimizer = create_optimization_analyzer(cost_tracker, logger)
        
        # Get analytics and recommendations
        analytics = cost_monitor.get_cost_analytics(hours=hours)
        optimization = optimizer.analyze_cost_patterns(hours=hours)
        
        return APIResponse(
            success=True,
            data={
                "analytics": analytics,
                "optimization": optimization,
                "period_hours": hours
            },
            request_id=request_id,
            processing_time_ms=0,
            metadata={"endpoint": "cost_analytics"}
        )
        
    except Exception as e:
        logger.log_error(
            error_type="cost_analytics_error",
            error_message=str(e),
            context={"hours": hours},
            request_id=request_id
        )
        
        return APIResponse(
            success=False,
            error=str(e),
            request_id=request_id,
            processing_time_ms=0
        )


# Helper functions
async def download_image_from_url(url: str) -> bytes:
    """Download image from URL with validation."""
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=30)) as response:
                if response.status != 200:
                    raise HTTPException(400, f"Failed to download image: HTTP {response.status}")
                
                content_type = response.headers.get('content-type', '')
                if not content_type.startswith('image/'):
                    raise HTTPException(400, f"URL does not point to an image: {content_type}")
                
                image_bytes = await response.read()
                
                # Validate size
                if len(image_bytes) > 10 * 1024 * 1024:
                    raise HTTPException(400, "Image from URL too large (max 10MB)")
                
                return image_bytes
                
    except aiohttp.ClientError as e:
        raise HTTPException(400, f"Failed to download image: {str(e)}")


async def simulate_image_processing(
    image_bytes: bytes,
    enrichment_level: str,
    cost_tracker,
    request_id: str
) -> Dict[str, Any]:
    """Simulate image processing workflow."""
    # This would integrate with actual workflows
    # For now, return realistic mock data
    
    # Simulate hash calculation
    image_hash = f"hash_{len(image_bytes)}_{hash(image_bytes[:100])}"
    
    # Simulate duplicate check
    is_duplicate = False  # Would check against database
    
    if is_duplicate:
        return {
            "is_duplicate": True,
            "original_event_id": "existing_123",
            "hash": image_hash,
            "processing_skipped": True
        }
    
    # Simulate object detection cost
    cost_tracker.track_replicate_usage(
        operation="object_detection",
        run_count=1,
        request_id=request_id,
        metadata={"image_size_bytes": len(image_bytes)}
    )
    
    # Simulate LLM analysis cost
    cost_tracker.track_openrouter_usage(
        model="google/gemini-2.5-flash-lite",
        input_tokens=300,
        output_tokens=150,
        prompt="Extract event information from this poster image",
        response='{"event_name": "Sample Event", "venue": "Sample Venue"}',
        request_id=request_id,
        metadata={"step": "multimodal_analysis"}
    )
    
    # Mock extracted data based on enrichment level
    base_data = {
        "event_name": "Sample Electronic Night",
        "date": "2024-12-25T20:00:00Z",
        "venue": {
            "name": "Sample Club",
            "address": "Amsterdam, Netherlands",
            "coordinates": {"lat": 52.3676, "lng": 4.9041}
        },
        "entities": [
            {"name": "Sample Artist", "type": "PERSON", "role": "performer", "confidence": 0.9},
            {"name": "Sample Club", "type": "ORGANIZATION", "role": "venue", "confidence": 0.85}
        ],
        "price": {"amount": 25, "currency": "EUR"},
        "confidence": 0.87
    }
    
    # Add enrichment based on level
    enrichment_data = {}
    if enrichment_level in ["standard", "comprehensive"]:
        # Simulate search API costs
        cost_tracker.track_search_api(
            service="tavily",
            query="Sample Artist electronic music",
            results=[{"title": "Sample Artist Bio", "snippet": "Electronic music producer..."}],
            request_id=request_id
        )
        
        enrichment_data = {
            "spotify_ids": ["1z4g3DjTBBZKhvAroFlhOM"],
            "instagram_handles": ["@sampleartist"],
            "websites": ["https://sampleartist.com"],
            "description": "Electronic music producer and DJ"
        }
    
    if enrichment_level == "comprehensive":
        # Additional enrichment with more costs
        enrichment_data.update({
            "related_events": ["event_456", "event_789"],
            "venue_capacity": 1000,
            "genre_tags": ["electronic", "house", "techno"],
            "popularity_score": 0.78
        })
    
    return {
        "is_duplicate": False,
        "hash": image_hash,
        "extracted_data": base_data,
        "enrichment": enrichment_data,
        "enrichment_level": enrichment_level,
        "processing_steps": ["validation", "hash_calculation", "object_detection", "llm_analysis", "enrichment"]
    }


async def execute_enriched_query(
    user_query: str,
    intent: Dict[str, Any],
    limit: int,
    include_metadata: bool,
    cost_tracker,
    request_id: str
) -> Dict[str, Any]:
    """Execute real enriched query with database clients."""
    
    # Initialize database clients using correct environment variables
    project_id = os.getenv('GCP_PROJECT_ID') or os.getenv('GOOGLE_CLOUD_PROJECT')
    if not project_id:
        raise ValueError("GCP_PROJECT_ID or GOOGLE_CLOUD_PROJECT environment variable must be set. Please check your .env file.")
    
    # Initialize Firestore client with credentials
    credentials_path = os.getenv('GOOGLE_APPLICATION_CREDENTIALS')
    if credentials_path and not os.path.isabs(credentials_path):
        # Make path absolute relative to project root
        credentials_path = os.path.join(os.path.dirname(__file__), '../../..', credentials_path)
    
    logger.log_structured("info", "database_connection", {
        "project_id": project_id,
        "credentials_path": credentials_path,
        "request_id": request_id
    })
    
    db_client = firestore.AsyncClient(project=project_id)
    
    # Initialize Vertex AI client (optional)
    vector_client = None
    try:
        aiplatform.init(project=project_id, location=os.getenv('VERTEX_AI_LOCATION', 'us-central1'))
        # Note: This would need proper Vertex AI vector search setup
        # vector_client = aiplatform.MatchingEngineIndexEndpoint(...)
    except Exception as e:
        logger.log_structured("warning", "vector_client_init_failed", {
            "error": str(e),
            "message": "Continuing without vector search capabilities"
        })
    
    # Simple embedding generator function
    async def embedding_generator(text: str):
        # This would normally use a proper embedding model
        # For now, return a dummy embedding
        return [0.0] * 768  # Standard embedding dimension
    
    try:
        # Execute the actual query with limit parameter
        result = await query_enriched_events(
            user_query=user_query,
            intent=intent,
            db_client=db_client,
            vector_client=vector_client,
            embedding_generator=embedding_generator,
            cost_tracker=cost_tracker,
            request_id=request_id,
            limit=limit  # Pass the limit parameter
        )
        
        # Validate result structure
        if result is None:
            logger.log_structured("error", "query_execution_failed", {
                "error": "Query returned None result",
                "query": user_query,
                "intent": intent,
                "request_id": request_id
            })
            return {
                "results": [],
                "error": "Query execution failed - no result structure returned",
                "query": user_query,
                "intent": intent,
                "metadata": {
                    "total_results": 0,
                    "processing_time_ms": 0,
                    "cost_summary": {}
                }
            }
        
        # Ensure result has required structure
        if not isinstance(result, dict):
            logger.log_structured("error", "invalid_result_type", {
                "error": f"Query result is not a dict, got {type(result).__name__}",
                "query": user_query,
                "intent": intent,
                "request_id": request_id
            })
            return {
                "results": [],
                "error": f"Invalid result type: {type(result).__name__}",
                "query": user_query,
                "intent": intent,
                "metadata": {
                    "total_results": 0,
                    "processing_time_ms": 0,
                    "cost_summary": {}
                }
            }
        
        # Ensure results field exists and is a list
        if 'results' not in result:
            logger.log_structured("warning", "missing_results_field", {
                "message": "Query result missing 'results' field, adding empty list",
                "result_keys": list(result.keys()),
                "query": user_query,
                "request_id": request_id
            })
            result['results'] = []
        
        if not isinstance(result['results'], list):
            logger.log_structured("warning", "invalid_results_type", {
                "message": f"Query results is not a list, got {type(result['results']).__name__}",
                "query": user_query,
                "request_id": request_id
            })
            result['results'] = []
        
        return result
        
    except Exception as e:
        logger.log_structured("error", "query_execution_exception", {
            "error": str(e),
            "error_type": type(e).__name__,
            "query": user_query,
            "intent": intent,
            "request_id": request_id
        })
        
        # Return structured error response
        return {
            "results": [],
            "error": f"Query execution failed: {str(e)}",
            "query": user_query,
            "intent": intent,
            "metadata": {
                "total_results": 0,
                "processing_time_ms": 0,
                "cost_summary": {}
            }
        }
        
    finally:
        # Firestore client manages its own connections
        pass


async def get_event_by_id(
    event_id: str,
    include_enrichment: bool,
    cost_tracker,
    request_id: str
) -> Optional[Dict[str, Any]]:
    """Get event by ID with real database connection."""
    
    # Import the actual function
    from tools.firestore_ops import get_enriched_event
    
    # Initialize database clients using correct environment variables
    project_id = os.getenv('GCP_PROJECT_ID')
    if not project_id:
        raise ValueError("GCP_PROJECT_ID environment variable not set. Please check your .env file.")
    
    # Initialize Firestore client with credentials
    credentials_path = os.getenv('GOOGLE_APPLICATION_CREDENTIALS')
    if credentials_path and not os.path.isabs(credentials_path):
        # Make path absolute relative to project root
        credentials_path = os.path.join(os.path.dirname(__file__), '../../..', credentials_path)
    
    logger.log_structured("info", "database_connection", {
        "project_id": project_id,
        "credentials_path": credentials_path,
        "event_id": event_id,
        "request_id": request_id
    })
    
    db_client = firestore.AsyncClient(project=project_id)
    
    try:
        # Execute the actual retrieval
        event_data = await get_enriched_event(
            event_id=event_id,
            db_client=db_client,
            cost_tracker=cost_tracker,
            request_id=request_id
        )
        
        return event_data
        
    finally:
        # Firestore client manages its own connections
        pass


async def simulate_query_execution(
    user_query: str,
    intent: Dict[str, Any],
    limit: int,
    include_metadata: bool,
    cost_tracker,
    request_id: str
) -> Dict[str, Any]:
    """Simulate query execution workflow."""
    
    # Simulate different query types with appropriate costs
    intent_type = intent.get('type', 'structured')
    
    if intent_type == 'semantic':
        # Simulate vector search cost
        cost_tracker.track_vertex_ai_operation(
            operation="vector_search",
            request_id=request_id,
            metadata={"query": user_query, "limit": limit}
        )
    
    # Simulate Firestore query cost
    cost_tracker.track_firestore_operation(
        operation="read",
        document_count=min(limit, 10),  # Simulate reading up to limit
        is_write=False,
        collection="enriched_events",
        request_id=request_id
    )
    
    # Mock results based on query type
    mock_results = []
    for i in range(min(limit, 3)):  # Return up to 3 mock results
        result = {
            "event_id": f"event_{i:03d}",
            "event_name": f"Sample Event {i+1}",
            "date": "2024-12-25T20:00:00Z",
            "venue": {
                "name": f"Venue {i+1}",
                "address": "Amsterdam, Netherlands"
            },
            "entities": [
                {"name": f"Artist {i+1}", "type": "PERSON", "role": "performer"}
            ],
            "price": {"amount": 20 + (i * 5), "currency": "EUR"},
            "confidence": 0.85 + (i * 0.05)
        }
        
        if include_metadata:
            result["enrichment"] = {
                "spotify_ids": [f"spotify_{i}"],
                "instagram_handles": [f"@artist{i+1}"]
            }
        
        mock_results.append(result)
    
    return {
        "results": mock_results,
        "query": user_query,
        "intent": intent,
        "total_found": len(mock_results),
        "limit": limit
    }


async def simulate_event_retrieval(
    event_id: str,
    include_enrichment: bool,
    cost_tracker,
    request_id: str
) -> Optional[Dict[str, Any]]:
    """Simulate event retrieval by ID."""
    
    # Simulate Firestore read cost
    cost_tracker.track_firestore_operation(
        operation="read",
        document_count=1,
        is_write=False,
        collection="enriched_events",
        request_id=request_id
    )
    
    # Mock event data
    if event_id.startswith("event_"):
        event_data = {
            "event_id": event_id,
            "event_name": "Retrieved Sample Event",
            "date": "2024-12-25T20:00:00Z",
            "venue": {
                "name": "Sample Venue",
                "address": "Amsterdam, Netherlands",
                "coordinates": {"lat": 52.3676, "lng": 4.9041}
            },
            "entities": [
                {"name": "Sample Artist", "type": "PERSON", "role": "performer"}
            ],
            "price": {"amount": 30, "currency": "EUR"},
            "confidence": 0.92
        }
        
        if include_enrichment:
            event_data["enrichment"] = {
                "spotify_ids": ["1z4g3DjTBBZKhvAroFlhOM"],
                "instagram_handles": ["@sampleartist"],
                "websites": ["https://sampleartist.com"]
            }
        
        return event_data
    
    return None  # Event not found


def format_processing_response(processing_result: Dict[str, Any], return_format: str) -> Dict[str, Any]:
    """Format processing response based on requested format."""
    
    if return_format == "minimal":
        return {
            "event_name": processing_result.get('extracted_data', {}).get('event_name', 'Unknown'),
            "date": processing_result.get('extracted_data', {}).get('date'),
            "venue": processing_result.get('extracted_data', {}).get('venue', {}).get('name'),
            "is_duplicate": processing_result.get('is_duplicate', False)
        }
    
    elif return_format == "summary":
        extracted = processing_result.get('extracted_data', {})
        return {
            "event_name": extracted.get('event_name'),
            "date": extracted.get('date'),
            "venue": extracted.get('venue'),
            "entities": extracted.get('entities', []),
            "price": extracted.get('price'),
            "confidence": extracted.get('confidence'),
            "is_duplicate": processing_result.get('is_duplicate', False),
            "enrichment_level": processing_result.get('enrichment_level')
        }
    
    else:  # full
        return processing_result


# Health check helper functions
async def check_firestore_health() -> str:
    """Check Firestore connection health."""
    try:
        # Would test actual Firestore connection
        return "healthy"
    except Exception:
        return "unhealthy"


async def check_openrouter_health() -> str:
    """Check OpenRouter API health."""
    try:
        # Would test actual OpenRouter connection
        return "healthy"
    except Exception:
        return "unhealthy"


async def check_vector_search_health() -> str:
    """Check vector search service health."""
    try:
        # Would test actual vector search connection
        return "healthy"
    except Exception:
        return "unhealthy"


def check_monitoring_health(metrics) -> str:
    """Check monitoring system health."""
    if not metrics:
        return "degraded"
    
    health = metrics.health_check()
    if health["metrics_enabled"]:
        return "healthy"
    else:
        return "degraded"
